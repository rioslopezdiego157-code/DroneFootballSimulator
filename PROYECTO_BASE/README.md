# Simulador 3D de dron y fútbol — base compartida

## Ejecución (Windows / PowerShell)

```powershell
python -m pip install -r requirements.txt
python drone_futbol.py
```

Python 3.13 y Ursina 8.3.0 son la combinación instalada por P2. Ejecutar desde la carpeta del proyecto. No se requieren recursos externos para la base actual.

## Responsabilidades

| Persona | Archivos propios | Trabajo pendiente / alcance |
|---|---|---|
| 1 | stadium.py | Mejorar cancha, tribunas, público, porterías, iluminación, bancas y colisiones. |
| 2 | players.py | Modelado y animaciones implementados; validación visual y FPS pendientes. |
| 3 | match.py, match_ball.png | IA táctica, física del balón, reglas básicas y estadísticas. |
| 4 | drone.py, camera_controller.py | Vuelo y cámaras existentes, conservados byte por byte; ajustes futuros de su módulo. |
| 5 | hud.py, audio.py, drone_futbol.py | Menús, carga, pausa, HUD, minimapa, marcador y audio sintetizado implementados; ver README_P5.md. Coordina la integración. |
| Todos | config.py, requirements.txt | Acordar cambios antes de modificar. |

## Contratos de integración

- `config.py`: HL=52.5, HW=34; X largo, Y altura, Z ancho. Unidades: metros y segundos. Equipos 0 rojo, 1 azul, 2 árbitro.
- P1: `stadium.build_stadium()` devuelve obstáculos como lista de tuplas `(nombre, centro_xyz, tamaño_xyz)`, con dimensiones completas, no semiejes. `stadium.build_bench(x, kit, obstacles)` añade obstáculos y personajes; `stadium.build_drone_base(drone)` dibuja la base. Registrar obstáculos antes de construir Drone, que copia la lista. La iluminación inicial está en `drone_futbol.initialize()`; coordinar con P5 si se traslada.
- P2: `PlayerVisual(parent, kit, shorts, role, number)`; `visual.animate(dt, speed)` una vez por frame, velocidad en m/s; `visual.play_animation(name)` admite idle, walk, run, auto, kick, jump, celebrate, save, dive_left y dive_right. Las acciones temporales terminan automáticamente. La animación no modifica las coordenadas físicas ni el balón. `make_person` sirve para suplentes y entrenadores. No duplicar su actualización desde el principal.
- P3: `match.initialize()` crea `match.players`, `match.ball`, `match.KITS`; `match.update_game(dt)` actualiza el encuentro. Mantener `ball.x/y/z` disponibles para la cámara y conservar la identidad del balón durante los reinicios (`ball.reset()`); si se reemplaza la instancia, actualizar la referencia de la cámara. `match.get_state()` devuelve score_red, score_blue, goal_active, ball_position y players (lista de team, role, position). Añadir reloj/estadísticas cuando estén implementados, sin eliminar campos existentes.
- P4: `Drone(obstacles)`, `drone.update(dt)`, `drone.get_telemetry()` (position, altitude, speed en m/s, battery en %, mode, contact); `CameraController(drone, match.ball)`, `Cam.input(key)`, `Cam.read_controls(dt)`, `Cam.update(dt)`. Mantener `Cam.mode`, `Cam.MODES` y `Cam.stabilized` para HUD.
- P5: `hud.initialize()`, `hud.update_hud(telemetry, Cam, match_state)`; `AudioManager.update(dt, telemetry, match_state)`. Solo `drone_futbol.py` crea Ursina y define el update/input global. `config.py` contiene convenciones comunes.

## Partido autónomo

El partido es autónomo. Simula dos tiempos de 45 minutos con un reloj a 15× durante el juego. Incluye saque inicial, saque de banda, córner, saque de meta y reinicio tras gol. Los reinicios son simplificados. Fuera de juego, faltas y penales quedan fuera de esta versión.

`match.get_state()` agrega `clock_seconds`, `period`, `phase`, `restart`, `possession_team` y `statistics` por equipo (`red` y `blue`). La posesión atribuye el tiempo de juego al equipo del último toque. Un pase se completa si un compañero controla el balón antes de que lo toque un rival. Los tiros a puerta se cuentan si entran o si el arquero detiene una trayectoria proyectada dentro de la portería.

Desde la banda en el último tercio, el jugador con balón puede centrar si un delantero tiene espacio y tiempo para alcanzar la trayectoria. Los delanteros atacan zonas distintas cerca del primer y segundo palo. `crosses` y `completed_crosses` cuentan los centros intentados y controlados por un compañero, como subconjunto de los pases.

## Git

Crear un repositorio común con esta base. Cada integrante crea su rama desde el mismo commit: feature/stadium, feature/players, feature/match, feature/drone o feature/interface. Integrar mediante pull requests y revisar cambios en contratos compartidos. No subir __pycache__, entornos virtuales ni archivos temporales.

## Comprobaciones antes de integrar

1. Ejecutar `python -m compileall -q .`.
2. Ejecutar el simulador y comprobar 22 futbolistas más árbitro, uniformes, desplazamiento, marcador, cámaras, vuelo y obstáculos.
3. Probar individualmente las acciones visuales de P2 y medir FPS en el equipo de presentación.
4. Verificar que el reinicio del partido conserva la referencia del balón y que los nuevos obstáculos se registran antes de crear el dron.

La interfaz y el audio de P5 están documentados en README_P5.md.

## Calidad visual

- **Bordes.** Al abrir la ventana se solicitan cuatro muestras por píxel (MSAA 4×). Si el modo gráfico no las concede, se aplica FXAA a la cámara 3D y se conserva la nitidez del HUD. La consola indica cuál está activo.
- **Texturas.** El césped usa una textura repetible de 256 × 256 con mipmaps, filtrado trilineal y anisotropía 8×. El balón usa mipmaps y anisotropía 4×. Los mipmaps reducen el detalle de alta frecuencia al alejarse. La anisotropía mejora el muestreo de superficies vistas en ángulo rasante.
- **Geometría.** Las líneas se agrupan en una malla ligeramente separada del césped. El círculo central continuo usa 128 segmentos. Las mallas articuladas de los jugadores usan caras orientadas hacia el exterior y normales suaves. Los dorsales siguen la superficie de la camiseta para evitar intersecciones al verla de lado.

Para evaluar la calidad, compara encuadres con la misma cámara y resolución. Usa una vista baja para observar el césped en movimiento, una vista elevada para comprobar la continuidad del círculo y un acercamiento para los dorsales. Registra la resolución, los FPS y el modo de antialiasing durante la prueba.

## Cubierta del estadio

La cubierta ovalada rodea la cancha y cubre las cuatro tribunas. Su borde interior se eleva sobre el campo y enmarca una abertura central. Los paneles y el armazón se agrupan en mallas estáticas.

El dron puede atravesar la abertura central. El estadio entrega los paneles sólidos en secciones de colisión con el mismo formato que el resto de los obstáculos.
