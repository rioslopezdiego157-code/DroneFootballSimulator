"""Persona 1: escenario. Se conserva el estadio original como punto de partida."""
from ursina import *
import math
import random
from config import HL, HW, WHITE, load_surface_texture, rgb
from players import make_person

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

    def circle(x, radius, stroke, segments):
        start = len(vertices)
        inner = max(0, radius - stroke / 2)
        if inner == 0:
            vertices.append((x, height, 0))
        for index in range(segments):
            angle = math.tau * index / segments
            c, s = math.cos(angle), math.sin(angle)
            if inner:
                vertices.append((x + inner * c, height, inner * s))
            outer = radius + stroke / 2
            vertices.append((x + outer * c, height, outer * s))
        for index in range(segments):
            following = (index + 1) % segments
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
        circle(side * (HL - 11), 0.075, 0.15, 24)
    line(0, 0, width, 2 * HW)
    circle(0, 0.0875, 0.175, 24)
    circle(0, 9.15, width, 128)
    # Ursina's Y-up, left-handed coordinate system uses this winding above the field.
    top_faces = [(a, c, b) for a, b, c in triangles]
    markings = Entity(model=Mesh(vertices=vertices, triangles=top_faces,
                                 normals=[(0, 1, 0)] * len(vertices), static=True), color=WHITE)
    markings.setDepthOffset(1)
    return markings

def build_stadium():
    flight_obstacles = []
    Entity(model='plane', scale=(320, 1, 220), y=-0.05, color=rgb(70, 95, 70))

    grass = load_surface_texture('pitch_grass.png', anisotropy=8)
    stripe_w = 9.5
    for i in range(12):
        x = -57 + stripe_w / 2 + i * stripe_w
        col = rgb(57, 143, 60) if i % 2 == 0 else rgb(68, 161, 69)
        stripe = Mesh(
            vertices=[(-.5, 0, -.5), (.5, 0, -.5), (.5, 0, .5), (-.5, 0, .5)],
            triangles=[(0, 1, 2), (0, 2, 3)],
            uvs=[(0, 0), (2, 0), (2, 16), (0, 16)],
            normals=[(0, 1, 0)] * 4,
            static=True,
        )
        Entity(model=stripe, scale=(stripe_w, 1, 76), position=(x, 0, 0),
               color=col, texture=grass)
    build_pitch_markings()

    # Banderines de corner
    def corner_flag(x, z):
        flight_obstacles.append(('Banderín', (x, 0.75, z), (0.5, 1.5, 0.12)))
        Entity(model='cube', scale=(0.06, 1.5, 0.06), position=(x, 0.75, z), color=rgb(240, 240, 240))
        Entity(model='cube', scale=(0.5, 0.3, 0.02), position=(x - 0.2 * (1 if x > 0 else -1), 1.35, z),
               color=rgb(250, 200, 0))


    for sx in (-1, 1):
        for sz in (-1, 1):
            corner_flag(sx * HL, sz * HW)


    # ----------------------------------------------------------------------------
    # Arcos
    # ----------------------------------------------------------------------------
    def build_goal(s):
        x = s * HL
        flight_obstacles.append(('Arco', (x + s, 1.25, 0), (2.12, 2.5, 7.44)))
        post = rgb(250, 250, 250)
        net = rgb(255, 255, 255, 70)
        for z in (-3.66, 3.66):
            Entity(model='cube', scale=(0.12, 2.44, 0.12), position=(x, 1.22, z), color=post)
            Entity(model='cube', scale=(0.06, 2.44, 0.06), position=(x + s * 2, 1.22, z), color=post)
        Entity(model='cube', scale=(0.12, 0.12, 7.44), position=(x, 2.44, 0), color=post)
        Entity(model='cube', scale=(0.06, 0.06, 7.44), position=(x + s * 2, 2.44, 0), color=post)
        # red
        Entity(model='cube', scale=(0.04, 2.44, 7.32), position=(x + s * 2, 1.22, 0), color=net)
        Entity(model='cube', scale=(2, 0.04, 7.32), position=(x + s * 1, 2.44, 0), color=net)
        for z in (-3.66, 3.66):
            Entity(model='cube', scale=(2, 2.44, 0.04), position=(x + s * 1, 1.22, z), color=net)


    build_goal(1)
    build_goal(-1)


    # ----------------------------------------------------------------------------
    # Tribunas con publico
    # ----------------------------------------------------------------------------
    CROWD_COLORS = [rgb(200, 40, 40), rgb(40, 80, 200), rgb(240, 240, 240), rgb(240, 200, 40),
                    rgb(60, 60, 60), rgb(40, 160, 90), rgb(230, 120, 30)]


    def build_stand(axis, sign):
        """axis='long' -> tribuna lateral (z = +-). axis='end' -> tribuna detras del arco (x = +-)."""
        steps = Entity()
        crowd = Entity()
        for i in range(10):
            y = i * 1.2 + 0.6
            off = 44 + i * 2.0 if axis == 'long' else 60 + i * 2.0
            if axis == 'long':
                Entity(parent=steps, model='cube', scale=(124, 1.2, 2.0), position=(0, y, sign * off),
                       color=rgb(150, 150, 155))
                flight_obstacles.append(('Tribuna', (0, (y + 1.6) / 2, sign * off), (124, y + 1.6, 2)))
                xs = [v * 1.8 - 60 for v in range(int(120 / 1.8))]
                for x in xs:
                    if random.random() < 0.88:
                        Entity(parent=crowd, model='cube', scale=(0.55, 1.0, 0.5),
                               position=(x + random.uniform(-0.2, 0.2), y + 1.1, sign * off),
                               color=random.choice(CROWD_COLORS))
            else:
                Entity(parent=steps, model='cube', scale=(2.0, 1.2, 84), position=(sign * off, y, 0),
                       color=rgb(150, 150, 155))
                flight_obstacles.append(('Tribuna', (sign * off, (y + 1.6) / 2, 0), (2, y + 1.6, 84)))
                zs = [v * 1.8 - 41 for v in range(int(82 / 1.8))]
                for z in zs:
                    if random.random() < 0.88:
                        Entity(parent=crowd, model='cube', scale=(0.5, 1.0, 0.55),
                               position=(sign * off, y + 1.1, z + random.uniform(-0.2, 0.2)),
                               color=random.choice(CROWD_COLORS))
        for e in (steps, crowd):
            try:
                e.combine()
            except Exception:
                pass


    for s in (-1, 1):
        build_stand('long', s)
        build_stand('end', s)


    # Vallas publicitarias
    def build_boards():
        colors = [rgb(220, 30, 30), rgb(250, 250, 250), rgb(30, 70, 200), rgb(250, 200, 20)]
        for s in (-1, 1):
            for i in range(14):
                x = -48.75 + i * 7.5
                flight_obstacles.append(('Valla', (x, 0.5, s * 41), (7.3, 1.0, 0.2)))
                Entity(model='cube', scale=(7.3, 1.0, 0.2), position=(x, 0.5, s * 41), color=colors[i % 4])
            for i in range(9):
                z = -32 + i * 8
                flight_obstacles.append(('Valla', (s * 58, 0.5, z), (0.2, 1.0, 7.8)))
                Entity(model='cube', scale=(0.2, 1.0, 7.8), position=(s * 58, 0.5, z), color=colors[i % 4])


    build_boards()


    # Torres de iluminacion
    def build_tower(x, z):
        flight_obstacles.append(('Torre de iluminación', (x, 19, z), (0.9, 38, 0.9)))
        offset = 0.4 if z < 0 else -0.4
        flight_obstacles.append(('Reflectores', (x, 20.475, z + offset), (7.4, 40.95, 1.8)))
        Entity(model='cube', scale=(0.9, 38, 0.9), position=(x, 19, z), color=rgb(110, 110, 115))
        Entity(model='cube', scale=(7, 4.5, 1.0), position=(x, 38.5, z), color=rgb(255, 250, 200))
        Entity(model='cube', scale=(7.4, 4.9, 0.8), position=(x, 38.5, z + (0.8 if z < 0 else -0.8)),
               color=rgb(60, 60, 65))


    for sx in (-1, 1):
        for sz in (-1, 1):
            build_tower(sx * 70, sz * 55)
    return flight_obstacles

