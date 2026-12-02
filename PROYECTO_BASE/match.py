"""Persona 3: lógica original del partido y balón. Sustituible sin editar jugadores."""
from ursina import *
import math
import random
from config import HL, HW, rgb, cl
from players import PlayerVisual

class Player(Entity):
    def __init__(self, team, role, bx, bz, kit, shorts, speed, number=None):
        super().__init__(position=(bx, 0, bz))
        self.team = team
        self.atk = 1 if team == 0 else -1     # equipo 0 ataca hacia +X
        self.role = role
        self.bx, self.bz = bx, bz
        self.spd = speed
        self.chase = False
        self.phase = random.uniform(0, 6.28)
        self.mov = 0.0
        self.visual = PlayerVisual(self, kit, shorts, role, number)

    def reset(self):
        self.x, self.z = self.bx, self.bz

    def step(self, dt):
        spd = self.spd
        if self.role == 'GK':
            own_goal_x = -self.atk * HL
            if abs(ball.x - own_goal_x) < 14 and math.hypot(ball.x - self.x, ball.z - self.z) < 9:
                tx, tz = ball.x, ball.z
            else:
                tx, tz = self.bx, cl(ball.z * 0.35, -3.2, 3.2)
        elif self.role == 'REF':
            tx, tz = ball.x * 0.6, cl(ball.z * 0.6 + 5, -30, 30)
            spd = 4.5
        elif self.chase:
            tx, tz = ball.x, ball.z
        else:
            tx = self.bx + (ball.x - self.bx) * 0.3
            tz = self.bz + (ball.z - self.bz) * 0.3
            spd *= 0.55

        dx, dz = tx - self.x, tz - self.z
        d = math.hypot(dx, dz)
        moving = 0.0
        if d > 0.4:
            st = min(d, spd * dt)
            self.x += dx / d * st
            self.z += dz / d * st
            tr = math.degrees(math.atan2(dx, dz))
            diff = ((tr - self.rotation_y + 180) % 360) - 180
            self.rotation_y += diff * min(1, 10 * dt)
            moving = 1.0
        self.visual.animate(dt, spd if moving else 0.0)

class Ball:
    R = 0.22

    def __init__(self):
        self.e = Entity(model='sphere', scale=0.44, color=rgb(250, 250, 250))
        self.sh = Entity(model='sphere', scale=(0.5, 0.01, 0.5), color=rgb(0, 0, 0, 120), y=0.05)
        self.cd = 0.0
        self.reset()

    def reset(self):
        self.x, self.y, self.z = 0.0, self.R, 0.0
        self.vx = self.vy = self.vz = 0.0
        self.cd = 0.5

    def kick(self, vx, vy, vz):
        self.vx, self.vy, self.vz = vx, vy, vz
        self.cd = 0.45

    def step(self, dt):
        global goal_timer
        self.cd = max(0.0, self.cd - dt)
        self.vy -= 9.8 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        if self.y <= self.R:
            self.y = self.R
            self.vy = -self.vy * 0.55 if self.vy < -1.5 else 0.0
            f = max(0.0, 1 - 1.1 * dt)
            self.vx *= f
            self.vz *= f
            if abs(self.vx) < 0.05 and abs(self.vz) < 0.05:
                self.vx = self.vz = 0.0
        else:
            self.vx *= (1 - 0.15 * dt)
            self.vz *= (1 - 0.15 * dt)

        in_mouth = abs(self.z) < 3.66 and self.y < 2.44
        if abs(self.x) > HL:
            sgn = 1 if self.x > 0 else -1
            if in_mouth:
                if goal_timer <= 0:
                    score[0 if sgn > 0 else 1] += 1
                    goal_timer = 2.8
                    for player in players:
                        if player.team == (0 if sgn > 0 else 1):
                            player.visual.play_animation("celebrate")
                if abs(self.x) > HL + 1.9:
                    self.x = sgn * (HL + 1.9)
                    self.vx *= -0.15
                if abs(self.z) > 3.5:
                    self.z = 3.5 if self.z > 0 else -3.5
                    self.vz *= -0.2
            else:
                self.restart_in()
        elif abs(self.z) > HW:
            self.restart_in()

        self.e.position = (self.x, self.y, self.z)
        self.sh.position = (self.x, 0.05, self.z)
        k = 0.5 * max(0.3, 1 - self.y * 0.15)
        self.sh.scale = (k, 0.01, k)

    def restart_in(self):
        self.x = cl(self.x, -HL + 0.6, HL - 0.6)
        self.z = cl(self.z, -HW + 0.6, HW - 0.6)
        self.y = self.R
        self.vx = self.vy = self.vz = 0.0
        self.cd = 0.6

