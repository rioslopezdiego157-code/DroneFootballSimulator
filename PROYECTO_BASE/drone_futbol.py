"""
SIMULADOR 3D DE DRON EN UN PARTIDO DE FUTBOL
Libreria: Ursina (motor 3D sobre Panda3D)

Instalacion:   pip install ursina
Ejecucion:     python drone_futbol.py

CONTROLES
  W / A / S / D .... mover en el plano horizontal
  ESPACIO (o R) .... subir y despegar      SHIFT (o F) .... bajar
  CTRL ............. turbo
  Y / X ............ despegue / aterrizaje automático
  H ................ retorno automático y aterrizaje en la base
  P ................ activar ruta automática o pasar a la siguiente
  Flechas / Q / E .. orientar la cámara orbital o FPV
  Botón derecho + mouse ... orientar la cámara orbital o FPV
  Rueda del mouse .. zoom
  C ................ alternar las cuatro cámaras
  G ................ activar/desactivar estabilización
  T ................ volver a la base y recargar batería
  ESC .............. salir
"""
from ursina import *
import random
from config import USE_LIGHTS, rgb
from drone import Drone
from camera_controller import CameraController
import stadium
import match
import hud
from audio import AudioManager
from render_quality import configure_antialiasing, configure_rendering


last_scoreboard_state = None


def initialize():
    global app, drone, Cam, audio, last_scoreboard_state
    random.seed(7)
    configure_rendering()
    app = Ursina(title='Simulador de Dron - Partido de Futbol 3D', borderless=False)
    configure_antialiasing(app)
    window.color = rgb(135, 190, 235)
    window.exit_button.visible = False
    window.fps_counter.enabled = True

    print('[INFO] Modulo stadium cargado desde:', stadium.__file__)

    Sky()

    if USE_LIGHTS:
        try:
            from ursina.shaders import basic_lighting_shader
            Entity.default_shader = basic_lighting_shader
            sun = DirectionalLight()
            sun.look_at(Vec3(0.5, -1, 0.35))
            AmbientLight(color=rgb(150, 150, 160))
        except Exception as e:  # noqa
            print('Iluminacion no disponible:', e)

    obstacles = stadium.build_stadium()
    match.initialize()
    stadium.build_bench(-12, match.KITS[0][0], obstacles)
    stadium.build_bench(12, match.KITS[1][0], obstacles)
    drone = Drone(obstacles)
    Cam = CameraController(drone, match.ball)
    stadium.build_drone_base(drone)
    hud.initialize()
    audio = AudioManager()
    last_scoreboard_state = None
    reset_drone()


def reset_drone():
    drone.reset()
    Cam.reset()
    Cam.update(0)


def input(key):
    if key == 'y':
        drone.takeoff()
    elif key == 'x':
        drone.land()
    elif key == 'h':
        drone.return_home()
    elif key == 'p':
        drone.start_route()
    elif key == 't':
        reset_drone()
    elif key == 'escape':
        application.quit()
    else:
        Cam.input(key)


def update():
    global last_scoreboard_state
    dt = min(time.dt, 0.05)
    match.update_game(dt)
    Cam.read_controls(dt)
    drone.update(dt)
    Cam.update(dt)

    telemetry = drone.get_telemetry()
    state = match.get_state()

    # Sincronizar los dos marcadores físicos con el resultado real del partido.
    score_red = int(state.get('score_red', 0))
    score_blue = int(state.get('score_blue', 0))
    goal_active = bool(state.get('goal_active', False))
    scoreboard_state = (score_red, score_blue, goal_active)

    if scoreboard_state != last_scoreboard_state:
        previous = last_scoreboard_state
        if previous is not None and score_red > previous[0]:
            status = 'GOL ROJO'
        elif previous is not None and score_blue > previous[1]:
            status = 'GOL AZUL'
        elif goal_active:
            status = 'GOL'
        else:
            status = 'PARTIDO EN JUEGO'

        stadium.update_scoreboard(score_red, score_blue, status)
        last_scoreboard_state = scoreboard_state

    hud.update_hud(telemetry, Cam, state)
    audio.update(dt, telemetry, state)


if __name__ == '__main__':
    initialize()
    app.run()
