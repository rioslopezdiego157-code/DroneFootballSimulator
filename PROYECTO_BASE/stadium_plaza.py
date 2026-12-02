"""Explanada exterior del estadio, con piletas y jardines transitables a pie."""
import math

from ursina import Entity, Mesh, time
from ursina.shaders import unlit_shader

from config import rgb


STONE = rgb(188, 186, 173)
PAVING = rgb(148, 158, 161)
BORDER = rgb(220, 217, 200)
LAWN = rgb(65, 109, 66)
PLAZA_Y = .23
WALK_Y = .38
FOUNTAIN_Y = .58


def _box(name, center, size, tint, obstacles=None):
    Entity(name=name, model='cube', position=center, scale=size, color=tint, shader=unlit_shader)
    if obstacles is not None:
        obstacles.append((name, center, size))


def _paving(name, x, z, width, length, height, tint):
    model = Mesh(vertices=[(-.5, 0, -.5), (.5, 0, -.5), (.5, 0, .5), (-.5, 0, .5)],
                 triangles=[(0, 1, 2), (0, 2, 3)], static=True)
    Entity(name=name, model=model, position=(x, height, z),
           scale=(width, 1, length), color=tint, shader=unlit_shader)


def _water_ring(inner_radius, outer_radius, segments=64):
    vertices, triangles = [], []
    if not inner_radius:
        vertices.append((0, 0, 0))
    for i in range(segments):
        angle = math.tau * i / segments
        c, s = math.cos(angle), math.sin(angle)
        if inner_radius:
            vertices.append((inner_radius * c, 0, inner_radius * s))
        vertices.append((outer_radius * c, 0, outer_radius * s))
    for i in range(segments):
        following = (i + 1) % segments
        if inner_radius:
            a, b = 2 * i, 2 * following
            triangles.extend(((a, b + 1, b), (a, a + 1, b + 1)))
        else:
            triangles.append((0, i + 1, following + 1))
    return Mesh(vertices=vertices, triangles=triangles, static=True)


def _round_wall(x, z, radius, bottom, top, tint, segments=64):
    vertices, triangles = [], []
    for i in range(segments):
        angle = math.tau * i / segments
        a, b = radius * math.cos(angle), radius * math.sin(angle)
        vertices.extend(((a, bottom, b), (a, top, b)))
    for i in range(segments):
        a, b = 2 * i, 2 * ((i + 1) % segments)
        triangles.extend(((a, b + 1, a + 1), (a, b, b + 1)))
    Entity(name='Muro circular de la pileta', model=Mesh(vertices=vertices, triangles=triangles, static=True),
           position=(x, FOUNTAIN_Y, z), color=tint, shader=unlit_shader, double_sided=True)


def _jets(x, z):
    vertices, triangles = [], []
    for jet in range(8):
        angle = math.tau * (jet + .5) / 8
        c, s = math.cos(angle), math.sin(angle)
        start = len(vertices)
        for step in range(11):
            progress = step / 10
            radius = .75 + 5.15 * progress
            y = 1.36 - .92 * progress + 1.7 * math.sin(math.pi * progress)
            half_width = .055 + .027 * progress
            vertices.extend(((radius * c - half_width * s, y, radius * s + half_width * c),
                             (radius * c + half_width * s, y, radius * s - half_width * c)))
            if step:
                index = start + step * 2
                triangles.extend(((index-2, index-1, index), (index, index-1, index+1)))
    Entity(name='Chorros de la pileta', model=Mesh(vertices=vertices, triangles=triangles, static=True),
           position=(x, FOUNTAIN_Y, z), color=rgb(180, 232, 245, 195),
           shader=unlit_shader, double_sided=True)


class _Ripples(Entity):
    def __init__(self, x, z):
        super().__init__(name='Ondas de la pileta', position=(x, FOUNTAIN_Y + .48, z))
        self.ripples = [
            Entity(parent=self, model=_water_ring(.96, 1, 40), color=rgb(194, 237, 247),
                   shader=unlit_shader)
            for _ in range(3)
        ]
        self.phase = 0

    def update(self):
        self.phase = (self.phase + time.dt * .40) % 1
        for i, ripple in enumerate(self.ripples):
            progress = (self.phase + i / 3) % 1
            radius = .8 + 5.6 * progress
            ripple.scale = (radius, 1, radius)
            ripple.color = rgb(194, 237, 247, int(110 * (1 - progress)))


def _fountain(x, z, obstacles):
    def disk(name, inner, outer, y, tint):
        Entity(name=name, model=_water_ring(inner, outer), position=(x, FOUNTAIN_Y + y, z),
               color=tint, shader=unlit_shader)

    disk('Pavimento circular de pileta', 0, 11.0, -.08, PAVING)
    disk('Anillo claro del paseo de la pileta', 10.35, 10.58, .0, BORDER)
    disk('Borde exterior de la pileta', 7.2, 8.0, .52, BORDER)
    disk('Agua de la pileta', 0, 7.22, .44, rgb(52, 151, 173))
    disk('Banda cerámica de la pileta', 6.9, 7.2, .46, rgb(74, 188, 199))
    disk('Plinto del surtidor', 0, .78, 1.37, BORDER)
    _round_wall(x, z, 8.0, -.08, .52, STONE)
    _round_wall(x, z, 7.2, .43, .52, rgb(133, 161, 164))
    _round_wall(x, z, .78, .44, 1.37, STONE, segments=24)
    obstacles.append(('Borde de la pileta', (x, FOUNTAIN_Y + .22, z), (16, .60, 16)))
    obstacles.append(('Surtidor de la pileta', (x, FOUNTAIN_Y + .9, z), (1.56, .95, 1.56)))
    _jets(x, z)
    _Ripples(x, z)


