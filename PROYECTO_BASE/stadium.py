"""Construcción del estadio para DroneFootballSimulator (Persona 1).

Contrato de integración:
- build_stadium() -> lista de obstáculos (nombre, centro_xyz, tamaño_xyz).
- build_bench(x, kit, flight_obstacles) -> crea una banca y registra colisiones.
- build_drone_base(drone) -> dibuja la plataforma de despegue.

Las dimensiones de los obstáculos son tamaños completos (no semiejes),
y las coordenadas siguen la convención del proyecto: X largo, Y altura, Z ancho.
"""

from ursina import *
from ursina.shaders import unlit_shader
import math
import random

from config import HL, HW, WHITE, load_surface_texture, rgb

# Admite ambos nombres usados en las ramas del equipo.
try:
    from players import make_person
except ImportError:
    from player import make_person

# Referencias a los textos de las pantallas LED para actualizarlos durante el partido.
_SCOREBOARD_TEXTS = []  # compatibilidad con versiones anteriores
_SCOREBOARD_STATUS_TEXTS = []
_SCOREBOARD_DIGITS = []

try:  # PointLight está disponible en Ursina 8.x; el fallback mantiene compatibilidad.
    from ursina import PointLight as _PointLight
except Exception:  # pragma: no cover - depende de la versión instalada de Ursina
    _PointLight = None


# -----------------------------------------------------------------------------
# Paleta y utilidades geométricas
# -----------------------------------------------------------------------------

_GRASS_DARK = rgb(48, 112, 48)
_GRASS_LIGHT = rgb(58, 137, 55)
_CONCRETE = rgb(126, 132, 139)
_CONCRETE_DARK = rgb(78, 84, 92)
_TEAM_RED = rgb(190, 35, 45)
_TEAM_BLUE = rgb(35, 78, 180)
_TEAM_RED_LIGHT = rgb(225, 75, 78)
_TEAM_BLUE_LIGHT = rgb(75, 125, 220)
_TEAM_NEUTRAL = rgb(225, 225, 230)
_SEAT_COLORS = [
    rgb(180, 35, 42), rgb(35, 70, 165), rgb(225, 225, 225),
    rgb(230, 185, 35), rgb(35, 125, 75), rgb(55, 58, 65),
]
_SKIN_COLORS = [rgb(220, 178, 140), rgb(184, 133, 101), rgb(238, 202, 164)]


class _MeshBatch:
    """Acumula geometría estática en una sola malla para reducir entidades.

    En lugar de crear miles de Entity para asientos y espectadores, guarda sus
    vértices en memoria y crea una entidad por categoría al terminar el estadio.
    Las posiciones se expresan en coordenadas globales del escenario.
    """

    def __init__(self):
        self.vertices = []
        self.triangles = []
        self.normals = []
        self.colors = []

    def add_box(self, center, size, tint, rotation_z=0.0, rotation_y=0.0):
        """Añade una caja con giro vertical (orientación) y giro Z (inclinación)."""
        cx, cy, cz = center
        sx, sy, sz = size

        yaw = math.radians(rotation_y)
        roll = math.radians(rotation_z)
        cos_y, sin_y = math.cos(yaw), math.sin(yaw)
        cos_z, sin_z = math.cos(roll), math.sin(roll)

        for axis in range(3):
            for sign in (-1, 1):
                u, v = (axis + 1) % 3, (axis + 2) % 3
                start = len(self.vertices)

                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    q = [0.0, 0.0, 0.0]
                    q[axis] = sign * 0.5
                    q[u] = a * 0.5
                    q[v] = b * 0.5

                    lx, ly, lz = q[0] * sx, q[1] * sy, q[2] * sz

                    # Primero conserva la inclinación Z usada por los brazos.
                    rx = lx * cos_z - ly * sin_z
                    ry = lx * sin_z + ly * cos_z
                    rz = lz

                    # Después gira alrededor del eje vertical Y para orientar
                    # torso, brazos y piernas hacia el terreno de juego.
                    fx = rx * cos_y + rz * sin_y
                    fz = -rx * sin_y + rz * cos_y
                    self.vertices.append((cx + fx, cy + ry, cz + fz))

                    nx, ny, nz = [0.0, 0.0, 0.0]
                    if axis == 0:
                        nx = sign
                    elif axis == 1:
                        ny = sign
                    else:
                        nz = sign

                    nrx = nx * cos_z - ny * sin_z
                    nry = nx * sin_z + ny * cos_z
                    nrz = nz
                    nfx = nrx * cos_y + nrz * sin_y
                    nfz = -nrx * sin_y + nrz * cos_y
                    self.normals.append((nfx, nry, nfz))
                    self.colors.append(tint)

                if sign == 1:
                    self.triangles.extend((
                        (start, start + 1, start + 2),
                        (start, start + 2, start + 3),
                    ))
                else:
                    self.triangles.extend((
                        (start, start + 2, start + 1),
                        (start, start + 3, start + 2),
                    ))

    def add_ellipsoid(self, center, size, tint, rings=5, segments=8):
        cx, cy, cz = center
        sx, sy, sz = size
        base = len(self.vertices)

        for ring in range(rings + 1):
            theta = math.pi * ring / rings
            for segment in range(segments):
                phi = 2 * math.pi * segment / segments
                qx = math.sin(theta) * math.cos(phi)
                qy = math.cos(theta)
                qz = math.sin(theta) * math.sin(phi)

                self.vertices.append((
                    cx + qx * sx * 0.5,
                    cy + qy * sy * 0.5,
                    cz + qz * sz * 0.5,
                ))

                nx, ny, nz = qx / sx, qy / sy, qz / sz
                length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                self.normals.append((nx / length, ny / length, nz / length))
                self.colors.append(tint)

        for ring in range(rings):
            for segment in range(segments):
                a = base + ring * segments + segment
                b = base + ring * segments + (segment + 1) % segments
                c = a + segments
                d = b + segments
                self.triangles.extend(((a, b, c), (b, d, c)))

    def create_entity(self, entity_name):
        """Crea una entidad por material para que los colores no dependan
        del soporte de vertex-colors del shader de iluminación de la escena.
        """
        if not self.triangles:
            return []

        groups = {}
        for triangle in self.triangles:
            tint = self.colors[triangle[0]]
            try:
                key = tuple(round(float(channel), 5) for channel in tint)
            except TypeError:
                key = (repr(tint),)

            group = groups.setdefault(key, {
                "tint": tint,
                "vertices": [],
                "normals": [],
                "triangles": [],
                "remap": {},
            })
            mapped = []
            for old_index in triangle:
                new_index = group["remap"].get(old_index)
                if new_index is None:
                    new_index = len(group["vertices"])
                    group["remap"][old_index] = new_index
                    group["vertices"].append(self.vertices[old_index])
                    group["normals"].append(self.normals[old_index])
                mapped.append(new_index)
            group["triangles"].append(tuple(mapped))

        entities = []
        for material_index, group in enumerate(groups.values()):
            mesh = Mesh(
                vertices=group["vertices"],
                triangles=group["triangles"],
                normals=group["normals"],
                static=True,
            )
            entities.append(Entity(
                model=mesh,
                color=group["tint"],
                name=f"{entity_name} material {material_index + 1}",
            ))
        return entities


