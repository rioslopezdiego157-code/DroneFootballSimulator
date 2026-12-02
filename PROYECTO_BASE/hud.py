"""Persona 5: HUD original, separado de la simulación."""
from ursina import *
from ursina.shaders import unlit_shader

def initialize():
    global hud, board, banner, help_t
    Entity(parent=camera.ui, model='quad', origin=(-.5, .5), position=window.top_left, z=0.1,
           scale=(0.6, 0.15), color=Color(0, 0, 0, 0.62), shader=unlit_shader)
    hud = Text(text='', position=window.top_left + Vec2(0.012, -0.012), scale=0.9, color=color.white)
    board = Text(text='', origin=(0, 0), position=(0, 0.46), scale=1.6, color=color.white)
    banner = Text(text='GOOOOL!', origin=(0, 0), position=(0, 0.2), scale=5, color=color.yellow, enabled=False)
    help_t = Text(
        text=('WASD mover · Espacio/Shift subir y bajar · Ctrl turbo · Y despegar · X aterrizar · H volver · P ruta\n'
              'Flechas/Q/E o clic der. orientar · Rueda zoom · C cámara · G estabilizar · T reiniciar'),
        origin=(0, 0), position=(0, -0.45), scale=0.76, color=color.white)

def update_hud(telemetry, Cam, match_state):
    x, _, z = telemetry['position']
    battery = telemetry['battery']
    camera_state = 'estable' if Cam.stabilized else 'libre'
    telemetry_text = (f"Vuelo: {telemetry['mode']}   ·   Batería: {battery:5.1f}%\n"
                      f"Altura: {telemetry['altitude']:5.1f} m   ·   Vel.: {telemetry['speed'] * 3.6:5.1f} km/h\n"
                      f'Posición: X {x:5.1f} m   Z {z:5.1f} m\n'
                      f'Cámara: {Cam.MODES[Cam.mode]} ({camera_state})')
    if telemetry['contact']:
        telemetry_text += f"\nContacto: {telemetry['contact']}"
    if telemetry_text != getattr(hud, 'raw_text', ''):
        hud.text = telemetry_text
    score_text = f"ROJO {match_state['score_red']}  -  {match_state['score_blue']} AZUL"
    if score_text != getattr(board, 'raw_text', ''):
        board.text = score_text
    banner.enabled = match_state['goal_active']