def _tree(x, z, size, obstacles):
    _box('Tronco de jardín', (x, 1.35 * size, z), (.48 * size, 2.7 * size, .48 * size),
         rgb(109, 84, 59), obstacles)
    for dx, height, dz, diameter, tint in (
        (0, 3.65, 0, 3.9, rgb(46, 100, 72)),
        (-.92, 3.45, .42, 2.6, rgb(60, 120, 75)),
        (.80, 3.61, -.34, 2.8, rgb(74, 131, 82)),
        (.15, 4.44, .12, 2.6, rgb(84, 140, 90)),
    ):
        Entity(name='Follaje de jardín', model='sphere',
               position=(x + dx * size, height * size, z + dz * size),
               scale=(diameter * size, diameter * .83 * size, diameter * size),
               color=tint, shader=unlit_shader)
    obstacles.append(('Copa de árbol', (x, 3.85 * size, z), (4.6 * size, 3.6 * size, 4.4 * size)))


def _bench(x, z, direction, obstacles):
    wood = rgb(170, 128, 81)
    steel = rgb(68, 80, 88)
    _box('Asiento de banco', (x, PLAZA_Y + .52, z), (2.85, .12, .65), wood)
    _box('Respaldo de banco', (x, PLAZA_Y + .79, z + direction * .29), (2.85, .42, .10), wood)
    for offset in (-1.0, 1.0):
        _box('Pata de banco', (x + offset, PLAZA_Y + .27, z), (.13, .49, .56), steel)
    obstacles.append(('Banco de plaza', (x, PLAZA_Y + .51, z), (2.85, .98, .70)))


def _banner(x, z, side, tint, obstacles):
    _box('Mástil exterior', (x, 3.6, z), (.13, 7.2, .13), rgb(112, 127, 135), obstacles)
    vertices = [(0, 0, 0), (0, -2.4, 0), (side * 1.35, -2.1, .16),
                (side * 1.35, -.18, .16)]
    Entity(name='Estandarte de la explanada', position=(x, 6.9, z),
           model=Mesh(vertices=vertices, triangles=[(0, 1, 2), (0, 2, 3)], static=True),
           color=tint, shader=unlit_shader, double_sided=True)


def _flower_bed(x, z, obstacles):
    _box('Jardinera con flores', (x, PLAZA_Y + .20, z), (5.0, .36, 2.5), BORDER, obstacles)
    _paving('Tierra de la jardinera', x, z, 4.65, 2.13, PLAZA_Y + .46, rgb(72, 84, 57))
    for i, offset in enumerate((-1.8, -.9, 0, .9, 1.8)):
        Entity(name='Macizo de flores', model='sphere', position=(x + offset, PLAZA_Y + .57, z),
               scale=(.83, .30, 1.55), shader=unlit_shader,
               color=(rgb(148, 79, 117), rgb(216, 149, 75), rgb(165, 137, 184))[i % 3])


def build_plaza(obstacles):
    # Forecourts at the ends and pedestrian paths around the covered bowl.
    for side in (-1, 1):
        _paving('Explanada de acceso', side * 107, 0, 38, 48, PLAZA_Y, STONE)
        _paving('Sendero lateral perimetral', 0, side * 82, 200, 4, WALK_Y, PAVING)
        _paving('Sendero de fondo', side * 99, 0, 4, 160, WALK_Y, PAVING)
        _fountain(side * 110, 0, obstacles)
        for offset in (-17.5, 17.5):
            _paving('Franja de piedra del acceso', side * 105.5, offset, 8, .26, PLAZA_Y + .09, BORDER)
        for z_side in (-1, 1):
            z = z_side * 83
            _paving('Jardín de esquina', side * 55, z + z_side * 7, 36, 11, PLAZA_Y, LAWN)
            _box('Borde de jardinera', (side * 55, .09, z + z_side * 12.6),
                 (36, .24, .33), BORDER)
            for i, offset in enumerate((-13, -4, 5, 13)):
                _tree(side * 55 + offset, z + z_side * 7, (.90, 1.10, 1.0, .88)[i], obstacles)

            _paving('Jardín lineal de acceso', side * 111, z_side * 42, 13, 24, PLAZA_Y, LAWN)
            for i, offset in enumerate((-8, 0, 8)):
                _tree(side * 111, z_side * 42 + offset, (.82, .98, .88)[i], obstacles)
            _bench(side * 110, z_side * 13.4, z_side, obstacles)
            _flower_bed(side * 115, z_side * 20, obstacles)
            _flower_bed(side * 106, z_side * 20, obstacles)
            for i, offset in enumerate((15, 22)):
                _banner(side * 121, z_side * offset, side,
                        (rgb(27, 116, 140), rgb(204, 96, 83))[i], obstacles)
