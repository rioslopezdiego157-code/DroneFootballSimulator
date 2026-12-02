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


def initialize():
    global app, drone, Cam, audio
    random.seed(7)
    configure_rendering()
    app = Ursina(title='Simulador de Dron - Partido de Futbol 3D', borderless=False)
    configure_antialiasing(app)
    window.color = rgb(135, 190, 235)
    window.exit_button.visible = False
    window.fps_counter.enabled = True

    Sky()  # cielo (se crea antes de cambiar el shader por defecto)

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
    dt = min(time.dt, 0.05)
    match.update_game(dt)
    Cam.read_controls(dt)
    drone.update(dt)
    Cam.update(dt)
    telemetry = drone.get_telemetry()
    state = match.get_state()
    hud.update_hud(telemetry, Cam, state)
    audio.update(dt, telemetry, state)

if __name__ == '__main__':
    initialize()
    app.run()
