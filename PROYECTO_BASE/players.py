"""Persona 2: mallas articuladas, uniformes y animaciones de futbolistas."""
import math
import random
from itertools import groupby

from ursina import Color, Entity, Mesh, Shader


def rgb(r, g, b):
    return Color(r / 255, g / 255, b / 255, 1)


SKINS = [rgb(240, 200, 170), rgb(200, 150, 110), rgb(140, 95, 65), rgb(95, 62, 42)]
HAIR = [rgb(26, 20, 17), rgb(54, 34, 24), rgb(111, 74, 37), rgb(169, 122, 65)]
WHITE = rgb(245, 245, 245)
DARK = rgb(24, 26, 32)
BOOT_COLORS = [DARK, WHITE, rgb(238, 95, 35), rgb(223, 205, 49), rgb(65, 141, 192)]
ACTION_DURATIONS = {
    'kick': .48, 'keeper_kick': .65, 'roll_out': .55,
    'save': .62, 'save_low': .66, 'dive_left': .87, 'dive_right': .87,
    'celebrate': 2.0, 'jump': .65,
}
JERSEY_DIGITS = (
    ('111', '101', '101', '101', '111'), ('010', '110', '010', '010', '111'),
    ('111', '001', '111', '100', '111'), ('111', '001', '111', '001', '111'),
    ('101', '101', '111', '001', '001'), ('111', '100', '111', '001', '111'),
    ('111', '100', '111', '101', '111'), ('111', '001', '010', '010', '010'),
    ('111', '101', '111', '101', '111'), ('111', '101', '111', '001', '111'),
)

# The scene shader does not read mesh vertex colors. Keep the kit, skin and hair
# colors in one mesh per joint and light them with a soft directional fill.
PLAYER_SHADER = Shader(
    name='football_player', language=Shader.GLSL,
    vertex='''
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
in vec3 p3d_Normal;
out vec4 material_color;
out vec3 world_normal;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    world_normal = transpose(inverse(mat3(p3d_ModelMatrix))) * p3d_Normal;
    material_color = p3d_Color;
}
''',
    fragment='''
#version 140
in vec4 material_color;
in vec3 world_normal;
out vec4 fragColor;
void main() {
    vec3 normal = normalize(world_normal);
    float key = max(0.0, dot(normal, normalize(vec3(-0.45, 0.85, 0.30))));
    float fill = max(0.0, dot(normal, normalize(vec3(0.55, 0.45, -0.70))));
    fragColor = vec4(material_color.rgb * (0.67 + 0.26 * key + 0.14 * fill),
                     material_color.a);
}
''',
)

# Profiles list height and horizontal radius. The same profiles serve garments
# and tapered limbs, while ellipsoids are reserved for soft features.
SHIRT = ((-.50, .77), (-.46, .84), (-.26, .85), (.05, .95), (.28, 1),
         (.40, .89), (.48, .62), (.50, .34))
SLEEVE = ((-.50, .79), (-.42, .88), (.12, 1), (.31, .96), (.46, .74), (.50, .48))
SHORTS = ((-.50, .82), (-.45, .91), (-.10, .99), (.37, 1), (.50, .88))
LIMB = ((-.50, .52), (-.40, .74), (.05, 1), (.36, .89), (.50, .63))
SOCK = ((-.50, .67), (-.40, .70), (.12, .91), (.43, 1), (.50, .97))
TRIM = ((-.50, 1), (.50, 1))
HEAD = ((-.50, .14), (-.46, .51), (-.31, .76), (-.14, .92),
        (.11, 1), (.30, .95), (.43, .70), (.50, .18))
SOLE = ((-.50, .83), (-.29, 1), (.25, 1), (.50, .88))
PALM = ((-.50, .74), (-.38, .94), (.04, 1), (.32, .85), (.50, .66))
DIGIT = ((-.50, .19), (-.43, .62), (-.28, .88), (.13, .94), (.50, .91))
SHIRT_Y = 1.18
SHIRT_SIZE = (.465, .55, .30)
SHIRT_SEGMENTS = 20


def pose_weight(progress, peak):
    amount = progress / peak if progress < peak else (1 - progress) / (1 - peak)
    return amount * amount * (3 - 2 * amount)


