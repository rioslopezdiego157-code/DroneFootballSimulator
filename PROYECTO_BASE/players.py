"""Persona 2: modelos humanos articulados y animaciones procedurales.

Actualización visual coordinada:
- Los jugadores de campo conservan el color de uniforme recibido desde match.KITS.
- El árbitro usa amarillo/negro.
- Los porteros usan verde de alta visibilidad.
- Entrenadores y cuerpo técnico usan gris oscuro.
"""
from ursina import Entity, Color, Text, Mesh
from ursina.shaders import unlit_shader
import math
import random


def rgb(r, g, b):
    return Color(r / 255, g / 255, b / 255, 1)


SKINS = [
    rgb(240, 200, 170),
    rgb(200, 150, 110),
    rgb(140, 95, 65),
    rgb(95, 62, 42),
]


class PlayerVisual(Entity):
    def __init__(self, parent, kit, shorts, role='MF', number=None, sitting=False):
        super().__init__(parent=parent)
        rng = random.Random((number or 0) + int(parent.x * 100) + int(parent.z * 1000))
        skin = rng.choice(SKINS)
        hair = rng.choice([rgb(30, 22, 18), rgb(75, 45, 25), rgb(120, 85, 45)])
        white, black = rgb(245, 245, 245), rgb(25, 25, 30)

        # Acepta los nombres de rol usados para árbitro y asistentes en distintas ramas.
        if str(role).upper() in ('AR', 'ASSISTANT', 'ASSISTANT_REF', 'REFEREE'):
            role = 'REF'

        # Uniformes inequívocos para roles especiales. Los jugadores de campo
        # conservan exactamente el kit rojo/azul que entrega match.KITS.
        if role == 'REF':
            kit = rgb(250, 210, 35)       # árbitro amarillo
            shorts = rgb(25, 27, 32)
        elif role == 'GK':
            kit = rgb(65, 190, 105)       # portero verde de alta visibilidad
            shorts = rgb(25, 27, 32)
        elif role == 'COACH':
            kit = rgb(48, 55, 65)         # entrenador gris oscuro
            shorts = rgb(30, 32, 38)

        self.scale = rng.uniform(.96, 1.04)
        self.sitting = sitting
        self.role = role
        self.mode = "auto"
        self._geometry = {}
        self.phase = 0.0
        self.motion = 0.0
        self.action = None
        self.action_time = 0.0
        self.action_duration = 0.0

        def part(parent, pos, size, tint, model='sphere'):
            self._geometry.setdefault(parent, []).append((pos, size, tint, model))

        self.body = Entity(parent=self)
        part(self.body, (0, 1.22, 0), (.46, .57, .29), kit)
        part(self.body, (0, 1.00, 0), (.39, .26, .27), kit)
        part(self.body, (0, .88, 0), (.40, .25, .30), shorts)
        part(self.body, (0, 1.50, 0), (.14, .17, .14), skin)
        part(self.body, (0, 1.68, 0), (.24, .30, .24), skin)
        part(self.body, (0, 1.78, -.025), (.246, .13, .235), hair)
        part(self.body, (0, 1.65, .119), (.045, .065, .065), skin)

        for s in (-1, 1):
            part(self.body, (s * .118, 1.68, 0), (.045, .085, .06), skin)
            part(self.body, (s * .05, 1.70, .108), (.048, .024, .021), white)
            part(self.body, (s * .05, 1.70, .119), (.017, .019, .011), black)

        part(self.body, (0, 1.58, .116), (.068, .012, .012), rgb(100, 50, 45))
        part(self.body, (0, 1.47, .10), (.15, .035, .10), white)
        part(self.body, (-.11, 1.34, .142), (.075, .075, .016), white, 'cube')

        if role == 'REF':
            # Banda negra y pequeño bolsillo para distinguir al árbitro incluso
            # cuando la cámara está lejos del terreno.
            part(self.body, (0, 1.24, .151), (.31, .075, .025), black, 'cube')
            part(self.body, (.17, 1.30, .145), (.055, .055, .025), black, 'cube')
        elif role == 'GK':
            part(self.body, (0, 1.24, .151), (.28, .045, .025), white, 'cube')

        if number is not None:
            for z, rotation in ((.158, 180), (-.158, 0)):
                Text(
                    parent=self.body,
                    text=str(number),
                    position=(0, 1.28, z),
                    origin=(0, 0),
                    scale=5.0,
                    rotation_y=rotation,
                    color=white,
                    shader=unlit_shader,
                )

        if role == 'COACH':
            part(self.body, (0, 1.25, .15), (.025, .35, .02), white, 'cube')
        if role == 'REF':
            part(self.body, (0, 1.28, .16), (.04, .055, .02), white, 'cube')

        self.legs = []
        self.knees = []
        self.arms = []
        self.elbows = []
        for s in (-1, 1):
            hip = Entity(parent=self.body, position=(s * .115, .82, 0))
            part(hip, (0, -.15, 0), (.195, .34, .21), shorts)
            part(hip, (0, -.30, 0), (.145, .16, .16), skin)
            knee = Entity(parent=hip, position=(0, -.37, 0))
            part(knee, (0, -.16, 0), (.14, .33, .15), kit if role != 'REF' else black)
            part(knee, (0, -.035, 0), (.15, .045, .16), white)
            part(knee, (0, -.36, .065), (.16, .13, .28), black)
            part(knee, (0, -.345, .16), (.15, .035, .065), white)
            self.legs.append(hip)
            self.knees.append(knee)

            shoulder = Entity(parent=self.body, position=(s * .245, 1.40, 0), rotation_z=s * 9)
            part(shoulder, (0, -.08, 0), (.18, .24, .19), kit)
            part(shoulder, (0, -.20, 0), (.12, .24, .13), skin)
            elbow = Entity(parent=shoulder, position=(0, -.30, 0))
            part(elbow, (0, -.11, 0), (.105, .24, .11), skin)
            part(elbow, (0, -.25, 0), (.13, .15, .12), white if role == 'GK' else skin)
            self.arms.append(shoulder)
            self.elbows.append(elbow)

        # Una malla por articulación, en lugar de una entidad por detalle.
        for pivot, parts in self._geometry.items():
            # Un material por color evita que basic_lighting_shader convierta
            # camisetas, piel y pantalones en el mismo gris.
            for mesh, tint in build_mesh(parts):
                Entity(
                    parent=pivot,
                    model=mesh,
                    color=tint,
                    shader=unlit_shader,
                )
        self._geometry.clear()

        if sitting:
            self.body.y = -.34
            for hip, knee in zip(self.legs, self.knees):
                hip.rotation_x = -90
                knee.rotation_x = 90
            for arm, elbow in zip(self.arms, self.elbows):
                arm.rotation_x = -20
                elbow.rotation_x = -35

    def set_position(self, position):
        self.parent.position = position

    def set_rotation(self, rotation):
        self.parent.rotation = rotation

    def play_animation(self, name):
        durations = {
            'kick': .48, 'save': .70, 'dive_left': .80,
            'dive_right': .80, 'celebrate': 2.0, 'jump': .65,
        }
        if name in durations:
            self.action = name
            self.action_time = 0.
            self.action_duration = durations[name]
        elif name in ('idle', 'walk', 'run', 'auto'):
            self.mode = name
            self.action = None
        else:
            raise ValueError('Animacion desconocida: ' + name)

    def update_visual(self, dt, speed=0.):
        self.animate(dt, speed)

    def animate(self, dt, speed=0.):
        if self.sitting:
            return
        speed = {'idle': 0., 'walk': 2., 'run': 6.}.get(self.mode, speed)
        target = min(1., max(0., speed / 5.5))
        self.motion += (target - self.motion) * min(1., dt * 10)
        m = self.motion
        running = min(1., max(0., (speed - 2.5) / 3.))
        self.phase += dt * (4 + 8 * m)
        self.body.y = .035 * m * (1 - math.cos(self.phase * 2))
        self.body.rotation_z = 2 * m * math.sin(self.phase)
        self.body.rotation_x = 9 * running
        for i in range(2):
            wave = math.sin(self.phase + i * math.pi)
            self.legs[i].rotation_x = wave * (30 + 20 * running) * m
            self.knees[i].rotation_x = max(0., -wave) * (35 + 25 * running) * m
            self.arms[i].rotation_x = -wave * 35 * m
            self.arms[i].rotation_z = (-1 if i == 0 else 1) * 9
            self.elbows[i].rotation_x = -15 - 45 * running

        if self.action:
            self.action_time += dt
            t = min(1., self.action_time / self.action_duration)
            arc = math.sin(math.pi * t)
            if self.action == 'kick':
                self.legs[1].rotation_x = (
                    45 * math.sin(min(1., t * 4) * math.pi)
                    - 80 * math.sin(max(0., (t - .25) / .75) * math.pi)
                )
                self.knees[1].rotation_x = 45 * arc
                self.arms[0].rotation_x = -35 * arc
            elif self.action == 'jump':
                self.body.y = .45 * arc
                for i in range(2):
                    self.legs[i].rotation_x = -25 * arc
                    self.knees[i].rotation_x = 55 * arc
                    self.arms[i].rotation_x = -100 * arc
            elif self.action == 'celebrate':
                self.body.y = .24 * abs(math.sin(3 * math.pi * t))
                for i in range(2):
                    self.arms[i].rotation_x = -155 * arc
                    self.arms[i].rotation_z = (-1 if i == 0 else 1) * (9 + 35 * arc)
            elif self.action == 'save':
                self.body.y = .28 * arc
                for i in range(2):
                    self.arms[i].rotation_x = -125 * arc
                    self.elbows[i].rotation_x = -25 * arc
                    self.knees[i].rotation_x = 35 * arc
            elif self.action.startswith('dive'):
                side = -1 if self.action == 'dive_left' else 1
                self.body.rotation_z = side * 75 * arc
                self.body.y = .5 * arc
                for i in range(2):
                    self.arms[i].rotation_x = -155 * arc
                    self.knees[i].rotation_x = 20 * arc
            if t >= 1:
                self.action = None