def _add_spectator_to_batch(batch, position, rng, index, team_color, facing_y=0.0):
    """Añade un aficionado low-poly sentado y orientado hacia el campo."""
    x, y, z = position

    # La mayor parte de la hinchada viste el color del sector; se mezclan
    # camisetas blancas/neutras para que la grada no parezca un bloque plano.
    light_team = _TEAM_RED_LIGHT if team_color is _TEAM_RED else _TEAM_BLUE_LIGHT
    shirt = rng.choices(
        [team_color, light_team, _TEAM_NEUTRAL, rgb(35, 39, 48)],
        weights=[68, 16, 11, 5],
        k=1,
    )[0]
    skin = rng.choice(_SKIN_COLORS)
    trousers = rgb(35, 40, 49)
    shoes = rgb(24, 25, 29)

    # Espectadores compactos, sentados y proporcionados a los asientos.
    scale = 0.78
    yaw = math.radians(facing_y)
    cos_y, sin_y = math.cos(yaw), math.sin(yaw)

    def place(dx, dy, dz):
        px = dx * cos_y + dz * sin_y
        pz = -dx * sin_y + dz * cos_y
        return (x + px, y + dy, z + pz)

    batch.add_box(place(0.0, 0.0, 0.0), (0.34 * scale, 0.58 * scale, 0.30 * scale), shirt, rotation_y=facing_y)
    batch.add_ellipsoid(place(0.0, 0.39 * scale, 0.0), (0.22 * scale, 0.22 * scale, 0.22 * scale), skin)

    # Brazos: algunos aficionados levantan ambos brazos para animar.
    for arm_side in (-1, 1):
        raised = (index + arm_side) % 11 == 0
        batch.add_box(
            place(arm_side * 0.25, (0.20 if raised else 0.03), 0.0),
            (0.11 * scale, (0.48 if raised else 0.34) * scale, 0.12 * scale),
            shirt,
            rotation_y=facing_y,
            rotation_z=arm_side * (38 if raised else 12),
        )

    # Piernas y calzado: se proyectan hacia la dirección de mirada.
    for leg_side in (-1, 1):
        batch.add_box(
            place(leg_side * 0.085, -0.34 * scale, 0.025),
            (0.10 * scale, 0.25 * scale, 0.12 * scale),
            trousers,
            rotation_y=facing_y,
        )
        batch.add_box(
            place(leg_side * 0.085, -0.48 * scale, 0.10),
            (0.13 * scale, 0.08 * scale, 0.18 * scale),
            shoes,
            rotation_y=facing_y,
        )


