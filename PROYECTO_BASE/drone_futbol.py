"""Entrada del simulador. Ejecutar con `python drone_futbol.py`."""

import random
import time

from ursina import AmbientLight, DirectionalLight, Entity, Sky, Ursina, Vec3
from ursina import application, destroy, window

from audio import AudioManager
from camera_controller import CameraController
from config import USE_LIGHTS, rgb
from drone import Drone
import hud
import match
import stadium
from render_quality import configure_antialiasing, configure_rendering


class Simulator:
    def __init__(self):
        self.drone = None
        self.cam = None
        self.audio = None
        self.loading = None
        self.elapsed = 0.0
        self.scoreboard_state = None
        self.volume = 75
        self.muted = False
        self.map_enabled = True
        self.settings_return = 'main'
        self.ui = hud.initialize()
        self.ui.actions = {
            'start': self.begin_match,
            'settings': self.open_settings,
            'quit': application.quit,
            'resume': lambda: self.show('playing'),
            'main': lambda: self.show('main'),
            'quieter': lambda: self.change_volume(-10),
            'louder': lambda: self.change_volume(10),
            'mute': self.toggle_mute,
            'map': self.toggle_map,
            'back': lambda: self.show(self.settings_return),
        }
        self.apply_settings()
        self.show('main')

    def show(self, screen):
        self.screen = screen
        self.ui.show(screen)
        if self.audio is not None:
            self.audio.set_paused(screen != 'playing')

    def open_settings(self):
        self.settings_return = self.screen
        self.show('settings')

    def change_volume(self, step):
        self.volume = max(0, min(100, self.volume + step))
        self.apply_settings()

    def toggle_mute(self):
        self.muted = not self.muted
        self.apply_settings()

    def toggle_map(self):
        self.map_enabled = not self.map_enabled
        self.apply_settings()

    def apply_settings(self):
        self.ui.set_options(self.volume, self.muted, self.map_enabled)
        if self.audio is not None:
            self.audio.set_volume(0 if self.muted else self.volume / 100)

    def begin_match(self):
        self.ui.set_loading('Preparando la simulación…', .07)
        self.show('loading')
        self.loading = self.load_match()

    def load_match(self):
        # Cada mensaje se dibuja al ceder un frame, antes del trabajo que describe.
        first_match = self.drone is None
        if first_match:
            self.ui.set_loading('Construyendo el estadio…', .2)
            yield
            self.obstacles = self.build_stadium()
        else:
            self.ui.set_loading('Retirando a los jugadores anteriores…', .2)
            yield
            for player in match.players:
                # Ursina quita el nodo padre, pero registra cada descendiente por separado.
                for part in reversed(player.get_descendants()):
                    destroy(part)
                destroy(player)
            destroy(match.ball.e)
            destroy(match.ball.sh)

        self.ui.set_loading('Colocando a los equipos y el balón…', .53)
        yield
        match.initialize()

        self.ui.set_loading('Preparando el dron y el audio…', .84)
        yield
        if first_match:
            stadium.build_bench(-12, match.KITS[0][0], self.obstacles)
            stadium.build_bench(12, match.KITS[1][0], self.obstacles)
            self.drone = Drone(self.obstacles)
            self.cam = CameraController(self.drone, match.ball)
            stadium.build_drone_base(self.drone)
            self.audio = AudioManager()
            self.apply_settings()
        else:
            self.cam.ball = match.ball

        # Ball.kick es la acción real. Los rebotes y los reinicios no pasan por ella.
        kick = match.ball.kick

        def kick_with_audio(vx, vy, vz):
            kick(vx, vy, vz)
            if vx or vy or vz:
                self.audio.play_kick()

        match.ball.kick = kick_with_audio
        self.elapsed = 0.0
        self.scoreboard_state = None
        self.reset_drone()
        self.refresh_hud(self.drone.get_telemetry())
        self.show('playing')
        self.audio.start_match()

    def build_stadium(self):
        Sky()  # Se construye antes de configurar el shader de las entidades 3D.
        if USE_LIGHTS:
            try:
                from ursina.shaders import basic_lighting_shader
                Entity.default_shader = basic_lighting_shader
                sun = DirectionalLight()
                sun.look_at(Vec3(.5, -1, .35))
                AmbientLight(color=rgb(150, 150, 160))
            except Exception as error:
                print('Iluminación no disponible:', error)
        return stadium.build_stadium()

    def reset_drone(self):
        self.drone.reset()
        self.cam.reset()
        self.cam.update(0)

    def refresh_hud(self, telemetry):
        state = match.get_state()
        state.setdefault('simulation_seconds', self.elapsed)
        score = (state['score_red'], state['score_blue'])
        phase = state['phase']
        scoreboard_state = (*score, phase)
        if scoreboard_state != self.scoreboard_state:
            status = {'goal': 'GOL', 'finished': 'FINAL', 'restart': 'REANUDACION'}.get(phase, 'PARTIDO EN JUEGO')
            if phase == 'goal' and self.scoreboard_state is not None:
                status = 'GOL ROJO' if score[0] > self.scoreboard_state[0] else 'GOL AZUL'
            stadium.update_scoreboard(*score, status)
            self.scoreboard_state = scoreboard_state
        hud.update_hud(telemetry, self.cam, state)
        return state

    def advance_frame(self, frame_seconds):
        self.ui.layout()
        if self.loading is not None:
            try:
                next(self.loading)
            except StopIteration:
                self.loading = None
            return
        if self.screen != 'playing':
            return

        dt = min(frame_seconds, .05)
        match.update_game(dt)
        self.elapsed += dt
        self.cam.read_controls(dt)
        self.drone.update(dt)
        self.cam.update(dt)
        telemetry = self.drone.get_telemetry()
        state = self.refresh_hud(telemetry)
        self.audio.update(dt, telemetry, state)

    def handle_key(self, key):
        if key == 'escape':
            if self.screen == 'playing':
                self.show('pause')
            elif self.screen == 'pause':
                self.show('playing')
            elif self.screen == 'settings':
                self.show(self.settings_return)
            return
        if self.screen == 'main' and key == 'enter':
            self.begin_match()
        if self.screen != 'playing':
            return

        if key == 'y':
            self.drone.takeoff()
        elif key == 'x':
            self.drone.land()
        elif key == 'h':
            self.drone.return_home()
        elif key == 'p':
            self.drone.start_route()
        elif key == 't':
            self.reset_drone()
        else:
            self.cam.input(key)


def initialize():
    global app, simulator
    random.seed(7)
    configure_rendering()
    app = Ursina(title='Drone Football Simulator', borderless=False, fullscreen=False,
                 development_mode=False)
    configure_antialiasing(app)
    window.color = rgb(135, 190, 235)
    simulator = Simulator()


def input(key):
    simulator.handle_key(key)


def update():
    simulator.advance_frame(time.dt)


if __name__ == '__main__':
    initialize()
    app.run()