def build_bench(x, kit, flight_obstacles):
    z = -37.5
    flight_obstacles.append(('Banca', (x, 1.33, z), (9, 2.66, 2.6)))
    glass = rgb(180, 220, 255, 70)
    Entity(model='cube', scale=(9, 0.12, 2.6), position=(x, 2.6, z), color=rgb(170, 210, 245, 110))
    Entity(model='cube', scale=(9, 2.2, 0.08), position=(x, 1.5, z - 1.2), color=glass)
    for dx in (-4.4, 4.4):
        for dz in (-1.2, 1.2):
            Entity(model='cube', scale=(0.1, 2.6, 0.1), position=(x + dx, 1.3, z + dz), color=rgb(90, 90, 95))
    Entity(model='cube', scale=(8, 0.12, 0.7), position=(x, 0.5, z - 0.5), color=rgb(40, 40, 45))
    Entity(model='cube', scale=(8, 0.6, 0.1), position=(x, 0.85, z - 0.85), color=rgb(40, 40, 45))
    for i in range(7):
        px = x - 3.6 + i * 1.2
        holder = Entity(position=(px, 0, z - 0.5))
        make_person(holder, kit if i < 5 else rgb(40, 40, 40), sitting=True,
                    role="MF" if i < 5 else "COACH", number=i+12 if i < 5 else None)
    # linea de area tecnica
    Entity(model='cube', scale=(11, 0.02, 0.1), position=(x, 0.04, -35.3), color=WHITE)

def build_drone_base(drone):
    base_x, _, base_z = drone.home
    Entity(model='cube', position=(base_x, 0.032, base_z), scale=(3.3, 0.024, 3.3),
           color=rgb(28, 38, 47))
    for offset in (-0.58, 0.58):
        Entity(model='cube', scale=(0.16, 0.02, 1.68),
               position=(base_x + offset, 0.04, base_z), color=WHITE)
    Entity(model='cube', scale=(1.16, 0.02, 0.16), position=(base_x, 0.04, base_z), color=WHITE)