def build_mesh(parts):
    """Devuelve mallas agrupadas por color para mantener los uniformes visibles."""
    groups = {}

    def color_key(tint):
        try:
            return tuple(round(float(channel), 5) for channel in tint)
        except TypeError:
            return (repr(tint),)

    for pos, size, tint, model in parts:
        key = color_key(tint)
        group = groups.setdefault(key, {
            "tint": tint,
            "vertices": [],
            "normals": [],
            "triangles": [],
        })
        vertices = group["vertices"]
        normals = group["normals"]
        triangles = group["triangles"]
        base = len(vertices)

        if model == 'cube':
            for axis in range(3):
                for sign in (-1, 1):
                    u, v = (axis + 1) % 3, (axis + 2) % 3
                    face_start = len(vertices)
                    for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        q = [0., 0., 0.]
                        q[axis] = sign * .5
                        q[u] = a * .5
                        q[v] = b * .5
                        vertices.append(tuple(
                            pos[k] + q[k] * size[k] for k in range(3)
                        ))
                        normal = [0., 0., 0.]
                        normal[axis] = sign
                        normals.append(tuple(normal))
                    if sign == 1:
                        triangles.extend((
                            (face_start, face_start + 1, face_start + 2),
                            (face_start, face_start + 2, face_start + 3),
                        ))
                    else:
                        triangles.extend((
                            (face_start, face_start + 2, face_start + 1),
                            (face_start, face_start + 3, face_start + 2),
                        ))
        else:
            rings, segments = 6, 10
            for i in range(rings + 1):
                theta = math.pi * i / rings
                for j in range(segments):
                    phi = 2 * math.pi * j / segments
                    q = (
                        math.sin(theta) * math.cos(phi),
                        math.cos(theta),
                        math.sin(theta) * math.sin(phi),
                    )
                    vertices.append(tuple(
                        pos[k] + q[k] * size[k] * .5 for k in range(3)
                    ))
                    normal = [q[k] / size[k] for k in range(3)]
                    length = math.sqrt(sum(value * value for value in normal)) or 1.0
                    normals.append(tuple(value / length for value in normal))
            for i in range(rings):
                for j in range(segments):
                    a = base + i * segments + j
                    b = base + i * segments + (j + 1) % segments
                    c = a + segments
                    d = b + segments
                    triangles.extend(((a, b, c), (b, d, c)))

    result = []
    for group in groups.values():
        mesh = Mesh(
            vertices=group["vertices"],
            triangles=group["triangles"],
            normals=group["normals"],
            static=True,
        )
        result.append((mesh, group["tint"]))
    return result


def make_person(parent, kit, shorts=None, sitting=False, skin=None, role='MF', number=None):
    return PlayerVisual(
        parent,
        kit,
        shorts if shorts is not None else rgb(30, 30, 30),
        role=role,
        number=number,
        sitting=sitting,
    )
