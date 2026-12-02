"""Modelo, controles y simulación de vuelo del dron de fútbol."""

import math

from ursina import Entity, Vec3, color, held_keys
from ursina.shaders import unlit_shader

from config import DOME_ROOF_OBSTACLE, HL, HW


def clamp(value, low, high):
    return max(low, min(value, high))


def blend(rate, dt):
    return 1 - math.exp(-rate * dt)


def angle_difference(target, current):
    return (target - current + 180) % 360 - 180


class Drone:
    GROUND = 0.43
    HOME = (-25, GROUND, -38)
    LIMITS = ((-120, 120), (GROUND, 90), (-95, 95))
    CLEARANCE = (1.45, 0.5, 1.45)
    CRUISE_HEIGHT = 46
    LOW_BATTERY = 18
    ROUTES = (
        ('Perímetro', ((-42, 16, -27), (42, 16, -27), (42, 16, 27), (-42, 16, 27))),
        ('Barrido', ((-40, 24, -20), (40, 24, -20), (40, 24, 0),
                    (-40, 24, 0), (-40, 24, 20), (40, 24, 20))),
    )

    def __init__(self, obstacles=(), home=HOME):
        self.home = Vec3(*home)
        self.obstacles = [
            (name, tuple(
                (center[i] - size[i] / 2 - margin, center[i] + size[i] / 2 + margin)
                for i, margin in enumerate(self.CLEARANCE)
            ))
            for name, center, size in obstacles
        ]
        self.roof_bounds = [bounds for name, bounds in self.obstacles if name == DOME_ROOF_OBSTACLE]
        if self.roof_bounds:
            self.cruise_height = min(bounds[1][0] for bounds in self.roof_bounds) - 1.5
            self.over_roof_height = max(bounds[1][1] for bounds in self.roof_bounds) + 5
        else:
            self.cruise_height = self.CRUISE_HEIGHT
        self.body = Entity(scale=1.6)
        self.frame = Entity(parent=self.body)
        self.shadow = Entity(model='sphere', color=color.rgba32(0, 0, 0, 110))
        self._build_model()
        self.reset()

    def _build_model(self):
        dark = color.rgb32(32, 36, 44)
        shell = color.rgb32(94, 106, 124)
        metal = color.rgb32(158, 169, 180)
        lens = color.rgb32(40, 123, 173)

        def part(model, scale, position=(0, 0, 0), tint=dark, parent=self.frame, **kwargs):
            return Entity(parent=parent, model=model, scale=scale, position=position,
                          color=tint, **kwargs)

        part('cube', (0.50, 0.15, 0.60))
        part('sphere', (0.49, 0.24, 0.61), (0, 0.07, 0), shell)
        for angle in (-45, 45):
            part('cube', (1.48, 0.06, 0.09), rotation_y=angle)
        for x in (-0.23, 0.23):
            part('cube', (0.04, 0.15, 0.05), (x, -0.15, 0.06), shell)
            part('cube', (0.06, 0.04, 0.46), (x, -0.237, 0), metal)
        for x in (-0.15, 0.15):
            part('sphere', 0.075, (x, 0.005, 0.306))
            part('sphere', 0.045, (x, 0.006, 0.335), lens)
        part('sphere', 0.055, (0, -0.09, -0.22), lens)

        part('cube', (0.32, 0.035, 0.11), (0, -0.065, 0.205), metal)
        for x in (-0.15, 0.15):
            part('cube', (0.045, 0.15, 0.06), (x, -0.14, 0.23), metal)
            part('sphere', 0.075, (x, -0.18, 0.23), shell)
        self.gimbal = Entity(parent=self.frame, position=(0, -0.18, 0.23))
        part('sphere', (0.23, 0.16, 0.18), tint=dark, parent=self.gimbal)
        part('sphere', (0.12, 0.12, 0.075), (0, 0, 0.081), lens, self.gimbal)
        part('sphere', (0.052, 0.052, 0.02), (-0.02, 0.02, 0.115),
             color.rgb32(128, 202, 241), self.gimbal)
        self.fpv_mount = Entity(parent=self.gimbal, z=0.15)

        self.rotors = []
        self.leds = []
        for x in (-0.52, 0.52):
            for z in (-0.52, 0.52):
                part('sphere', (0.19, 0.16, 0.19), (x, 0.05, z), shell)
                part('sphere', (0.11, 0.09, 0.11), (x, 0.122, z), metal)
                rotor = Entity(parent=self.frame, position=(x, 0.145, z))
                part('cube', (0.70, 0.023, 0.065), parent=rotor)
                for tip in (-0.30, 0.30):
                    part('cube', (0.10, 0.024, 0.067), (tip, 0, 0), metal, rotor)
                self.rotors.append((rotor, 1 if x * z > 0 else -1))
                tint = color.rgb32(66, 240, 140) if z > 0 else color.rgb32(255, 58, 55)
                led = part('sphere', 0.085, (x, -0.025, z), tint, shader=unlit_shader)
                self.leds.append((led, tint))

    def reset(self):
        self.body.position = self.home
        self.body.rotation = (0, 0, 0)
        self.frame.rotation = (0, 0, 0)
        self.velocity = Vec3(0, 0, 0)
        self.battery = 100.0
        self.mode = 'ground'
        self.command_yaw = 0.0
        self.point_with_view = False
        self.route_index = -1
        self.waypoint = 0
        self.phase = 'climb'
        self.transit = []
        self.elapsed = 0.0
        self.contact = ''
        self.contact_time = 0.0
        self._update_model(0)

    def takeoff(self):
        if self.mode == 'ground' and self.battery > self.LOW_BATTERY:
            self.target_altitude = min(self.body.y + 4, self.LIMITS[1][1])
            self.mode = 'takeoff'

    def land(self):
        if self.mode != 'ground':
            self.mode = 'land'

    def return_home(self):
        if self.mode not in ('ground', 'return') and self.battery > 0:
            self.mode = 'return'
            self._prepare_transit()

    def start_route(self):
        if self.battery <= self.LOW_BATTERY:
            return
        self.route_index = (self.route_index + 1) % len(self.ROUTES)
        self.waypoint = 0
        self.mode = 'route'
        self._prepare_transit()

    def roof_ceiling(self, x, z):
        """Lower collision surface at this point, including drone clearance."""
        return min((bounds[1][0] for bounds in self.roof_bounds
                    if bounds[0][0] <= x <= bounds[0][1] and bounds[2][0] <= z <= bounds[2][1]),
                   default=None)

    def _prepare_transit(self):
        self.phase = 'climb'
        self.transit = []
        if not self.roof_bounds:
            return
        pos = self.body.position
        ceiling = self.roof_ceiling(pos.x, pos.z)
        if ceiling is not None and pos.y <= ceiling + 0.001:
            return
        if ceiling is None and abs(pos.x) <= HL and abs(pos.z) <= HW:
            return
        # Approach above the roof, then descend through the central opening.
        self.transit = [
            Vec3(pos.x, self.over_roof_height, pos.z),
            Vec3(0, self.over_roof_height, 0),
            Vec3(0, self.cruise_height, 0),
        ]

    def get_telemetry(self):
        labels = {
            'ground': 'En tierra', 'takeoff': 'Despegue', 'manual': 'Manual',
            'land': 'Aterrizaje', 'return': 'Retorno a base',
            'route': self.ROUTES[self.route_index][0],
        }
        return {
            'position': tuple(self.body.position),
            'altitude': self.body.y,
            'speed': self.velocity.length(),
            'battery': self.battery,
            'mode': labels[self.mode],
            'contact': self.contact if self.contact_time > 0 else '',
        }

    def _manual_velocity(self):
        yaw = math.radians(self.command_yaw)
        forward = held_keys['w'] - held_keys['s']
        strafe = held_keys['d'] - held_keys['a']
        ascend = held_keys['space'] or held_keys['r']
        descend = held_keys['shift'] or held_keys['left shift'] or held_keys['f']
        speed = 30 if held_keys['control'] or held_keys['left control'] else 12
        scale = speed / max(1, math.hypot(forward, strafe))
        return Vec3((math.sin(yaw) * forward + math.cos(yaw) * strafe) * scale,
                    (ascend - descend) * 8,
                    (math.cos(yaw) * forward - math.sin(yaw) * strafe) * scale)

    def _towards(self, target):
        delta = target - self.body.position
        horizontal = math.hypot(delta.x, delta.z)
        # Reducir la velocidad al acercarse para detenerse sin sobrepasar el destino.
        factor = min(16, math.sqrt(2 * 10 * horizontal)) / max(horizontal, 0.001)
        vertical = math.copysign(min(8, math.sqrt(2 * 6 * abs(delta.y))), delta.y)
        return Vec3(delta.x * factor, vertical, delta.z * factor)

    def _arrived(self, target):
        return (target - self.body.position).length() < 0.35 and self.velocity.length() < 0.7

    def _automatic_velocity(self):
        pos = self.body.position
        if self.mode == 'takeoff':
            target = Vec3(pos.x, self.target_altitude, pos.z)
            if self._arrived(target):
                self.mode = 'manual'
            return self._towards(target)
        if self.mode == 'land':
            # Frenar el desplazamiento horizontal antes de iniciar el descenso.
            if math.hypot(self.velocity.x, self.velocity.z) > 0.45:
                return Vec3(0, 0, 0)
            return Vec3(0, -min(2.7, max(0.55, (pos.y - self.GROUND) * 1.4)), 0)

        while self.transit and self._arrived(self.transit[0]):
            self.transit.pop(0)
        if self.transit:
            return self._towards(self.transit[0])

        destination = self.home if self.mode == 'return' else Vec3(*self.ROUTES[self.route_index][1][self.waypoint])
        if self.phase == 'climb':
            target = Vec3(pos.x, self.cruise_height, pos.z)
            if self._arrived(target):
                self.phase = 'approach'
            else:
                return self._towards(target)
        if self.phase == 'approach':
            target = Vec3(destination.x, self.cruise_height, destination.z)
            if not self._arrived(target):
                return self._towards(target)
            self.phase = 'land' if self.mode == 'return' else 'loop'
        if self.phase == 'land':
            # Centrar el dron en la base mientras baja.
            desired = self._towards(destination)
            desired.y = max(-4, desired.y)
            desired.y = min(-0.5, desired.y)
            return desired
        if self._arrived(destination):
            points = self.ROUTES[self.route_index][1]
            self.waypoint = (self.waypoint + 1) % len(points)
            destination = Vec3(*points[self.waypoint])
        return self._towards(destination)

    def _move(self, dt):
        pos = self.body.position
        touched_down = False
        epsilon = 0.00002
        for axis, (low, high) in enumerate(self.LIMITS):
            start = pos[axis]
            step = self.velocity[axis] * dt
            end = clamp(start + step, low, high)
            hit = 'Suelo' if axis == 1 and step < 0 else 'Límite de vuelo'
            if end == start + step:
                hit = ''
            # Barrer el segmento completo evita atravesar una valla con el turbo.
            if step:
                for name, bounds in self.obstacles:
                    if any(not (a + epsilon < pos[i] < b - epsilon)
                           for i, (a, b) in enumerate(bounds) if i != axis):
                        continue
                    near, far = bounds[axis]
                    if step > 0 and start <= near + epsilon and end >= near:
                        end, hit = near, name
                    elif step < 0 and start >= far - epsilon and end <= far:
                        end, hit = far, name
            pos[axis] = end
            if hit:
                self.velocity[axis] = 0
                self.contact, self.contact_time = hit, 1.3
                touched_down |= hit == 'Suelo'
                if axis == 1 and step < 0 and hit != 'Suelo' and self.mode == 'land':
                    self.mode = 'manual'
        self.body.position = pos
        if touched_down and self.mode in ('manual', 'land', 'return'):
            self.mode = 'ground'
            self.velocity = Vec3(0, 0, 0)

    def update(self, dt):
        self.elapsed += dt
        self.contact_time -= dt
        manual = self._manual_velocity()
        if self.mode == 'ground':
            if manual.y > 0:
                self.takeoff()
            if self.mode == 'ground':
                self._update_model(dt)
                return
        if self.battery <= 0:
            self.land()
        elif self.battery <= self.LOW_BATTERY and self.mode != 'land':
            self.return_home()
        elif (manual.length() > 0 and self.body.y > self.GROUND + 0.25
              and self.mode in ('route', 'return')):
            self.mode = 'manual'

        desired = manual if self.mode == 'manual' else self._automatic_velocity()
        horizontal = Vec3(self.velocity.x, 0, self.velocity.z)
        change = Vec3(desired.x, 0, desired.z) - horizontal
        max_change = (14 if desired.length() < self.velocity.length() else 10) * dt
        if change.length() > max_change:
            change *= max_change / change.length()
        self.velocity += change
        self.velocity.y += clamp(desired.y - self.velocity.y, -7 * dt, 7 * dt)
        self._move(dt)
        if self.mode != 'ground':
            load = 0.23 + self.velocity.length() * 0.012 + max(0, self.velocity.y) * 0.018
            self.battery = max(0.0, self.battery - load * dt)
        self._update_model(dt)

    def _update_model(self, dt):
        airborne = self.mode != 'ground'
        yaw = self.body.rotation_y
        moving_horizontally = math.hypot(self.velocity.x, self.velocity.z) > 0.5
        if self.mode in ('route', 'return'):
            if moving_horizontally:
                yaw = math.degrees(math.atan2(self.velocity.x, self.velocity.z))
        elif self.point_with_view or moving_horizontally:
            yaw = self.command_yaw
        smoothing = blend(6, dt)
        self.body.rotation_y += angle_difference(yaw, self.body.rotation_y) * smoothing
        heading = math.radians(self.body.rotation_y)
        forward = self.velocity.x * math.sin(heading) + self.velocity.z * math.cos(heading)
        lateral = self.velocity.x * math.cos(heading) - self.velocity.z * math.sin(heading)
        self.frame.rotation_x += (clamp(forward * 1.5, -23, 23) - self.frame.rotation_x) * smoothing
        self.frame.rotation_z += (clamp(-lateral * 1.5, -23, 23) - self.frame.rotation_z) * smoothing
        for rotor, direction in self.rotors:
            if airborne:
                rotor.rotation_y = (rotor.rotation_y + direction * 1500 * dt) % 360
        for led, tint in self.leds:
            if self.battery <= self.LOW_BATTERY:
                led.color = (color.rgb32(255, 164, 38) if int(self.elapsed * 5) % 2
                             else color.rgb32(85, 45, 12))
            else:
                led.color = tint
        self.shadow.position = (self.body.x, 0.06, self.body.z)
        size = max(0.6, 2.2 - self.body.y * 0.02)
        self.shadow.scale = (size, 0.01, size)
