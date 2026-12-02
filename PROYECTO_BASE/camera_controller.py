"""Control de las vistas del dron y del partido."""

import math

from ursina import Vec3, camera, held_keys, mouse, window

from drone import angle_difference, blend, clamp


class CameraController:
    ORBIT, FPV, OVERHEAD, BALL = range(4)
    MODES = ('Tercera persona', 'FPV', 'Cenital', 'Seguimiento del balón')
    # El modo cenital usa un campo de visión amplio para encajar toda la cancha
    # desde el interior del estadio, por debajo de la cubierta.
    DEFAULT_FOV = (65, 75, 102, 59)

    def __init__(self, drone, ball):
        self.drone = drone
        self.ball = ball
        self.reset()

    def reset(self):
        self.mode = self.ORBIT
        self.yaw = self.view_yaw = 0.0
        self.pitch = self.view_pitch = 28.0
        self.distance = self.view_distance = 10.0
        self.fov = list(self.DEFAULT_FOV)
        self.stabilized = True
        self.tracked_ball = Vec3(self.ball.x, self.ball.y, self.ball.z)
        self.tracking_position = self.tracked_ball + Vec3(0, 24, -21)
        camera.fov = self.fov[self.mode]

    def input(self, key):
        if key == 'c':
            self.mode = (self.mode + 1) % len(self.MODES)
            if self.mode == self.FPV:
                self.yaw = self.view_yaw = self.drone.body.rotation_y
                self.pitch = self.view_pitch = 15.0
            if self.mode == self.ORBIT:
                self.pitch = self.view_pitch = clamp(self.pitch, 8, 84)
        elif key == 'g':
            self.stabilized = not self.stabilized
        elif key in ('scroll up', 'scroll down'):
            direction = -1 if key == 'scroll up' else 1
            if self.mode == self.ORBIT:
                self.distance = clamp(self.distance + direction * 1.6, 3.4, 36)
            else:
                self.fov[self.mode] = clamp(self.fov[self.mode] + direction * 5, 23, 110)

    def read_controls(self, dt):
        turn = held_keys['right arrow'] + held_keys['e'] - held_keys['left arrow'] - held_keys['q']
        tilt = held_keys['down arrow'] - held_keys['up arrow']
        self.yaw += turn * 80 * dt
        if self.mode in (self.ORBIT, self.FPV):
            self.pitch += tilt * 60 * dt
            if mouse.right:
                self.yaw += mouse.velocity[0] * 220
                self.pitch -= mouse.velocity[1] * 220
            limits = (-70, 70) if self.mode == self.FPV else (8, 84)
            self.pitch = clamp(self.pitch, *limits)
        self.yaw %= 360
        self.drone.command_yaw = self.yaw
        self.drone.point_with_view = self.mode == self.FPV

    def _clear_view_position(self, target, position):
        # Keep the camera on the target's side of any wall or roof it encounters.
        delta = position - target
        length = delta.length()
        if length < 0.00001:
            return position
        fraction = 1.0
        for _, bounds in self.drone.obstacles:
            if all(low < target[axis] < high for axis, (low, high) in enumerate(bounds)):
                continue
            enter, leave = 0.0, fraction
            for axis, (low, high) in enumerate(bounds):
                if abs(delta[axis]) < 0.00001:
                    if not low < target[axis] < high:
                        break
                    continue
                first = (low - target[axis]) / delta[axis]
                last = (high - target[axis]) / delta[axis]
                enter, leave = max(enter, min(first, last)), min(leave, max(first, last))
                if enter >= leave:
                    break
            else:
                fraction = min(fraction, max(0, enter - .20 / length))
        return target + delta * fraction

    def update(self, dt):
        smooth = blend(8, dt) if self.stabilized else 1
        self.view_yaw += angle_difference(self.yaw, self.view_yaw) * smooth
        self.view_pitch += (self.pitch - self.view_pitch) * smooth
        self.view_distance += (self.distance - self.view_distance) * smooth
        camera.fov += (self.fov[self.mode] - camera.fov) * smooth

        drone = self.drone
        drone.frame.visible = self.mode != self.FPV
        if self.mode == self.FPV:
            pitch, yaw, roll = self.view_pitch, self.view_yaw, 0
            if drone.mode in ('route', 'return'):
                yaw = drone.body.rotation_y
            if not self.stabilized:
                pitch += drone.frame.rotation_x
                roll = drone.frame.rotation_z
            drone.gimbal.world_rotation = (pitch, yaw, roll)
            camera.position = self._clear_view_position(drone.body.position, drone.fpv_mount.world_position)
            camera.rotation = (pitch, yaw, roll)
        else:
            drone.gimbal.world_rotation = (22, drone.body.rotation_y, 0)

        if self.mode == self.ORBIT:
            target = drone.body.position + Vec3(0, 0.22, 0)
            yaw, pitch = map(math.radians, (self.view_yaw, self.view_pitch))
            direction = Vec3(math.sin(yaw) * math.cos(pitch), -math.sin(pitch), math.cos(yaw) * math.cos(pitch))
            camera.position = self._clear_view_position(drone.body.position, target - direction * self.view_distance)
            camera.look_at(target if (camera.position - target).length() > .05 else drone.body.position)
        elif self.mode == self.OVERHEAD:
            ceiling = drone.roof_ceiling(0, 0)
            altitude = min(55.0, ceiling - 1.0) if ceiling is not None else 55.0
            camera.position = (0, altitude, 0)
            camera.rotation = (90, 0, 0)

        ball = Vec3(self.ball.x, self.ball.y, self.ball.z)
        tracking_blend = blend(7, dt) if self.stabilized else 1
        self.tracked_ball += (ball - self.tracked_ball) * tracking_blend
        offset = Vec3(0, 24, -21)
        self.tracking_position += (ball + offset - self.tracking_position) * tracking_blend
        if self.mode == self.BALL:
            camera.position = self._clear_view_position(self.tracked_ball, self.tracking_position)
            camera.look_at(self.tracked_ball)
