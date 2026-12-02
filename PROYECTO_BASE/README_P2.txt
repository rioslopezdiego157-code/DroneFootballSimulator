PERSONA 2 - Modelado y animacion de futbolistas
Instalar: python -m pip install -r requirements.txt
Ejecutar: python drone_futbol.py

P2.01-04: modelos procedurales low-poly, uniformes, dorsales, rasgos, estaturas.
P2.05-06: caminar y correr segun velocidad, o seleccion explicita.
P2.07-09: patada, salto, celebracion, atajada y estiradas laterales.
P2.10: arbitro, suplentes y cuerpo tecnico en las bancas existentes.
P2.11: agrupacion de geometria estatica por articulacion, colores por vertice,
segmentacion reducida de esferas. No se han medido FPS.

API para persona 3:
  p.visual.play_animation('idle'|'walk'|'run'|'auto')
  p.visual.play_animation('kick'|'jump'|'celebrate'|'save'|'dive_left'|'dive_right')
  p.visual.play_animation('save_low'|'keeper_kick'|'roll_out')
  p.visual.animate(dt, speed)  # llamado una vez por frame desde Player.step (match.py)
El modo auto elige locomocion por velocidad. Las acciones temporales terminan
solas. El arbitro corre con el torso mas erguido y una zancada mas corta.
El partido activa la atajada segun la altura y el lado del balon y espera a que
termine antes del siguiente saque. El saque corto y el despeje tienen poses
distintas. Las poses no cambian las coordenadas fisicas de los jugadores.

Archivos drone.py y camera_controller.py identicos a los originales P4.
No se cambian reglas del encuentro, fisica, estadio ni HUD.
Validacion: render fuera de pantalla y comprobacion de poses con Ursina.
