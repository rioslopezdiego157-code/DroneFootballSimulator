"""Interfaz de Persona 5. Lee instantáneas; no modifica la simulación."""

from ursina import Button, Entity, Text, camera, window
from ursina.shaders import unlit_shader

from config import HL, HW, cl, rgb
from drone import Drone


PANEL = rgb(14, 28, 38, 244)
SURFACE = rgb(25, 47, 56)
INK = rgb(240, 249, 248)
MUTED = rgb(176, 204, 206)
MINT = rgb(109, 242, 196)
RED = rgb(255, 111, 114)
BLUE = rgb(107, 175, 255)
AMBER = rgb(255, 213, 115)
TEAM_COLORS = {0: RED, 1: BLUE, 2: AMBER}
MAP_WIDTH = .29
MAP_HEIGHT = MAP_WIDTH * HW / HL


def _rect(parent, size, tint, position=(0, 0), z=.1, model='quad'):
    return Entity(parent=parent, model=model, scale=size, color=tint,
                  position=(*position, z), shader=unlit_shader,
                  add_to_scene_entities=False)


def _text(parent, value='', position=(0, 0), size=1, tint=INK, left=False):
    return Text(parent=parent, text=value, position=(*position, -.02),
                origin=(-.5, 0) if left else (0, 0),
                scale=size, color=tint, use_tags=False)


def _set_text(label, value):
    if getattr(label, 'raw_text', '') != value:
        label.text = value