def shirt_surface(x, y, side):
    """Project a small uniform graphic onto the same profile used by the mesh."""
    level = (y - SHIRT_Y) / SHIRT_SIZE[1]
    for (lower, narrow), (upper, wide) in zip(SHIRT, SHIRT[1:]):
        if lower <= level <= upper:
            radius = narrow + (wide - narrow) * (level - lower) / (upper - lower)
            break
    else:
        radius = SHIRT[0 if level < SHIRT[0][0] else -1][1]
    rx, rz = .5 * SHIRT_SIZE[0] * radius, .5 * SHIRT_SIZE[2] * radius
    for index in range(SHIRT_SEGMENTS // 2):
        a = math.tau * (index + .5) / SHIRT_SEGMENTS
        b = a + math.tau / SHIRT_SEGMENTS
        left, right = rx * math.cos(b), rx * math.cos(a)
        if left <= x <= right:
            depth = rz * (math.sin(b) + (math.sin(a) - math.sin(b)) * (x - left) / (right - left))
            return side * (depth + .0018)
    return side * .002


def add_hand(part, elbow, side, skin, goalkeeper):
    tint = WHITE if goalkeeper else skin
    fit = 1.13 if goalkeeper else 1.0
    part(elbow, (0, -.252, .012), (.075 * fit, .093, .047 * fit), tint, PALM)
    # Index to little finger, mirrored on the opposite hand. The staggered ends
    # and flatter palm keep the silhouette readable without separate finger bones.
    for offset, length, width in ((-.026, .059, .019), (-.008, .067, .019),
                                  (.010, .063, .018), (.027, .050, .016)):
        x = side * offset * fit
        part(elbow, (x, -.284 - length * .31, .014),
             (width * fit, length * fit, .024 * fit), tint, DIGIT)
    part(elbow, (-side * .037 * fit, -.267, .029),
         (.024 * fit, .048 * fit, .029 * fit), tint, DIGIT)
    if goalkeeper:
        blue = rgb(43, 96, 143)
        part(elbow, (0, -.209, .009), (.076, .027, .069), DARK, TRIM)
        part(elbow, (0, -.256, -.010), (.062, .059, .010), blue, PALM)


class PlayerVisual(Entity):
    def __init__(self, parent, kit, shorts, role='MF', number=None, sitting=False, skin=None):
        super().__init__(parent=parent)
        rng = random.Random((number or 0) + int(parent.x * 100) + int(parent.z * 1000))
        skin = skin if skin is not None else rng.choice(SKINS)
        hair = rng.choice(HAIR)
        height = rng.uniform(.90, 1.07) + (.045 if role == 'GK' else 0)
        build = rng.uniform(.88, 1.12)
        self.scale = (build, height, .95 + (build - 1) * .45)
        lettering = DARK if (kit.r * .21 + kit.g * .72 + kit.b * .07) > .68 else WHITE
        trim = WHITE if role != 'REF' else rgb(100, 107, 118)
        boot = rng.choice(BOOT_COLORS)
        self.sitting = sitting
        self.role = role
        self.mode = 'auto'
        self.phase = rng.uniform(0, math.tau)
        self.gait = rng.uniform(.95, 1.05)
        self.kick_leg = 0 if rng.random() < .23 else 1
        self.motion = 0.0
        self.action = None
        self.action_time = 0.0
        self.action_duration = 0.0
        geometry = {}

        def part(pivot, pos, size, tint, shape='sphere'):
            geometry.setdefault(pivot, []).append((pos, size, tint, shape))

        self.body = Entity(parent=self)
        part(self.body, (0, SHIRT_Y, 0), SHIRT_SIZE, kit, SHIRT)
        part(self.body, (0, .893, 0), (.355, .185, .232), shorts, SHORTS)
        part(self.body, (0, 1.455, .008), (.121, .167, .129), skin, LIMB)
        part(self.body, (0, 1.432, 0), (.166, .020, .153), trim, TRIM)
        face_width = rng.uniform(.185, .222)
        part(self.body, (0, 1.625, .014), (face_width, .248, .196), skin, HEAD)
        hairstyle = rng.choice(('shaved', 'short', 'curly', 'swept'))
        if hairstyle != 'shaved':
            top = .11 if hairstyle in ('curly', 'swept') else .085
            part(self.body, (.014 if hairstyle == 'swept' else 0, 1.716, -.007),
                 (face_width * 1.01, top, .200), hair)
            part(self.body, (0, 1.655, -.059), (face_width * .94, .129, .097), hair)
            if hairstyle == 'curly':
                for offset in (-.065, -.026, .023, .062):
                    part(self.body, (offset, 1.744 + rng.uniform(-.012, .012), -.014),
                         (.067, .054, .12), hair)
        for side in (-1, 1):
            part(self.body, (side * face_width * .49, 1.632, .004), (.035, .057, .039), skin)
            part(self.body, (side * .037, 1.654, .106), (.024, .009, .009), DARK)
        part(self.body, (0, 1.62, .107), (.029, .039, .031), skin)
        if rng.randrange(4) == 0:
            part(self.body, (0, 1.547, .074), (.089, .043, .062), hair)

        if role == 'REF':
            part(self.body, (-.085, 1.31, 1), (.052, .062, 1), WHITE, 'decal')
        elif role == 'COACH':
            part(self.body, (0, 1.26, 1), (.028, .24, 1), trim, 'decal')
        else:
            part(self.body, (-.104, 1.32, 1), (.040, .046, 1), trim, 'decal')
            part(self.body, (0, 1.17, 1), (.183, .017, 1), trim, 'decal')
        if number is not None:
            digits = [JERSEY_DIGITS[int(digit)] for digit in str(number)]
            for row in range(5):
                pixels = '0'.join(digit[row] for digit in digits)
                center = (len(pixels) - 1) / 2
                column = 0
                for pixel, group in groupby(pixels):
                    run = len(list(group))
                    if pixel == '1':
                        x = (column + (run - 1) / 2 - center) * .026
                        part(self.body, (x, 1.34 - row * .033, -1),
                             (.026 * run, .033, 1), lettering, 'decal')
                    column += run

        self.legs, self.knees, self.arms, self.elbows = [], [], [], []
        for side in (-1, 1):
            hip = Entity(parent=self.body, position=(side * .102, .83, 0))
            part(hip, (0, -.078, 0), (.171, .274, .196), shorts, SHORTS)
            part(hip, (0, -.277, 0), (.123, .195, .139), skin if role != 'COACH' else shorts, LIMB)
            knee = Entity(parent=hip, position=(0, -.369, 0))
            sock = kit if role not in ('REF', 'COACH') else DARK
            part(knee, (0, -.005, 0), (.108, .102, .117), skin if role != 'COACH' else shorts)
            part(knee, (0, -.161, 0), (.116, .313, .139), sock, SOCK)
            part(knee, (0, -.043, 0), (.122, .019, .145), trim, TRIM)
            part(knee, (0, -.071, 0), (.118, .013, .143), trim, TRIM)
            part(knee, (0, -.371, .058), (.121, .100, .232), boot)
            part(knee, (0, -.411, .058), (.123, .026, .226), DARK, SOLE)
            part(knee, (0, -.329, .076), (.055, .011, .057), trim)
            self.legs.append(hip)
            self.knees.append(knee)

            shoulder = Entity(parent=self.body, position=(side * .215, 1.381, 0), rotation_z=-side * 18)
            long_sleeves = role in ('GK', 'COACH') or (number or 0) % 5 == 1
            part(shoulder, (0, -.078, 0), (.151, .233, .168), kit, SLEEVE)
            part(shoulder, (0, -.183, 0), (.130, .017, .142), trim, TRIM)
            arm_color = kit if long_sleeves else skin
            part(shoulder, (0, -.236, 0), (.104, .189, .115), arm_color, LIMB)
            elbow = Entity(parent=shoulder, position=(0, -.298, 0))
            part(elbow, (0, -.004, 0), (.093, .088, .096), arm_color)
            part(elbow, (0, -.102, 0), (.094, .223, .098), arm_color, LIMB)
            add_hand(part, elbow, side, skin, role == 'GK')
            self.arms.append(shoulder)
            self.elbows.append(elbow)

        for pivot, parts in geometry.items():
            Entity(parent=pivot, model=build_mesh(parts), shader=PLAYER_SHADER)
        if sitting:
            self.body.y = -.34
            for hip, knee in zip(self.legs, self.knees):
                hip.rotation_x, knee.rotation_x = -90, 90
            for arm, elbow in zip(self.arms, self.elbows):
                arm.rotation_x, elbow.rotation_x = -20, -35

    def set_position(self, position):
        self.parent.position = position

    def set_rotation(self, rotation):
        self.parent.rotation = rotation

    def play_animation(self, name):
        if name in ACTION_DURATIONS:
            self.action = name
            self.action_time = 0.
            self.action_duration = ACTION_DURATIONS[name]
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
        self.motion += (max(0., speed) - self.motion) * (1 - math.exp(-dt * 10))
        stride = min(1., self.motion / 2.1)
        running = min(1., max(0., (self.motion - 2.3) / 3.1))
        referee = self.role == 'REF'
        cadence = min(2.65, self.motion / (1.25 + (.77 if referee else .90) * running))
        self.phase = (self.phase + math.tau * dt * cadence * self.gait) % math.tau
        swing = math.sin(self.phase)
        self.body.x = .012 * stride * swing
        self.body.y = (.008 + (.017 if referee else .023) * running) * stride * (1 - math.cos(self.phase * 2))
        self.body.rotation_z = 1.9 * stride * swing
        self.body.rotation_x = 2 * stride + (4.5 if referee else 10) * running
        self.body.rotation_y = -(3.5 if referee else 6) * stride * swing
        for i in range(2):
            direction = -1 if i == 0 else 1
            angle = self.phase + i * math.pi
            wave = math.sin(angle)
            recovering = max(0., -math.sin(angle - .42))
            self.legs[i].rotation_x = wave * (22 + (16 if referee else 25) * running) * stride
            self.legs[i].rotation_y = -.55 * self.body.rotation_y
            self.knees[i].rotation_x = (4 + recovering ** 1.4 * (29 + (29 if referee else 46) * running)) * stride
            self.arms[i].rotation_x = -math.sin(angle + .16) * (18 + (14 if referee else 25) * running) * stride
            self.arms[i].rotation_z = -direction * (18 - 3 * running + 2.5 * stride * wave)
            self.elbows[i].rotation_x = -14 - (54 if referee else 51) * running - 12 * wave * running
        if self.action:
            self.action_time += dt
            t = min(1., self.action_time/self.action_duration)
            arc = math.sin(math.pi*t)
            if self.action in ('kick', 'keeper_kick'):
                side = self.kick_leg
                clearance = self.action == 'keeper_kick'
                windup = 43 * math.sin(min(1., t * 3.3) * math.pi)
                strike = (95 if clearance else 78) * math.sin(max(0., (t - .23) / .77) * math.pi)
                self.legs[side].rotation_x = self.legs[side].rotation_x * (1 - arc) + windup - strike
                self.knees[side].rotation_x += (47 if clearance else 37) * arc
                self.knees[1 - side].rotation_x += 13 * arc
                self.arms[1 - side].rotation_x -= (47 if clearance else 28) * arc
                self.body.rotation_y += (24 if clearance else 14) * arc * (1 if side else -1)
                if clearance:
                    self.body.rotation_x += 11 * arc
                    self.arms[side].rotation_x += 31 * arc
            elif self.action == 'roll_out':
                weight = pose_weight(t, .55)
                side = self.kick_leg
                sweep = math.sin(math.tau * (t - .5)) * arc
                self.body.y -= .19 * weight
                self.body.rotation_x += 29 * weight
                self.legs[1 - side].rotation_x -= 28 * weight
                self.knees[1 - side].rotation_x += 45 * weight
                self.knees[side].rotation_x += 53 * weight
                self.arms[side].rotation_x -= 58 * sweep
                self.elbows[side].rotation_x += 10 * weight
                self.arms[1 - side].rotation_x -= 29 * weight
            elif self.action == 'jump':
                self.body.y = .45*arc
                for i in range(2):
                    self.legs[i].rotation_x = -25*arc
                    self.knees[i].rotation_x = 55*arc
                    self.arms[i].rotation_x = -100*arc
            elif self.action == 'celebrate':
                self.body.y = .24*abs(math.sin(3*math.pi*t))
                for i in range(2):
                    self.arms[i].rotation_x = -155*arc
                    self.arms[i].rotation_z = (1 if i == 0 else -1) * (18 + 27 * arc)
            elif self.action in ('save', 'save_low'):
                catch = pose_weight(t, .22)
                low = self.action == 'save_low'
                self.body.y += (-.22 if low else .16) * catch
                self.body.rotation_x += (27 if low else -6) * catch
                for i in range(2):
                    self.arms[i].rotation_x += (-41 if low else -106) * catch
                    self.arms[i].rotation_z += (-10 if i == 0 else 10) * catch
                    self.elbows[i].rotation_x -= (24 if low else 36) * catch
                    self.legs[i].rotation_x -= (23 if low else 10) * catch
                    self.knees[i].rotation_x += (60 if low else 33) * catch
            elif self.action in ('dive_left', 'dive_right'):
                side = -1 if self.action == 'dive_left' else 1
                reach = pose_weight(t, .30)
                landing = pose_weight(t, .63)
                self.body.x += side * .39 * reach
                self.body.rotation_z += side * 73 * reach
                self.body.y += .32 * reach - .18 * landing
                for i in range(2):
                    leading = i == (0 if side < 0 else 1)
                    self.arms[i].rotation_x -= (139 if leading else 102) * reach
                    self.arms[i].rotation_z -= side * (18 if leading else 8) * reach
                    self.elbows[i].rotation_x -= (6 if leading else 29) * reach
                    self.knees[i].rotation_x += (25 if leading else 52) * landing
            if t >= 1:
                self.action = None



def build_mesh(parts):
    vertices, normals, colors, triangles = [], [], [], []
    for pos, size, tint, shape in parts:
        base = len(vertices)

        def vertex(point, normal):
            vertices.append(tuple(pos[k] + point[k] * size[k] for k in range(3)))
            norm = tuple(normal[k] / size[k] for k in range(3))
            length = math.sqrt(sum(v * v for v in norm))
            normals.append(tuple(v / length for v in norm))
            colors.append(tint)

        if shape == 'decal':
            side = pos[2]
            columns = max(1, math.ceil(size[0] / .014))
            rows = max(1, math.ceil(size[1] / .018))
            for row in range(rows + 1):
                y = row / rows - .5
                for column in range(columns + 1):
                    x = column / columns - .5
                    depth = shirt_surface(pos[0] + x * size[0], pos[1] + y * size[1], side)
                    vertex((x, y, depth - side), (0, 0, side))
            for row in range(rows):
                for column in range(columns):
                    a = base + row * (columns + 1) + column
                    b, c = a + 1, a + columns + 1
                    if side < 0:
                        triangles.extend(((a, c, c + 1), (a, c + 1, b)))
                    else:
                        triangles.extend(((a, c + 1, c), (a, b, c + 1)))
            continue

        sphere = shape == 'sphere'
        digit = shape == DIGIT
        segments = SHIRT_SEGMENTS if shape == SHIRT else 20 if shape == HEAD else 16 if sphere else 8 if digit else 14
        profile = (tuple((-.5 * math.cos(math.pi * i / 8), math.sin(math.pi * i / 8))
                         for i in range(9)) if sphere else shape)
        for i, (y, radius) in enumerate(profile):
            below_y, below_r = profile[max(i - 1, 0)]
            above_y, above_r = profile[min(i + 1, len(profile) - 1)]
            slope = .5 * (above_r - below_r) / (above_y - below_y)
            bend = .32 * (.5 - y) ** 2 if digit else 0
            bend_slope = -.64 * (.5 - y) if digit else 0
            for j in range(segments):
                angle = math.tau * (j + .5) / segments
                x, z = math.cos(angle), math.sin(angle)
                normal = (x * radius, 2 * y, z * radius) if sphere else (x, -slope - z * bend_slope, z)
                vertex((.5 * radius * x, y, .5 * radius * z + bend), normal)
        for i in range(len(profile) - 1):
            for j in range(segments):
                a = base + i * segments + j
                b = base + i * segments + (j + 1) % segments
                c, d = a + segments, b + segments
                if not sphere or i > 0:
                    triangles.append((a, c, b))
                if not sphere or i < len(profile) - 2:
                    triangles.append((b, c, d))
        if not sphere:
            for i, sign in ((0, -1), (len(profile) - 1, 1)):
                y, radius = profile[i]
                bend = .32 * (.5 - y) ** 2 if digit else 0
                center = len(vertices)
                vertex((0, y, bend), (0, sign, 0))
                for j in range(segments):
                    angle = math.tau * (j + .5) / segments
                    vertex((.5 * radius * math.cos(angle), y, .5 * radius * math.sin(angle) + bend),
                           (0, sign, 0))
                    a, b = center + 1 + j, center + 1 + (j + 1) % segments
                    triangles.append((center, b, a) if sign == 1 else (center, a, b))
    # Panda3D uses clockwise exterior faces in Ursina's left-handed scene.
    exterior_faces = [(a, c, b) for a, b, c in triangles]
    return Mesh(vertices=vertices, triangles=exterior_faces, normals=normals, colors=colors, static=True)


def make_person(parent, kit, shorts=None, sitting=False, skin=None, role='MF', number=None):
    return PlayerVisual(parent, kit, shorts if shorts is not None else DARK,
                        role=role, number=number, sitting=sitting, skin=skin)