def _seat_color(row, index, side):
    """Asientos predominantemente del color del equipo local de cada sector."""
    team = _TEAM_BLUE if side > 0 else _TEAM_RED
    if (index + row * 3) % 13 == 0:
        return _TEAM_NEUTRAL
    if (index // 9 + row) % 7 == 0:
        return rgb(55, 60, 68)
    return team


def _register_obstacle(obstacles, name, center, size):
    """Añade un AABB usando centro y dimensiones completas en metros."""
    center = tuple(float(value) for value in center)
    size = tuple(max(0.01, float(value)) for value in size)
    obstacles.append((str(name), center, size))


def _box(name, center, size, tint, obstacles=None, collision=False, parent=None):
    """Crea una caja y, si corresponde, registra su volumen de colisión."""
    entity = Entity(
        parent=parent,
        model='cube',
        position=center,
        scale=size,
        color=tint,
    )
    if collision and obstacles is not None:
        _register_obstacle(obstacles, name, center, size)
    return entity


def line(x, z, width, depth, y=0.045, tint=None):
    """Dibuja una línea rectangular horizontal sobre el césped."""
    return Entity(
        model='cube',
        scale=(width, 0.025, depth),
        position=(x, y, z),
        color=WHITE if tint is None else tint,
    )


def _draw_arc(cx, cz, radius, start_angle, end_angle, segments=32, y=0.05, thickness=0.12):
    """Dibuja un arco mediante segmentos, evitando depender de texturas."""
    for index in range(segments):
        a0 = start_angle + (end_angle - start_angle) * index / segments
        a1 = start_angle + (end_angle - start_angle) * (index + 1) / segments
        x0, z0 = cx + radius * math.cos(a0), cz + radius * math.sin(a0)
        x1, z1 = cx + radius * math.cos(a1), cz + radius * math.sin(a1)
        dx, dz = x1 - x0, z1 - z0
        length = math.sqrt(dx * dx + dz * dz)
        middle = ((x0 + x1) / 2, y, (z0 + z1) / 2)
        angle = -math.degrees(math.atan2(dz, dx))
        Entity(
            model='cube',
            scale=(length + 0.025, 0.025, thickness),
            position=middle,
            rotation_y=angle,
            color=WHITE,
        )


def _add_point_light(position):
    """Añade iluminación puntual si la versión de Ursina la soporta."""
    if _PointLight is None:
        return None
    try:
        return _PointLight(
            parent=scene,
            color=rgb(255, 238, 205),
            position=position,
        )
    except Exception:
        # La geometría de los reflectores sigue estando presente aunque la
        # configuración de luces de la versión local sea diferente.
        return None


# -----------------------------------------------------------------------------
# Cancha
# -----------------------------------------------------------------------------


def build_pitch_markings():
    vertices, triangles = [], []
    # Keep the painted surface slightly above the grass to separate their depths.
    height = 0.008
    width = 0.14

    def quad(points):
        start = len(vertices)
        vertices.extend((x, height, z) for x, z in points)
        triangles.extend(((start, start + 1, start + 2), (start, start + 2, start + 3)))

    def line(x, z, w, d):
        left, right = x - w / 2, x + w / 2
        near, far = z - d / 2, z + d / 2
        quad(((left, near), (left, far), (right, far), (right, near)))

    def circle(x, radius, stroke, segments, z=0, start_angle=0.0, end_angle=math.tau):
        start = len(vertices)
        inner = max(0, radius - stroke / 2)
        if inner == 0:
            vertices.append((x, height, z))
        for index in range(segments + 1):
            angle = start_angle + (end_angle - start_angle) * index / segments
            c, s = math.cos(angle), math.sin(angle)
            if inner:
                vertices.append((x + inner * c, height, z + inner * s))
            outer = radius + stroke / 2
            vertices.append((x + outer * c, height, z + outer * s))
        for index in range(segments):
            following = index + 1
            if inner:
                a, b = start + 2 * index, start + 2 * following
                triangles.extend(((a, b, b + 1), (a, b + 1, a + 1)))
            else:
                triangles.append((start, start + 1 + following, start + 1 + index))

    for side in (-1, 1):
        line(0, side * HW, 2 * HL, width)
        line(side * HL, 0, width, 2 * HW)
        for depth, half_width in ((16.5, 20.16), (5.5, 9.16)):
            line(side * (HL - depth), 0, width, 2 * half_width)
            for edge in (-1, 1):
                line(side * (HL - depth / 2), edge * half_width, depth, width)
        penalty_x = side * (HL - 11)
        circle(penalty_x, 0.075, 0.15, 24)
        center = math.pi if side > 0 else 0
        opening = math.acos(5.5 / 9.15)
        circle(penalty_x, 9.15, width, 36, start_angle=center - opening, end_angle=center + opening)
        for edge in (-1, 1):
            # Paint only the quarter circle inside the field.
            start = {(1, 1): math.pi, (1, -1): math.pi / 2,
                     (-1, 1): 1.5 * math.pi, (-1, -1): 0}[(side, edge)]
            circle(side * HL, 1, 0.10, 16, z=edge * HW, start_angle=start, end_angle=start + math.pi / 2)
    line(0, 0, width, 2 * HW)
    circle(0, 0.0875, 0.175, 24)
    circle(0, 9.15, width, 128)
    # Ursina's Y-up, left-handed coordinate system uses this winding above the field.
    top_faces = [(a, c, b) for a, b, c in triangles]
    markings = Entity(model=Mesh(vertices=vertices, triangles=top_faces,
                                 normals=[(0, 1, 0)] * len(vertices), static=True), color=WHITE)
    markings.setDepthOffset(1)
    return markings

def _build_pitch():
    Entity(model='plane', scale=(320, 1, 220), y=-0.08, color=rgb(66, 88, 66))
    grass = load_surface_texture('pitch_grass.png', anisotropy=8)
    stripe_w = 2 * HL / 14
    for i in range(14):
        x = -HL + stripe_w * (i + 0.5)
        col = _GRASS_DARK if i % 2 == 0 else _GRASS_LIGHT
        stripe = Mesh(
            vertices=[(-.5, 0, -.5), (.5, 0, -.5), (.5, 0, .5), (-.5, 0, .5)],
            triangles=[(0, 1, 2), (0, 2, 3)],
            uvs=[(0, 0), (1.5, 0), (1.5, 13.6), (0, 13.6)],
            normals=[(0, 1, 0)] * 4,
            static=True,
        )
        Entity(model=stripe, scale=(stripe_w, 1, 2 * HW), position=(x, -0.015, 0),
               color=col, texture=grass)
    build_pitch_markings()


# -----------------------------------------------------------------------------
# Porterías y banderines
# -----------------------------------------------------------------------------


def _build_goal(side, obstacles):
    """Construye una portería completa y visible en cada extremo del campo.

    Convención: X = largo, Y = altura, Z = ancho.
    El frente del arco queda prácticamente sobre la línea de meta; la red se
    prolonga hacia fuera del campo. El material sin iluminación evita que los
    postes blancos se pierdan por las sombras o la iluminación de la escena.
    """
    goal_line_x = side * HL
    front_x = side * (HL - 0.05)
    depth = 3.0
    back_x = front_x + side * depth

    half_width = 3.66
    height = 2.44
    frame_thickness = 0.25
    net_thickness = 0.055

    frame_white = rgb(255, 255, 255)
    net_color = rgb(205, 230, 245)

    def goal_box(name, center, size, tint, collision=False):
        entity = Entity(
            parent=scene,
            name=name,
            model='cube',
            position=center,
            scale=size,
            color=tint,
            shader=unlit_shader,
            collider=None,
        )
        if collision:
            _register_obstacle(obstacles, name, center, size)
        return entity

    # Marco frontal: los dos postes y el travesaño están en el plano de meta.
    for z in (-half_width, half_width):
        goal_box(
            'Poste vertical blanco - porteria',
            (front_x, height / 2, z),
            (frame_thickness, height, frame_thickness),
            frame_white,
            collision=True,
        )

    goal_box(
        'Travesano blanco - porteria',
        (front_x, height, 0),
        (frame_thickness, frame_thickness, 2 * half_width + frame_thickness),
        frame_white,
        collision=True,
    )

    # Marco posterior y barras de profundidad que sostienen la red.
    for z in (-half_width, half_width):
        goal_box(
            'Poste posterior - porteria',
            (back_x, height / 2, z),
            (0.16, height, 0.16),
            frame_white,
            collision=True,
        )
        goal_box(
            'Barra superior lateral - porteria',
            ((front_x + back_x) / 2, height, z),
            (depth, 0.14, 0.14),
            frame_white,
            collision=True,
        )
        goal_box(
            'Barra inferior lateral - porteria',
            ((front_x + back_x) / 2, 0.08, z),
            (depth, 0.12, 0.12),
            frame_white,
        )

    goal_box(
        'Travesano posterior - porteria',
        (back_x, height, 0),
        (0.16, 0.16, 2 * half_width),
        frame_white,
        collision=True,
    )

    # Malla posterior: líneas verticales y horizontales con contraste suficiente.
    for index in range(1, 12):
        z = -half_width + index * (2 * half_width / 12)
        goal_box(
            'Malla vertical posterior - porteria',
            (back_x, height / 2, z),
            (net_thickness, height - 0.08, net_thickness),
            net_color,
        )

    for index in range(1, 7):
        y = index * height / 7
        goal_box(
            'Malla horizontal posterior - porteria',
            (back_x, y, 0),
            (net_thickness, net_thickness, 2 * half_width),
            net_color,
        )

    # Malla de ambos laterales.
    for z in (-half_width, half_width):
        for index in range(1, 7):
            y = index * height / 7
            goal_box(
                'Malla horizontal lateral - porteria',
                ((front_x + back_x) / 2, y, z),
                (depth, net_thickness, net_thickness),
                net_color,
            )

        for index in range(1, 6):
            x = front_x + side * (index * depth / 6)
            goal_box(
                'Malla vertical lateral - porteria',
                (x, height / 2, z),
                (net_thickness, height - 0.08, net_thickness),
                net_color,
            )

    # Malla superior para cerrar el volumen de la red.
    for index in range(1, 6):
        x = front_x + side * (index * depth / 6)
        goal_box(
            'Malla superior - porteria',
            (x, height, 0),
            (net_thickness, net_thickness, 2 * half_width),
            net_color,
        )

    print(
        f"[GOAL] Porteria lado {side:+d} creada en X={goal_line_x:.2f}, "
        f"frente X={front_x:.2f}, fondo X={back_x:.2f}"
    )


def _build_corner_flags(obstacles):
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * HL, sz * HW
            _box(
                'Banderín',
                (x, 0.75, z),
                (0.06, 1.5, 0.06),
                rgb(245, 245, 245),
                obstacles,
                collision=True,
            )
            flag_x = x - sx * 0.22
            _box(
                'Tela de banderín',
                (flag_x, 1.36, z),
                (0.48, 0.30, 0.035),
                rgb(245, 195, 35),
            )


# -----------------------------------------------------------------------------
# Tribunas y público
# -----------------------------------------------------------------------------


def _build_stand(axis, side, obstacles, rng, steps_batch, seats_batch, crowd_batch):
    """Construye una tribuna usando mallas agrupadas para reducir el arranque.

    Las colisiones siguen registrándose por tramos, pero los elementos visuales
    de las gradas, los asientos y el público se envían a tres mallas compartidas.
    """
    # Gradas escalonadas y proporcionadas: filas más anchas, menos apretadas
    # y con una separación uniforme para evitar el aspecto de bloques amontonados.
    row_count = 9
    team_color = _TEAM_BLUE if side > 0 else _TEAM_RED

    for row in range(row_count):
        level_y = 0.34 + row * 0.76
        offset = (44.0 + row * 2.15) if axis == 'long' else (60.0 + row * 2.15)

        if axis == 'long':
            facing_y = 180.0 if side > 0 else 0.0
            # Gradas laterales divididas para dejar libre el acceso central.
            for center_x in (-31.0, 31.0):
                steps_batch.add_box(
                    (center_x, level_y, side * offset),
                    (54.0, 0.48, 2.05),
                    _CONCRETE,
                )
                _register_obstacle(
                    obstacles,
                    'Grada lateral',
                    (center_x, level_y, side * offset),
                    (54.0, 0.48, 2.05),
                )
                _register_obstacle(
                    obstacles,
                    'Público de tribuna lateral',
                    (center_x, level_y + 0.50, side * offset),
                    (54.0, 0.90, 0.90),
                )

            for index in range(55):
                x = -54.0 + index * 2.0
                if abs(x) < 4.2:
                    continue

                seat_tint = _seat_color(row, index, side)
                seats_batch.add_box(
                    (x, level_y + 0.16, side * offset),
                    (0.78, 0.12, 0.72),
                    seat_tint,
                )
                seats_batch.add_box(
                    (x, level_y + 0.37, side * offset + side * 0.25),
                    (0.78, 0.42, 0.12),
                    seat_tint,
                )

                if rng.random() < 0.93:
                    _add_spectator_to_batch(
                        crowd_batch,
                        (x, level_y + 0.50, side * offset),
                        rng,
                        index + row,
                        team_color,
                        facing_y=facing_y,
                    )

            # Frente/barrera baja de cada bloque de grada.
            for center_x in (-31.0, 31.0):
                steps_batch.add_box(
                    (center_x, level_y - 0.24, side * (offset - 0.98)),
                    (54.0, 0.10, 0.12),
                    _CONCRETE_DARK,
                )
        else:
            facing_y = -90.0 if side > 0 else 90.0
            steps_batch.add_box(
                (side * offset, level_y, 0),
                (2.05, 0.48, 104.0),
                _CONCRETE,
            )
            _register_obstacle(
                obstacles,
                'Grada de fondo',
                (side * offset, level_y, 0),
                (2.05, 0.48, 104.0),
            )
            _register_obstacle(
                obstacles,
                'Público de tribuna de fondo',
                (side * offset, level_y + 0.50, 0),
                (0.90, 0.90, 104.0),
            )

            # La tribuna de fondo termina antes de las esquinas: deja una junta
            # visual y física para que no choque con las gradas laterales.
            for index in range(53):
                z = -49.4 + index * 1.90
                # Pasillo central de acceso: se reserva un pequeño hueco entre asientos.
                if abs(z) < 2.6:
                    continue

                seat_tint = _seat_color(row, index, side)
                seats_batch.add_box(
                    (side * offset, level_y + 0.16, z),
                    (0.72, 0.12, 0.78),
                    seat_tint,
                )
                seats_batch.add_box(
                    (side * offset + side * 0.25, level_y + 0.37, z),
                    (0.12, 0.42, 0.78),
                    seat_tint,
                )

                if rng.random() < 0.93:
                    _add_spectator_to_batch(
                        crowd_batch,
                        (side * offset, level_y + 0.50, z),
                        rng,
                        index + row,
                        team_color,
                        facing_y=facing_y,
                    )

            # Frente de grada y franja de circulación central, también recortados en las esquinas.
            steps_batch.add_box(
                (side * (offset - 0.98), level_y - 0.24, 0),
                (0.12, 0.10, 104.0),
                _CONCRETE_DARK,
            )
            steps_batch.add_box(
                (side * offset, level_y + 0.25, 0),
                (2.00, 0.04, 5.2),
                rgb(65, 70, 78),
            )


def _build_player_tunnels(obstacles):
    """Construye dos túneles de acceso con cabinas de comentaristas integradas.

    Se elimina la sensación de pieza flotante añadiendo soportes visibles,
    un basamento y una cabina superior sobre cada túnel, una en cada lateral
    del estadio (lado cercano y lado opuesto).
    """
    tunnel_length = 15.5
    tunnel_center_z = 45.5
    tunnel_width = 8.0
    tunnel_height = 4.4
    wall = rgb(58, 66, 76)
    interior = rgb(25, 31, 40)
    trim = rgb(205, 205, 210)
    glass = rgb(170, 210, 235, 70)
    desk = rgb(84, 68, 52)
    seat_color = rgb(32, 38, 48)
    platform = rgb(70, 78, 88)
    mic_color = rgb(28, 28, 30)

    def commentator_figure(parent_pos, facing_towards_field=True):
        """Figura low-poly simple para comentaristas sentados."""
        x, y, z = parent_pos
        direction = -1 if facing_towards_field else 1

        # Silla
        _box(
            'Silla de comentarista',
            (x, y - 0.16, z - direction * 0.18),
            (0.52, 0.34, 0.52),
            seat_color,
        )
        _box(
            'Respaldo de silla de comentarista',
            (x, y + 0.16, z - direction * 0.34),
            (0.52, 0.64, 0.12),
            seat_color,
        )

        # Cuerpo sentado
        _box(
            'Torso de comentarista',
            (x, y + 0.34, z),
            (0.40, 0.56, 0.26),
            rgb(36, 54, 112),
        )
        _box(
            'Cabeza de comentarista',
            (x, y + 0.76, z + direction * 0.02),
            (0.22, 0.22, 0.22),
            rgb(210, 186, 166),
        )
        for arm in (-1, 1):
            _box(
                'Brazo de comentarista',
                (x + arm * 0.20, y + 0.28, z + direction * 0.08),
                (0.10, 0.38, 0.10),
                rgb(36, 54, 112),
            )
        for leg in (-1, 1):
            _box(
                'Pierna de comentarista',
                (x + leg * 0.09, y - 0.06, z + direction * 0.12),
                (0.10, 0.34, 0.10),
                rgb(28, 32, 40),
            )
        # Micrófono pequeño sobre el escritorio
        _box(
            'Microfono de comentarista',
            (x, y + 0.20, z + direction * 0.28),
            (0.04, 0.24, 0.04),
            mic_color,
        )

    for side in (-1, 1):
        zc = side * tunnel_center_z
        entrance_z = side * 37.8

        # Basamento del acceso para que visualmente no parezca flotando.
        _box(
            'Basamento de túnel de jugadores',
            (0, 0.55, side * 41.8),
            (10.8, 1.10, 14.2),
            platform,
            obstacles,
            collision=True,
        )

        _box(
            'Piso de túnel de jugadores',
            (0, 0.12, zc),
            (tunnel_width, 0.24, tunnel_length),
            _CONCRETE_DARK,
            obstacles,
            collision=True,
        )
        for x in (-tunnel_width / 2, tunnel_width / 2):
            _box(
                'Pared de túnel de jugadores',
                (x, tunnel_height / 2, zc),
                (0.32, tunnel_height, tunnel_length),
                wall,
                obstacles,
                collision=True,
            )
        _box(
            'Techo de túnel de jugadores',
            (0, tunnel_height, zc),
            (tunnel_width + 0.32, 0.32, tunnel_length),
            wall,
            obstacles,
            collision=True,
        )

        # Marco de entrada orientado hacia el terreno de juego.
        for x in (-4.0, 4.0):
            _box(
                'Pilar de entrada de túnel',
                (x, tunnel_height / 2, entrance_z),
                (0.30, tunnel_height, 0.34),
                trim,
                obstacles,
                collision=True,
            )
            # Soporte prolongado hasta el suelo para que el rótulo no flote.
            _box(
                'Columna de soporte de acceso',
                (x, 2.2, entrance_z + side * 0.42),
                (0.46, 4.4, 0.46),
                wall,
                obstacles,
                collision=True,
            )
        _box(
            'Dintel de entrada de túnel',
            (0, tunnel_height, entrance_z),
            (8.3, 0.34, 0.34),
            trim,
            obstacles,
            collision=True,
        )

        # Marquesina / rótulo de acceso.
        sign = Entity(
            name='Señal de acceso de jugadores',
            position=(0, 4.95, entrance_z),
            rotation_y=0 if side < 0 else 180,
        )
        Entity(
            parent=sign,
            model='cube',
            scale=(8.6, 0.72, 0.24),
            color=rgb(25, 34, 48),
            shader=unlit_shader,
        )
        Entity(
            parent=sign,
            model='cube',
            position=(-3.75, 0, 0.16),
            scale=(0.16, 0.50, 0.08),
            color=_TEAM_RED if side < 0 else _TEAM_BLUE,
            shader=unlit_shader,
        )
        Entity(
            parent=sign,
            model='cube',
            position=(3.75, 0, 0.16),
            scale=(0.16, 0.50, 0.08),
            color=_TEAM_BLUE if side < 0 else _TEAM_RED,
            shader=unlit_shader,
        )
        try:
            Text(
                parent=sign,
                text='TUNEL DE JUGADORES',
                position=(-2.85, -0.12, 0.18),
                scale=0.62,
                color=rgb(245, 248, 255),
            )
        except Exception:
            pass
        _register_obstacle(
            obstacles,
            'Rótulo estructural de túnel',
            (0, 4.95, entrance_z),
            (8.6, 0.72, 0.24),
        )

        _box(
            'Fondo oscuro de túnel',
            (0, 2.0, side * 52.9),
            (7.3, 3.8, 0.12),
            interior,
        )
        for light_x in (-2.5, 0, 2.5):
            Entity(
                model='cube',
                scale=(0.65, 0.08, 0.30),
                position=(light_x, tunnel_height - 0.18, side * 42.0),
                color=rgb(255, 235, 170),
                shader=unlit_shader,
            )

        # Cabina de comentaristas integrada sobre el túnel.
        booth_center_z = side * 45.5
        booth_y = 6.0

        _box(
            'Plataforma de cabina de comentaristas',
            (0, booth_y - 0.18, booth_center_z),
            (8.9, 0.36, 4.8),
            platform,
            obstacles,
            collision=True,
        )
        # Cuatro pilares perimetrales desde el suelo hasta la cara inferior
        # de la plataforma. En la versión anterior empezaban a Y=2.6 m,
        # dejando un hueco visible que hacía parecer flotante la cabina.
        platform_bottom = booth_y - 0.36  # plataforma: centro booth_y - 0.18, alto 0.36
        support_bottom = 0.0
        support_height = platform_bottom - support_bottom
        support_center_y = (platform_bottom + support_bottom) / 2
        support_color = rgb(142, 154, 168)
        footing_color = rgb(82, 94, 108)

        for x in (-4.45, 4.45):
            for z_offset in (-2.0, 2.0):
                support_z = booth_center_z + z_offset

                # Zapata de hormigón apoyada en el basamento del túnel.
                footing = _box(
                    'Zapata de pilar de cabina de comentaristas',
                    (x, 0.22, support_z),
                    (1.05, 0.44, 1.05),
                    footing_color,
                    obstacles,
                    collision=True,
                )
                footing.shader = unlit_shader

                # Pilar continuo: arranca en el suelo y toca la plataforma.
                pillar = _box(
                    'Pilar estructural hasta suelo - cabina de comentaristas',
                    (x, support_center_y, support_z),
                    (0.72, support_height, 0.72),
                    support_color,
                    obstacles,
                    collision=True,
                )
                pillar.shader = unlit_shader

        # Cabina cerrada con vidrio mirando al campo.
        _box(
            'Techo de cabina de comentaristas',
            (0, booth_y + 1.55, booth_center_z),
            (8.9, 0.28, 4.8),
            wall,
            obstacles,
            collision=True,
        )
        _box(
            'Panel posterior de cabina de comentaristas',
            (0, booth_y + 0.72, booth_center_z + side * 2.2),
            (8.9, 1.8, 0.18),
            wall,
            obstacles,
            collision=True,
        )
        for x in (-4.25, 4.25):
            _box(
                'Marco lateral de cabina de comentaristas',
                (x, booth_y + 0.72, booth_center_z),
                (0.18, 1.8, 4.8),
                wall,
                obstacles,
                collision=True,
            )

        # Vidrio frontal hacia el terreno.
        front_glass = Entity(
            name='Cristal frontal de cabina de comentaristas',
            model='cube',
            position=(0, booth_y + 0.72, booth_center_z - side * 2.2),
            scale=(8.5, 1.7, 0.08),
            color=glass,
            transparency=1,
            shader=unlit_shader,
        )
        _register_obstacle(
            obstacles,
            'Cristal frontal de cabina de comentaristas',
            (0, booth_y + 0.72, booth_center_z - side * 2.2),
            (8.5, 1.7, 0.08),
        )

        # Escritorio principal.
        _box(
            'Escritorio de comentaristas',
            (0, booth_y + 0.34, booth_center_z - side * 1.15),
            (6.6, 0.36, 0.92),
            desk,
        )

        # Tres comentaristas por cabina, mirando al campo.
        for px in (-2.1, 0.0, 2.1):
            commentator_figure(
                (px, booth_y + 0.05, booth_center_z - side * 0.85),
                facing_towards_field=True,
            )

        # Pantalla pequeña / monitor dentro de cabina.
        _box(
            'Monitor de comentaristas',
            (0, booth_y + 1.0, booth_center_z + side * 1.5),
            (2.2, 0.9, 0.10),
            rgb(18, 22, 28),
        )
        _box(
            'Pantalla encendida de comentaristas',
            (0, booth_y + 1.0, booth_center_z + side * 1.56),
            (1.9, 0.65, 0.03),
            rgb(90, 175, 225),
        )


# -----------------------------------------------------------------------------
# Cubiertas, torres y publicidad
# -----------------------------------------------------------------------------


def _build_roofs(obstacles):
    """Cubiertas visibles tipo estadio: cuatro alas sobre las tribunas.

    El rectángulo central del terreno de juego permanece abierto. Las cubiertas
    quedan directamente sobre las gradas, a una altura moderada para que se
    distingan desde la cámara del dron.
    """
    roof_top = rgb(83, 94, 108)
    roof_under = rgb(118, 130, 144)
    fascia = rgb(48, 59, 73)
    steel = rgb(155, 168, 182)
    light = rgb(220, 235, 248)

    roof_y = 21.5
    roof_thickness = 1.25

    # Alas laterales: cubren las filas de las tribunas longitudinales.
    for side in (-1, 1):
        roof = _box(
            'Cubierta visible de tribuna lateral',
            (0, roof_y, side * 53.5),
            (158.0, roof_thickness, 27.0),
            roof_top,
            obstacles,
            collision=True,
        )
        roof.shader = unlit_shader

        underside = _box(
            'Revestimiento inferior de cubierta lateral',
            (0, roof_y - 0.68, side * 53.5),
            (156.0, 0.18, 25.5),
            roof_under,
        )
        underside.shader = unlit_shader

        # Borde exterior grueso que hace reconocible la silueta de la cubierta.
        edge = _box(
            'Fascia exterior de cubierta lateral',
            (0, roof_y - 1.05, side * 66.2),
            (160.0, 2.1, 0.85),
            fascia,
        )
        edge.shader = unlit_shader

        inner = _box(
            'Fascia interior de cubierta lateral',
            (0, roof_y - 1.05, side * 40.5),
            (158.0, 2.1, 0.65),
            fascia,
        )
        inner.shader = unlit_shader

        led = _box(
            'Iluminación bajo cubierta lateral',
            (0, roof_y - 0.82, side * 40.2),
            (148.0, 0.22, 0.22),
            light,
        )
        led.shader = unlit_shader

        # Cerchas que cruzan el ancho de cada ala.
        for x in range(-70, 71, 14):
            beam = _box(
                'Cercha visible de cubierta lateral',
                (float(x), roof_y - 0.25, side * 53.5),
                (0.55, 0.55, 25.0),
                steel,
            )
            beam.shader = unlit_shader

    # Alas de fondo: cubren las tribunas situadas detrás de cada portería.
    for side in (-1, 1):
        roof = _box(
            'Cubierta visible de tribuna de fondo',
            (side * 67.0, roof_y, 0),
            (28.0, roof_thickness, 130.0),
            roof_top,
            obstacles,
            collision=True,
        )
        roof.shader = unlit_shader

        underside = _box(
            'Revestimiento inferior de cubierta de fondo',
            (side * 67.0, roof_y - 0.68, 0),
            (26.5, 0.18, 128.0),
            roof_under,
        )
        underside.shader = unlit_shader

        edge = _box(
            'Fascia exterior de cubierta de fondo',
            (side * 81.0, roof_y - 1.05, 0),
            (0.85, 2.1, 132.0),
            fascia,
        )
        edge.shader = unlit_shader

        inner = _box(
            'Fascia interior de cubierta de fondo',
            (side * 53.2, roof_y - 1.05, 0),
            (0.65, 2.1, 130.0),
            fascia,
        )
        inner.shader = unlit_shader

        led = _box(
            'Iluminación bajo cubierta de fondo',
            (side * 52.9, roof_y - 0.82, 0),
            (0.22, 0.22, 120.0),
            light,
        )
        led.shader = unlit_shader

        for z in range(-56, 57, 14):
            beam = _box(
                'Cercha visible de cubierta de fondo',
                (side * 67.0, roof_y - 0.25, float(z)),
                (26.0, 0.55, 0.55),
                steel,
            )
            beam.shader = unlit_shader

    # Pilares exteriores que sostienen las alas, detrás de las últimas filas.
    for side in (-1, 1):
        for x in (-70, -42, -14, 14, 42, 70):
            pillar = _box(
                'Pilar exterior de cubierta lateral',
                (float(x), 10.5, side * 65.0),
                (0.85, 21.0, 0.85),
                steel,
                obstacles,
                collision=True,
            )
            pillar.shader = unlit_shader

        for z in (-52, -26, 26, 52):
            pillar = _box(
                'Pilar exterior de cubierta de fondo',
                (side * 80.0, 10.5, float(z)),
                (0.85, 21.0, 0.85),
                steel,
                obstacles,
                collision=True,
            )
            pillar.shader = unlit_shader

def _build_enclosure(obstacles):
    """Muros perimetrales altos detrás de las tribunas.

    Las paredes cierran el recinto por sus cuatro lados y se conectan visualmente
    con las cubiertas. No se añade techo sobre el campo: el centro queda abierto.
    """
    wall_color = rgb(72, 84, 100)
    panel_color = rgb(91, 105, 122)
    dark_base = rgb(43, 53, 67)
    trim_color = rgb(158, 171, 185)
    led_color = rgb(220, 235, 248)

    wall_height = 22.0
    wall_y = wall_height / 2
    side_z = 65.0
    end_x = 80.0

    # Muros longitudinales visibles por encima y detrás de las últimas filas.
    for side in (-1, 1):
        wall = _box(
            'Muro perimetral lateral visible',
            (0, wall_y, side * side_z),
            (160.0, wall_height, 1.4),
            wall_color,
            obstacles,
            collision=True,
        )
        wall.shader = unlit_shader

        base = _box(
            'Zocalo oscuro muro lateral',
            (0, 1.0, side * (side_z - 0.78)),
            (158.0, 2.0, 0.12),
            dark_base,
        )
        base.shader = unlit_shader

        top = _box(
            'Remate superior muro lateral',
            (0, 21.8, side * (side_z - 0.78)),
            (160.0, 0.65, 0.18),
            trim_color,
        )
        top.shader = unlit_shader

        for x in range(-72, 73, 12):
            panel = _box(
                'Panel vertical muro lateral',
                (float(x), 11.5, side * (side_z - 0.78)),
                (0.28, 18.0, 0.14),
                panel_color,
            )
            panel.shader = unlit_shader

        led = _box(
            'Franja luminosa muro lateral',
            (0, 19.8, side * (side_z - 0.86)),
            (148.0, 0.28, 0.12),
            led_color,
        )
        led.shader = unlit_shader

    # Muros detrás de las tribunas de ambos fondos.
    for side in (-1, 1):
        wall = _box(
            'Muro perimetral de fondo visible',
            (side * end_x, wall_y, 0),
            (1.4, wall_height, 130.0),
            wall_color,
            obstacles,
            collision=True,
        )
        wall.shader = unlit_shader

        base = _box(
            'Zocalo oscuro muro de fondo',
            (side * (end_x - 0.78), 1.0, 0),
            (0.12, 2.0, 128.0),
            dark_base,
        )
        base.shader = unlit_shader

        top = _box(
            'Remate superior muro de fondo',
            (side * (end_x - 0.78), 21.8, 0),
            (0.18, 0.65, 130.0),
            trim_color,
        )
        top.shader = unlit_shader

        for z in range(-60, 61, 12):
            panel = _box(
                'Panel vertical muro de fondo',
                (side * (end_x - 0.78), 11.5, float(z)),
                (0.14, 18.0, 0.28),
                panel_color,
            )
            panel.shader = unlit_shader

        led = _box(
            'Franja luminosa muro de fondo',
            (side * (end_x - 0.86), 19.8, 0),
            (0.12, 0.28, 118.0),
            led_color,
        )
        led.shader = unlit_shader

    # Remates de esquina que unen las cuatro paredes sin invadir el campo.
    for sx in (-1, 1):
        for sz in (-1, 1):
            corner = _box(
                'Pilar de esquina del estadio',
                (sx * 79.2, 11.0, sz * 64.2),
                (2.0, 22.0, 2.0),
                dark_base,
                obstacles,
                collision=True,
            )
            corner.shader = unlit_shader

    # Diagnóstico en consola para confirmar que se está cargando esta versión.
    print('[STADIUM] CERRAMIENTO VISIBLE V3: cuatro muros + cuatro cubiertas perimetrales; cancha abierta')

def _build_advertising_boards(obstacles):
    board_colors = [rgb(190, 35, 42), rgb(235, 235, 235), rgb(35, 75, 175), rgb(230, 185, 35)]

    # Vallas laterales; se deja libre el área de las bancas en el costado sur.
    for side in (-1, 1):
        for index in range(13):
            x = -45.0 + index * 7.5
            if abs(x) < 12.0:
                continue  # acceso central a los túneles de jugadores
            _box(
                'Valla publicitaria',
                (x, 0.72, side * 40.7),
                (7.15, 1.44, 0.22),
                board_colors[index % len(board_colors)],
                obstacles,
                collision=True,
            )

    # Vallas cortas detrás de las porterías.
    for side in (-1, 1):
        for index in range(8):
            z = -28.0 + index * 8.0
            _box(
                'Valla publicitaria',
                (side * 57.8, 0.72, z),
                (0.22, 1.44, 7.5),
                board_colors[index % len(board_colors)],
                obstacles,
                collision=True,
            )



_DIGIT_SEGMENT_PATTERNS = {
    0: "abcdef",
    1: "bc",
    2: "abged",
    3: "abgcd",
    4: "fgbc",
    5: "afgcd",
    6: "afgecd",
    7: "abc",
    8: "abcdefg",
    9: "abfgcd",
}


def _make_score_digit(parent, center_x, center_y, z, led_color):
    """Crea un dígito LED de siete segmentos usando geometría, no fuentes."""
    off_color = rgb(28, 37, 50)
    segment_specs = {
        "a": ((0, 0.88), (1.12, 0.16, 0.08)),
        "g": ((0, 0.00), (1.12, 0.16, 0.08)),
        "d": ((0, -0.88), (1.12, 0.16, 0.08)),
        "f": ((-0.56, 0.44), (0.16, 0.78, 0.08)),
        "b": ((0.56, 0.44), (0.16, 0.78, 0.08)),
        "e": ((-0.56, -0.44), (0.16, 0.78, 0.08)),
        "c": ((0.56, -0.44), (0.16, 0.78, 0.08)),
    }
    segments = {}
    for name, (offset, size) in segment_specs.items():
        dx, dy = offset
        segments[name] = Entity(
            parent=parent,
            model="cube",
            position=(center_x + dx, center_y + dy, z),
            scale=size,
            color=off_color,
        )
    return {"segments": segments, "led_color": led_color}


def _set_score_digit(digit, value):
    pattern = _DIGIT_SEGMENT_PATTERNS.get(int(value), _DIGIT_SEGMENT_PATTERNS[0])
    for name, entity in digit["segments"].items():
        entity.color = digit["led_color"] if name in pattern else rgb(28, 37, 50)


def _build_scoreboards(obstacles):
    """Instala dos marcadores LED sobre pórticos estructurales de las tribunas de fondo.

    Cada pantalla tiene dos pilares que llegan hasta la estructura de la grada,
    una viga transversal, una carcasa y dígitos físicos de siete segmentos.
    Así no depende de que el texto 3D de Ursina se renderice correctamente.
    """
    _SCOREBOARD_TEXTS.clear()
    _SCOREBOARD_STATUS_TEXTS.clear()
    _SCOREBOARD_DIGITS.clear()

    frame_color = rgb(42, 51, 64)
    screen_color = rgb(5, 12, 23)
    steel = rgb(92, 103, 118)
    led_white = rgb(235, 244, 255)
    led_green = rgb(75, 225, 155)
    led_red = rgb(240, 65, 72)
    led_blue = rgb(65, 145, 255)

    for side in (-1, 1):
        # El frente local +Z mira al campo: cada panel está en el fondo opuesto.
        # En x positivo mira a -X; en x negativo mira a +X.
        screen = Entity(
            name=f"Marcador LED {'fondo este' if side > 0 else 'fondo oeste'}",
            position=(side * 58.5, 18.2, 0),
            rotation_y=-side * 90,
        )

        # Carcasa y superficie del panel.
        Entity(
            parent=screen, model="cube",
            scale=(20.5, 8.2, 0.95),
            color=frame_color,
        )
        Entity(
            parent=screen, model="cube",
            scale=(19.4, 7.15, 0.10),
            position=(0, 0, 0.53),
            color=screen_color,
        )
        Entity(
            parent=screen, model="cube",
            scale=(18.7, 0.08, 0.06),
            position=(0, 3.18, 0.61),
            color=rgb(70, 85, 105),
        )

        # Nombres de equipo y franjas de color. El marcador numérico no depende
        # de Text: los dígitos se construyen como segmentos geométricos.
        try:
            Text(
                parent=screen, text="ROJO",
                position=(-5.25, 1.75, 0.66),
                scale=0.78, color=led_red,
            )
            Text(
                parent=screen, text="AZUL",
                position=(3.65, 1.75, 0.66),
                scale=0.78, color=led_blue,
            )
            status = Text(
                parent=screen, text="PARTIDO EN JUEGO",
                position=(-2.55, -2.45, 0.66),
                scale=0.62, color=led_green,
            )
        except Exception:
            status = None

        Entity(
            parent=screen, model="cube",
            position=(-4.2, 1.42, 0.64),
            scale=(3.2, 0.10, 0.06), color=led_red,
        )
        Entity(
            parent=screen, model="cube",
            position=(4.2, 1.42, 0.64),
            scale=(3.2, 0.10, 0.06), color=led_blue,
        )

        red_digits = [
            _make_score_digit(screen, -3.75, -0.20, 0.68, led_red),
            _make_score_digit(screen, -2.05, -0.20, 0.68, led_red),
        ]
        blue_digits = [
            _make_score_digit(screen, 2.05, -0.20, 0.68, led_blue),
            _make_score_digit(screen, 3.75, -0.20, 0.68, led_blue),
        ]
        Entity(
            parent=screen, model="cube",
            position=(0, -0.20, 0.68),
            scale=(0.72, 0.16, 0.08),
            color=led_white,
        )

        _SCOREBOARD_DIGITS.append({
            "red": red_digits,
            "blue": blue_digits,
            "status": status,
        })

        # Pórtico de soporte: dos pilares anclados a la tribuna y una viga.
        # El eje local X se transforma en el ancho de la tribuna al rotar el panel.
        for local_x in (-8.35, 8.35):
            Entity(
                parent=screen, model="cube",
                position=(local_x, -10.8, -0.30),
                scale=(0.72, 14.4, 0.72),
                color=steel,
            )
            Entity(
                parent=screen, model="cube",
                position=(local_x, -17.55, -0.30),
                scale=(1.35, 1.0, 1.35),
                color=_CONCRETE_DARK,
            )
            _register_obstacle(
                obstacles,
                "Pilar estructural de marcador LED",
                (side * 58.5, 7.2, side * local_x),
                (0.78, 14.4, 0.78),
            )

        Entity(
            parent=screen, model="cube",
            position=(0, -3.80, -0.32),
            scale=(17.2, 0.62, 0.90),
            color=steel,
        )
        _register_obstacle(
            obstacles,
            "Viga estructural de marcador LED",
            (side * 58.5, 14.40, 0),
            (0.90, 0.70, 17.2),
        )

        # El panel está físicamente apoyado en el pórtico.
        _register_obstacle(
            obstacles,
            "Pantalla LED de marcador",
            (side * 58.5, 18.2, 0),
            (1.05, 8.2, 20.5),
        )

    # Arrancar ambos marcadores en 0-0.
    update_scoreboard(0, 0)


def update_scoreboard(score_red=0, score_blue=0, status="PARTIDO EN JUEGO"):
    """Actualiza los dígitos LED físicos desde el estado de match.get_state()."""
    try:
        red = max(0, min(99, int(score_red)))
    except (TypeError, ValueError):
        red = 0
    try:
        blue = max(0, min(99, int(score_blue)))
    except (TypeError, ValueError):
        blue = 0

    red_tens, red_units = divmod(red, 10)
    blue_tens, blue_units = divmod(blue, 10)

    for board in tuple(_SCOREBOARD_DIGITS):
        # El eje horizontal local de las pantallas queda invertido al mirarlas
        # desde la cancha. Se asignan unidades y decenas en orden inverso para
        # que el marcador se lea de izquierda a derecha (01, no 10).
        for digit, value in zip(board["red"], (red_units, red_tens)):
            _set_score_digit(digit, value)
        for digit, value in zip(board["blue"], (blue_units, blue_tens)):
            _set_score_digit(digit, value)
        if board.get("status") is not None:
            try:
                board["status"].text = str(status)
            except Exception:
                pass



def _build_light_tower(x, z, obstacles):
    pole_height = 34.0
    _box(
        'Torre de iluminación',
        (x, pole_height / 2, z),
        (0.82, pole_height, 0.82),
        rgb(103, 110, 118),
        obstacles,
        collision=True,
    )

    # Plataforma superior y panel de focos.
    _box(
        'Estructura de reflectores',
        (x, pole_height + 0.8, z),
        (7.2, 1.6, 2.0),
        rgb(55, 61, 70),
        obstacles,
        collision=True,
    )
    for index in range(7):
        lamp_x = x - 2.8 + index * 0.93
        _box(
            'Reflector',
            (lamp_x, pole_height + 0.85, z - 0.12),
            (0.58, 0.72, 0.22),
            rgb(255, 244, 205),
        )

    _add_point_light((x, pole_height + 0.8, z))


def _build_lighting(obstacles):
    for sx in (-1, 1):
        for sz in (-1, 1):
            _build_light_tower(sx * 82.0, sz * 69.0, obstacles)


# -----------------------------------------------------------------------------
# API pública del módulo
# -----------------------------------------------------------------------------


def build_stadium():
    """Construye el escenario y devuelve los obstáculos para el dron.

    Cada obstáculo se entrega como (nombre, centro_xyz, tamaño_xyz), con
    dimensiones completas. Asientos y espectadores se agrupan en mallas
    estáticas para acelerar la creación del escenario.
    """
    print('[STADIUM] V5 ACTIVA: cabinas ancladas al suelo con cuatro pilares por cabina; cubiertas visibles')
    flight_obstacles = []
    rng = random.Random(2026)

    # Tres mallas visuales reemplazan miles de entidades independientes.
    steps_batch = _MeshBatch()
    seats_batch = _MeshBatch()
    crowd_batch = _MeshBatch()

    _build_pitch()

    for side in (-1, 1):
        _build_goal(side, flight_obstacles)
    _build_corner_flags(flight_obstacles)

    for side in (-1, 1):
        _build_stand(
            'long', side, flight_obstacles, rng,
            steps_batch, seats_batch, crowd_batch,
        )
        _build_stand(
            'end', side, flight_obstacles, rng,
            steps_batch, seats_batch, crowd_batch,
        )

    # Crear las mallas al final evita construir y combinar miles de Entity.
    steps_batch.create_entity('Gradas agrupadas')
    seats_batch.create_entity('Asientos agrupados')
    crowd_batch.create_entity('Publico agrupado')

    _build_advertising_boards(flight_obstacles)
    _build_player_tunnels(flight_obstacles)
    _build_scoreboards(flight_obstacles)
    _build_roofs(flight_obstacles)
    _build_enclosure(flight_obstacles)
    _build_lighting(flight_obstacles)

    return flight_obstacles


def build_bench(x, kit, flight_obstacles):
    """Construye una cabina/dugout cerrada con vidrio, techo y suplentes sentados."""
    z = -37.35
    width = 10.6
    depth = 3.35
    height = 3.05
    frame = rgb(38, 47, 58)
    glass = rgb(150, 205, 230, 58)
    floor_color = rgb(54, 62, 72)
    team_color = kit

    def glass_panel(name, center, size):
        panel = Entity(
            model="cube",
            position=center,
            scale=size,
            color=glass,
            transparency=1,
        )
        _register_obstacle(flight_obstacles, name, center, size)
        return panel

    # Plataforma elevada y cubierta rígida: la cabina ya no parece una fila
    # de sillas descubiertas.
    _box(
        "Plataforma de cabina técnica",
        (x, 0.16, z),
        (width, 0.32, depth),
        floor_color,
        flight_obstacles,
        collision=True,
    )
    _box(
        "Techo de cabina de suplentes",
        (x, height, z),
        (width + 0.35, 0.24, depth + 0.35),
        frame,
        flight_obstacles,
        collision=True,
    )
    _box(
        "Fascia frontal de cabina",
        (x, height - 0.22, z + depth / 2 + 0.12),
        (width + 0.10, 0.42, 0.20),
        team_color,
        flight_obstacles,
        collision=True,
    )
    _box(
        "Fascia posterior de cabina",
        (x, height - 0.22, z - depth / 2 - 0.12),
        (width + 0.10, 0.42, 0.20),
        frame,
        flight_obstacles,
        collision=True,
    )

    # Paneles de cristal en frente, fondo y laterales. El frente es transparente
    # para que se vean los suplentes, pero sigue cerrando la cabina.
    panel_y = 1.62
    panel_h = 2.45
    glass_panel(
        "Cristal frontal de cabina",
        (x, panel_y, z + depth / 2),
        (width - 0.34, panel_h, 0.07),
    )
    glass_panel(
        "Cristal posterior de cabina",
        (x, panel_y, z - depth / 2),
        (width - 0.34, panel_h, 0.07),
    )
    for dx in (-width / 2, width / 2):
        glass_panel(
            "Cristal lateral de cabina",
            (x + dx, panel_y, z),
            (0.07, panel_h, depth - 0.20),
        )

    # Pilares metálicos de las cuatro esquinas y montantes intermedios.
    for dx in (-width / 2, width / 2):
        for dz in (-depth / 2, depth / 2):
            _box(
                "Pilar de cabina técnica",
                (x + dx, height / 2, z + dz),
                (0.18, height, 0.18),
                frame,
                flight_obstacles,
                collision=True,
            )
    for dx in (-width / 2 + 0.15, width / 2 - 0.15):
        _box(
            "Montante frontal de cabina",
            (x + dx, height / 2, z + depth / 2),
            (0.12, height, 0.12),
            frame,
            flight_obstacles,
            collision=True,
        )
        _box(
            "Montante posterior de cabina",
            (x + dx, height / 2, z - depth / 2),
            (0.12, height, 0.12),
            frame,
            flight_obstacles,
            collision=True,
        )

    # Borde inferior y señalización del equipo.
    _box(
        "Zócalo frontal de cabina",
        (x, 0.58, z + depth / 2 + 0.05),
        (width - 0.25, 0.48, 0.18),
        frame,
    )
    _box(
        "Panel identificador del equipo en cabina",
        (x, 2.68, z + depth / 2 + 0.20),
        (3.0, 0.30, 0.08),
        team_color,
    )

    # Siete plazas individuales con cojín y respaldo.
    for index in range(7):
        px = x - 3.95 + index * 1.32
        seat_color = team_color if index < 5 else rgb(55, 60, 68)
        _box(
            "Asiento individual de suplente",
            (px, 0.72, z - 0.62),
            (0.92, 0.18, 0.76),
            seat_color,
        )
        _box(
            "Respaldo de asiento de suplente",
            (px, 1.12, z - 0.94),
            (0.92, 0.72, 0.16),
            seat_color,
        )

        holder = Entity(position=(px, 0.02, z - 0.42))
        make_person(
            holder,
            team_color if index < 5 else rgb(48, 54, 64),
            sitting=True,
            role="MF" if index < 5 else "COACH",
            number=index + 12 if index < 5 else None,
        )

    # Línea del área técnica frente a la cabina.
    line(x, -35.55, 10.8, 0.10)
    line(x - 5.4, -36.55, 0.10, 2.0)
    line(x + 5.4, -36.55, 0.10, 2.0)

def build_drone_base(drone):
    """Dibuja una plataforma de aterrizaje en la posición inicial del dron."""
    base_x, _, base_z = drone.home
    _box(
        'Plataforma de despegue',
        (base_x, 0.035, base_z),
        (3.6, 0.07, 3.6),
        rgb(30, 40, 50),
    )

    # Marcas tipo helipuerto: perímetro, letra H y cuatro luces de esquina.
    _draw_arc(base_x, base_z, 1.45, 0, 2 * math.pi, segments=48, y=0.085, thickness=0.10)
    line(base_x - 0.48, base_z, 0.12, 1.15, y=0.09)
    line(base_x + 0.48, base_z, 0.12, 1.15, y=0.09)
    line(base_x, base_z, 1.05, 0.12, y=0.09)

    for dx in (-1.35, 1.35):
        for dz in (-1.35, 1.35):
            Entity(
                model='sphere',
                scale=(0.16, 0.08, 0.16),
                position=(base_x + dx, 0.11, base_z + dz),
                color=rgb(70, 220, 150),
            )


__all__ = ['build_stadium', 'build_bench', 'build_drone_base', 'update_scoreboard', 'line']
