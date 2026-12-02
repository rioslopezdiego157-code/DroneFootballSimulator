# Persona 5 · Interfaz y audio

## Ejecución en Windows

Abre PowerShell en la raíz del repositorio y ejecuta estos comandos.

```powershell
cd PROYECTO_BASE
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe drone_futbol.py
```

El proyecto fija Ursina 8.3.0, que instala Panda3D y las demás dependencias. La base documenta Python 3.13. Las comprobaciones de P5 se hicieron con Python 3.14.5, Ursina 8.3.0 y Panda3D 1.10.16. El audio se sintetiza en memoria, sin archivos multimedia que descargar.

## Funciones

- Menú principal con inicio, configuración y salida. La pantalla de carga aparece antes de construir el estadio y muestra el estado de cada fase de inicialización.
- HUD con coordenadas X/Y/Z y altura en metros, velocidad en km/h, batería, modo de vuelo, cámara y estabilización. Muestra batería baja al alcanzar el umbral del dron (18 %) y el contacto que comunica el controlador.
- Minimapa en el plano X/Z. Los jugadores se distinguen por el color de su equipo, el árbitro en amarillo, el balón en blanco y el dron con un rombo verde. Las posiciones fuera de la cancha se indican en el borde correspondiente.
- Marcador rojo y azul y aviso de gol tomados del estado del partido. Como el partido aún carece de reloj propio, el cronómetro suma el mismo paso de simulación que recibe el partido, limitado a 50 ms por fotograma. Se detiene en la pausa y vuelve a `00:00` al iniciar o reiniciar un partido. La tecla `T` reinicia el dron y la cámara y deja correr el cronómetro de ese partido.
- La pausa congela jugadores, balón, dron, cámara y cronómetro. Permite continuar, reiniciar el partido o volver al menú. El volumen general, el silencio y la visibilidad del minimapa se conservan durante la sesión.
- Audio de ambiente durante el juego, hélices al volar con tono y volumen según la velocidad, y silbato al comenzar y cuando sube el marcador. El golpe se reproduce al ejecutarse `Ball.kick`, que también se usa en pases y despejes.

## Controles

| Control | Acción |
| --- | --- |
| Enter | Iniciar un partido desde el menú principal |
| Esc | Pausar o continuar. Dentro de configuración, volver a la pantalla anterior |
| WASD | Mover el dron en el plano horizontal |
| Espacio o R / Shift o F | Subir o despegar / bajar |
| Ctrl | Turbo |
| Y / X | Despegue / aterrizaje automático |
| H | Volver a la base y aterrizar |
| P | Activar una ruta automática o pasar a la siguiente |
| Flechas o Q/E, o botón derecho + ratón | Orientar la cámara según la vista |
| Rueda del ratón | Zoom |
| C | Alternar tercera persona, FPV, cenital y seguimiento del balón |
| G | Alternar estabilización |
| T | Volver a la base, recargar y restablecer la cámara |

## Integración

- `hud.py` conserva `initialize()` y `update_hud(telemetry, Cam, match_state)`.
- `audio.py` conserva `AudioManager.update(dt, telemetry, match_state)`. El principal conecta el golpe a la instancia del balón cada vez que se crea un partido.
- `drone_futbol.py` crea Ursina, mantiene los puntos de entrada globales `update` e `input` y orquesta la carga, la pausa y el reinicio. Un reinicio completo retira los jugadores y el balón anteriores, crea el partido mediante `match.initialize()` y entrega a la cámara la referencia actual del balón.

## Validación

- Sintaxis con `python -m compileall -q .` y comprobación de parche con `git diff --check`.
- Prueba de integración en una ventana real de Windows, a 1536 × 864 y al redimensionar a 940 × 750. Se inspeccionaron capturas del menú, la carga, la pausa, la configuración y el HUD con sus alertas.
- Se comprobaron botones, cuatro cámaras, despegue, movimiento de jugadores en el minimapa, marcador y silbato de gol, contacto físico contra el límite de vuelo, batería baja, pausa y reanudación, volumen, silencio, visibilidad del minimapa y reinicios sucesivos. Se verificaron 11 jugadores rojos, 11 azules y un árbitro, la referencia del balón y un recuento estable de entidades tras reiniciar.
- Panda3D cargó y reprodujo los cuatro sonidos durante la prueba. Quedan pendientes una escucha en los altavoces del equipo de presentación y una medición de FPS en ese equipo.

Para repetir una comprobación manual, abre el simulador, inicia un partido y prueba `Y`, `C` y `G`. Abre **Configuración** desde **Pausa**, cambia el volumen y la visibilidad del minimapa, y comprueba que el cronómetro conserva su valor al volver. Pulsa `T` durante el partido y después usa **Reiniciar partido** para comprobar que el reloj y el marcador se ponen a cero al reiniciar el encuentro.
