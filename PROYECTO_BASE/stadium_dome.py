"""Cubierta ovalada sobre las tribunas, con abertura central."""
import math

from ursina import Entity, Mesh
from ursina.shaders import unlit_shader

from config import DOME_ROOF_OBSTACLE, rgb


# Soft corners follow the stadium footprint while the inner rim frames the pitch.
OUTER_X, OUTER_Z = 90.0, 76.0
INNER_X, INNER_Z = 55.0, 34.0
SECTORS = 96
RINGS = 6
THICKNESS = .85


def canopy_point(angle, span):
    cosine, sine = math.cos(angle), math.sin(angle)
    inner_x = INNER_X * math.copysign(abs(cosine) ** .86, cosine)
    inner_z = INNER_Z * math.copysign(abs(sine) ** .86, sine)
    edge_flare = 1 + .035 * math.cos(6 * angle + math.pi / 6)
    outer_x = OUTER_X * math.copysign(abs(cosine) ** .57, cosine) * edge_flare
    outer_z = OUTER_Z * math.copysign(abs(sine) ** .57, sine) * edge_flare
    inner_y = 48 + 3.4 * math.cos(6 * angle)
    outer_y = 28 + 1.8 * math.cos(6 * angle + math.pi / 6)
    return (inner_x + (outer_x - inner_x) * span,
            inner_y + (outer_y - inner_y) * span + 4 * math.sin(math.pi * span),
            inner_z + (outer_z - inner_z) * span)


def _point_at_grid(grid, sector, span):
    """Interpolate the same triangles used for the panels, so trim follows the surface."""
    sector %= SECTORS
    row = min(RINGS - 1, max(0, int(span)))
    index = int(sector)
    u, v = sector - index, span - row
    a, b = grid[index][row], grid[index + 1][row]
    c, d = grid[index + 1][row + 1], grid[index][row + 1]
    if u >= v:
        weights = (1 - u, u - v, v, 0)
    else:
        weights = (1 - v, 0, u, v - u)
    return tuple(sum(point[i] * weight for point, weight in zip((a, b, c, d), weights)) for i in range(3))


def _patch(grid, sector, next_sector, span, next_span):
    return tuple(_point_at_grid(grid, u, v) for u, v in (
        (sector, span), (next_sector, span), (next_sector, next_span), (sector, next_span)
    ))


def _skin(name, patches, color, offset=0, underside=False):
    vertices, triangles = [], []
    for patch in patches:
        start = len(vertices)
        vertices.extend((x, y + offset, z) for x, y, z in patch)
        a, b, c, d = range(start, start + 4)
        triangles.extend(((a, b, c), (a, c, d)) if underside else ((a, c, b), (a, d, c)))
    Entity(name=name, model=Mesh(vertices=vertices, triangles=triangles, static=True),
           color=color, shader=unlit_shader)


def _edge(name, inner, outer, tint):
    vertices, triangles = [], []
    for side in (inner, outer):
        for a, b in zip(side, side[1:]):
            start = len(vertices)
            vertices.extend((x, y + shift, z) for x, y, z in (a, b) for shift in (0, THICKNESS))
            triangles.extend(((start, start + 1, start + 3), (start, start + 3, start + 2)))
    Entity(name=name, model=Mesh(vertices=vertices, triangles=triangles, static=True),
           color=tint, shader=unlit_shader, double_sided=True)


def build_dome(obstacles):
    grid = [tuple(canopy_point(math.tau * i / SECTORS, j / RINGS) for j in range(RINGS + 1))
            for i in range(SECTORS + 1)]
    panels = ([], [], [])
    braces, borders = [], []
    for i in range(SECTORS):
        for j in range(RINGS):
            patch = _patch(grid, i, i + 1, j, j + 1)
            style = 2 if j == 0 else (i // 4 + j // 2) % 2
            panels[style].append(patch)
            bounds = [(min(vertex[k] for vertex in patch), max(vertex[k] for vertex in patch))
                      for k in range(3)]
            bounds[1] = (bounds[1][0] - .77, bounds[1][1] + THICKNESS + .44)
            obstacles.append((DOME_ROOF_OBSTACLE,
                              tuple((low + high) / 2 for low, high in bounds),
                              tuple(high - low for low, high in bounds)))
        borders.extend((_patch(grid, i, i + 1, 0, .26),
                        _patch(grid, i, i + 1, RINGS - .30, RINGS)))
    # Each pair of ribs fans out toward the exterior and joins at the inner rim.
    for i in range(0, SECTORS, 8):
        for direction in (-1, 1):
            for j in range(RINGS * 4):
                a, b = j / 4, (j + 1) / 4
                first, last = i + direction * a * .78, i + direction * b * .78
                for left, right in ((-.24, 0), (0, .24)):
                    braces.append(tuple(_point_at_grid(grid, sector, span) for sector, span in (
                        (first + left, a), (first + right, a), (last + right, b), (last + left, b)
                    )))
    above = (rgb(65, 98, 129), rgb(74, 113, 150), rgb(168, 191, 211))
    below = (rgb(129, 153, 174), rgb(148, 169, 188), rgb(190, 208, 223))
    for index, band in enumerate(panels):
        _skin(f'Cubierta exterior {index + 1}', band, above[index], THICKNESS)
        _skin(f'Cubierta interior {index + 1}', band, below[index], underside=True)
    _skin('Armazón exterior de la cubierta', braces, rgb(203, 219, 231), THICKNESS + .42)
    _skin('Cerchas visibles bajo la cubierta', braces, rgb(55, 80, 106), -.73, underside=True)
    _skin('Anillos de borde de la cubierta', borders, rgb(32, 57, 83), THICKNESS + .24)
    _skin('Anillos vistos desde el interior', borders, rgb(54, 80, 108), -.58, underside=True)
    _edge('Cantos sólidos de la cubierta', [row[0] for row in grid], [row[-1] for row in grid],
          rgb(52, 79, 103))

    for i in range(0, SECTORS, 4):
        x, top, z = grid[i][-1]
        center, size = (x, top / 2, z), (1.25, top, 1.25)
        Entity(name='Pilar exterior de la cubierta', model='cube', position=center, scale=size,
               color=rgb(118, 145, 169), shader=unlit_shader)
        obstacles.append(('Pilar exterior de la cubierta', center, size))