def initialize():
    global score, goal_timer, ball, FORM, KITS, players, referee
    score = [0, 0]
    goal_timer = 0.0
    ball = Ball()

    FORM = [('GK', -50.5, 0), ('DF', -36, -22), ('DF', -36, -8), ('DF', -36, 8), ('DF', -36, 22),
            ('MF', -20, -24), ('MF', -20, -8), ('MF', -20, 8), ('MF', -20, 24),
            ('FW', -6, -9), ('FW', -6, 9)]

    KITS = {
        0: (rgb(210, 40, 40), rgb(245, 245, 245), rgb(250, 220, 40)),    # rojo / arquero amarillo
        1: (rgb(40, 90, 215), rgb(245, 245, 245), rgb(60, 190, 90)),     # azul / arquero verde
    }

    players = []
    for team in (0, 1):
        kit, shorts, gk_kit = KITS[team]
        for number, (role, x, z) in enumerate(FORM, 1):
            if team == 1:
                x, z = -x, -z
            spd = random.uniform(5.2, 7.0) if role != 'GK' else 6.0
            players.append(Player(team, role, x, z, gk_kit if role == 'GK' else kit, shorts, spd, number))
    referee = Player(2, 'REF', 0, 4, rgb(20, 20, 20), rgb(20, 20, 20), 4.5)
    players.append(referee)

def update_game(dt):
    global goal_timer
    # los 2 jugadores de campo mas cercanos al balon de cada equipo persiguen
    for team in (0, 1):
        field = [p for p in players if p.team == team and p.role != 'GK']
        field.sort(key=lambda p: (p.x - ball.x) ** 2 + (p.z - ball.z) ** 2)
        for i, p in enumerate(field):
            p.chase = i < 2
    for p in players:
        p.step(dt)

    ball.step(dt)

    if goal_timer <= 0:
        for p in players:
            if p.role == 'REF' or ball.cd > 0 or ball.y > 1.3:
                continue
            if math.hypot(p.x - ball.x, p.z - ball.z) < 0.85:
                do_kick(p)
                break
    else:
        goal_timer -= dt
        if goal_timer <= 0:
            ball.reset()
            for p in players:
                p.reset()


def do_kick(p):
    p.visual.play_animation("save" if p.role == "GK" else "kick")
    gx = p.atk * HL
    dgoal = math.hypot(gx - p.x, 0 - p.z)
    if p.role == 'GK':
        a = random.uniform(-0.5, 0.5)
        ball.kick(p.atk * 17 * math.cos(a), random.uniform(4, 7), 17 * math.sin(a))
    elif dgoal < 28 and random.random() < 0.6:
        tz = random.uniform(-3.0, 3.0)
        dx, dz = gx - p.x, tz - p.z
        d = math.hypot(dx, dz)
        ball.kick(dx / d * 23, random.uniform(1.5, 5), dz / d * 23)
    else:
        mates = [m for m in players if m.team == p.team and m is not p and m.role != 'GK']
        m = random.choice(mates)
        dx, dz = m.x - p.x, m.z - p.z
        d = max(0.1, math.hypot(dx, dz))
        sp = cl(d * 1.1 + 5, 7, 21)
        ball.kick(dx / d * sp, d * 0.12 if d > 15 else 0.0, dz / d * sp)

def get_state():
    return {
        'score_red': score[0], 'score_blue': score[1],
        'goal_active': goal_timer > 0,
        'ball_position': (ball.x, ball.y, ball.z),
        'players': [{'team': p.team, 'role': p.role, 'position': tuple(p.position)} for p in players],
    }