class Interface:
    def __init__(self):
        self.root = Entity(parent=camera.ui)
        self.game = Entity(parent=self.root, enabled=False)
        self.modal = Entity(parent=self.root, z=-.5)
        self.backdrop = _rect(self.modal, (2, 1.1), PANEL)
        self.screens = {}
        self.actions = {}
        self.aspect = None
        self._build_game()
        self._build_menus()
        self.show('main')
        self.layout()

    def _build_game(self):
        self.telemetry_panel = Entity(parent=self.game)
        _rect(self.telemetry_panel, (.392, .218), PANEL, (.196, -.109))
        _rect(self.telemetry_panel, (.004, .218), MINT, (.002, -.109), z=.08)
        _text(self.telemetry_panel, 'TELEMETRÍA', (.019, -.027), .81, MINT, left=True)
        self.telemetry = _text(self.telemetry_panel, position=(.019, -.115),
                               size=.79, left=True)
        self.telemetry.line_height = 1.19
        self.battery_track = _rect(self.telemetry_panel, (.354, .007), SURFACE,
                                   (.019, -.198), z=.08)
        self.battery_track.origin_x = -.5
        self.battery_bar = _rect(self.telemetry_panel, (.354, .007), MINT,
                                 (.019, -.198), z=.07)
        self.battery_bar.origin_x = -.5

        scoreboard = Entity(parent=self.game, y=.421)
        _rect(scoreboard, (.39, .103), PANEL)
        _text(scoreboard, 'ROJO', (-.133, .017), .82, RED)
        _text(scoreboard, 'AZUL', (.133, .017), .82, BLUE)
        self.score = _text(scoreboard, '0  :  0', (0, .016), 1.51)
        self.clock = _text(scoreboard, '00:00', (0, -.027), .84, MUTED)
        self.alert = Entity(parent=self.game, y=.292, enabled=False)
        _rect(self.alert, (.44, .088), PANEL)
        self.low_battery = _text(self.alert, position=(0, .015), size=.88, tint=AMBER)
        self.contact = _text(self.alert, position=(0, -.015), size=.88, tint=RED)
        self.goal = Entity(parent=self.game, y=.165, enabled=False)
        _rect(self.goal, (.23, .074), PANEL)
        _text(self.goal, '¡GOL!', size=1.65, tint=MINT)
        self.final = Entity(parent=self.game, y=.165, enabled=False)
        _rect(self.final, (.42, .074), PANEL)
        _text(self.final, 'FINAL DEL PARTIDO', size=1.3, tint=AMBER)

        self.controls = Entity(parent=self.game)
        _rect(self.controls, (.52, .085), PANEL, (.26, .0425))
        _text(self.controls, 'WASD mover · Espacio / Shift subir y bajar',
              (.014, .055), .74, left=True)
        _text(self.controls, 'C cámara · T recargar · Esc pausa',
              (.014, .029), .74, MUTED, left=True)

        self.map_panel = Entity(parent=self.game)
        _rect(self.map_panel, (.336, .293), PANEL)
        _text(self.map_panel, 'MINIMAPA', (-.145, .122), .8, MINT, left=True)
        self.pitch = Entity(parent=self.map_panel, y=.006)
        _rect(self.pitch, (MAP_WIDTH, MAP_HEIGHT), rgb(28, 82, 66))
        field_line = rgb(142, 191, 166)
        for x in (-MAP_WIDTH / 2, 0, MAP_WIDTH / 2):
            _rect(self.pitch, (.002, MAP_HEIGHT), field_line, (x, 0), z=.075)
        for y in (-MAP_HEIGHT / 2, MAP_HEIGHT / 2):
            _rect(self.pitch, (MAP_WIDTH, .002), field_line, (0, y), z=.075)
        circle = MAP_WIDTH * (9.15 / HL)
        _rect(self.pitch, (circle, circle), field_line, z=.075, model='circle')
        _rect(self.pitch, (circle - .004, circle - .004), rgb(28, 82, 66),
              z=.065, model='circle')
        self.players = []
        self.ball = _rect(self.pitch, (.011, .011), INK, z=.01, model='circle')
        self.drone = _rect(self.pitch, (.014, .014), MINT, z=.015)
        self.drone.rotation_z = 45
        for x, label, tint in ((-.143, 'Balón', INK), (-.052, 'Dron', MINT),
                               (.037, 'Árbitro', AMBER)):
            _rect(self.map_panel, (.009, .009), tint, (x, -.118), z=.075)
            _text(self.map_panel, label, (x + .01, -.118), .66, left=True)

    def _screen(self, name, width, height, title, subtitle):
        root = Entity(parent=self.modal, enabled=False)
        self.screens[name] = root
        _rect(root, (width, height), SURFACE)
        _rect(root, (width, .005), MINT, (0, height / 2), z=.08)
        _text(root, title, (0, height / 2 - .085), 1.9)
        _text(root, subtitle, (0, height / 2 - .143), .85, MUTED)
        return root

    def _button(self, root, label, y, action, *, primary=False, x=0, width=.37):
        return Button(parent=root, text=label, position=(x, y, -.06),
                      scale=(width, .057), text_size=.95, radius=.2,
                      color=MINT if primary else rgb(44, 72, 81),
                      text_color=PANEL if primary else INK,
                      on_click=lambda: self.actions[action]())

    def _build_menus(self):
        main = self._screen('main', .66, .52, 'Drone Football Simulator',
                            'Pilota un dron sobre un partido autónomo.')
        self._button(main, 'Iniciar partido', .015, 'start', primary=True)
        self._button(main, 'Configuración', -.059, 'settings')
        self._button(main, 'Salir', -.133, 'quit')
        _text(main, 'Enter para iniciar', (0, -.213), .72, MUTED)

        loading = self._screen('loading', .66, .32, 'Cargando partido', '')
        self.loading_status = _text(loading, position=(0, -.016), size=.93)
        track = _rect(loading, (.47, .012), PANEL, (-.235, -.073))
        track.origin_x = -.5
        self.progress = _rect(loading, (.001, .012), MINT, (-.235, -.073), z=.07)
        self.progress.origin_x = -.5

        pause = self._screen('pause', .60, .59, 'Partido en pausa',
                             'Esc para continuar')
        self._button(pause, 'Continuar', .036, 'resume', primary=True)
        self._button(pause, 'Configuración', -.038, 'settings')
        self._button(pause, 'Reiniciar partido', -.112, 'start')
        self._button(pause, 'Volver al menú', -.186, 'main')

        settings = self._screen('settings', .62, .54, 'Configuración', '')
        _text(settings, 'Volumen general', (0, .099), .92)
        self.volume_text = _text(settings, position=(0, .042), size=1.12, tint=MINT)
        self._button(settings, '−', .042, 'quieter', x=-.126, width=.077)
        self._button(settings, '+', .042, 'louder', x=.126, width=.077)
        self.mute_button = self._button(settings, 'Silenciar', -.033, 'mute')
        self.map_button = self._button(settings, 'Ocultar minimapa', -.107, 'map')
        self._button(settings, 'Volver', -.181, 'back', primary=True)

    def layout(self):
        aspect = window.aspect_ratio
        if self.aspect == aspect:
            return
        self.aspect = aspect
        unit = min(1, aspect / 1.31)
        self.root.scale = unit
        edge = aspect / (2 * unit)
        self.backdrop.scale = (2 * edge + .05, 1 / unit + .05)
        self.telemetry_panel.position = (-edge + .026, .475)
        self.map_panel.position = (edge - .194, -.321)
        self.controls.position = (-edge + .026, -.466)

    def show(self, screen):
        self.game.enabled = screen == 'playing'
        self.modal.enabled = screen != 'playing'
        for name, root in self.screens.items():
            root.enabled = name == screen

    def set_loading(self, status, progress):
        _set_text(self.loading_status, status)
        self.progress.scale_x = .47 * progress

    def set_options(self, volume, muted, map_enabled):
        _set_text(self.volume_text, f'{volume}%')
        self.mute_button.text = 'Activar sonido' if muted else 'Silenciar'
        self.map_button.text = 'Ocultar minimapa' if map_enabled else 'Mostrar minimapa'
        self.map_panel.enabled = map_enabled

    def _place_marker(self, marker, position):
        x, _, z = position
        marker.x = cl(x / HL, -1, 1) * MAP_WIDTH / 2
        marker.y = cl(z / HW, -1, 1) * MAP_HEIGHT / 2

    def _update_minimap(self, telemetry, match_state):
        players = match_state['players']
        while len(self.players) < len(players):
            self.players.append(_rect(self.pitch, (.0085, .0085), INK,
                                      z=.045, model='circle'))
        for index, marker in enumerate(self.players):
            marker.enabled = index < len(players)
            if marker.enabled:
                player = players[index]
                tint = TEAM_COLORS.get(player['team'], MUTED)
                if marker.color != tint:
                    marker.color = tint
                self._place_marker(marker, player['position'])
        self._place_marker(self.ball, match_state['ball_position'])
        self._place_marker(self.drone, telemetry['position'])

    def update_hud(self, telemetry, Cam, match_state):
        x, y, z = telemetry['position']
        battery = telemetry['battery']
        camera_mode = 'estable' if Cam.stabilized else 'libre'
        _set_text(self.telemetry,
                  f"Posición X/Y/Z  {x:.1f} / {y:.1f} / {z:.1f} m\n"
                  f"Altura {telemetry['altitude']:.1f} m   ·   "
                  f"Vel. {telemetry['speed'] * 3.6:.1f} km/h\n"
                  f"Batería {battery:.0f}%   ·   Vuelo: {telemetry['mode']}\n"
                  f"Cámara: {Cam.MODES[Cam.mode]} ({camera_mode})")
        low = battery <= Drone.LOW_BATTERY
        self.battery_bar.scale_x = .354 * max(.001, cl(battery, 0, 100) / 100)
        if self.battery_bar.color != (AMBER if low else MINT):
            self.battery_bar.color = AMBER if low else MINT

        _set_text(self.score, f"{match_state['score_red']}  :  {match_state['score_blue']}")
        elapsed = match_state.get('clock_seconds', match_state.get('simulation_seconds', 0))
        minutes, seconds = divmod(int(elapsed), 60)
        finished = match_state.get('phase') == 'finished'
        # period y phase vienen de match.get_state(); sin ellos se muestra solo el tiempo.
        period = match_state.get('period')
        stage = 'FINAL' if finished else (f'{period}T' if period else '')
        _set_text(self.clock, f'{stage}  ·  {minutes:02d}:{seconds:02d}' if stage
                  else f'{minutes:02d}:{seconds:02d}')
        self.goal.enabled = match_state['goal_active']
        self.final.enabled = finished

        contact = telemetry['contact']
        self.alert.enabled = bool(low or contact)
        _set_text(self.low_battery, 'BATERÍA BAJA' if low else '')
        _set_text(self.contact, f'CONTACTO · {contact}' if contact else '')
        self.low_battery.y = .015 if contact else 0
        self.contact.y = -.015 if low else 0

        if self.map_panel.enabled:
            self._update_minimap(telemetry, match_state)


def initialize():
    global interface
    interface = Interface()
    return interface


def update_hud(telemetry, Cam, match_state):
    interface.update_hud(telemetry, Cam, match_state)
