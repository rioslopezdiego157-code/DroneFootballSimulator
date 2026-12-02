"""Persona 3: simulación del partido, táctica y física del balón."""
import math
import random
from pathlib import Path

from PIL import Image
from ursina import Entity, Texture, Vec3

from config import HL, HW, cl, rgb
from players import PlayerVisual


GOAL_HALF_WIDTH = 3.66
GOAL_HEIGHT = 2.44
FRAME_RADIUS = 0.06
CLOCK_RATE = 15
HALF_LENGTH = 45 * 60
FORM = (
    ('GK', -50.5, 0), ('DF', -36, -22), ('DF', -36, -8),
    ('DF', -36, 8), ('DF', -36, 22), ('MF', -20, -24),
    ('MF', -20, -8), ('MF', -20, 8), ('MF', -20, 24),
    ('FW', -6, -9), ('FW', -6, 9),
)
KITS = {
    0: (rgb(210, 40, 40), rgb(245, 245, 245), rgb(250, 220, 40)),
    1: (rgb(40, 90, 215), rgb(245, 245, 245), rgb(60, 190, 90)),
}


class Player(Entity):
    def __init__(self, team, role, bx, bz, kit, shorts, speed, number=None):
        super().__init__(position=(bx, 0, bz))
        self.team = team
        self.atk = 1 if team == 0 else -1
        self.role = role
        self.number = number
        self.bx, self.bz = bx, bz
        self.spd = speed
        self.visual = PlayerVisual(self, kit, shorts, role, number)

    def reset(self):
        self.x, self.z = self.bx, self.bz
        self.rotation_y = self.atk * 90

    def step(self, dt, target):
        tx, tz, pace = target
        dx, dz = tx - self.x, tz - self.z
        distance = math.hypot(dx, dz)
        speed = 0
        if distance > 0.08:
            movement = min(distance, self.spd * pace * dt)
            self.x += dx * movement / distance
            self.z += dz * movement / distance
            heading = math.degrees(math.atan2(dx, dz))
            difference = (heading - self.rotation_y + 180) % 360 - 180
            self.rotation_y += difference * min(1, 10 * dt)
            speed = movement / dt
        self.visual.animate(dt, speed)


class Ball:
    R = 0.11

    def __init__(self):
        with Image.open(Path(__file__).with_name('match_ball.png')) as image:
            texture = Texture(image, filtering='bilinear')
        self.e = Entity(model='sphere', texture=texture, scale=2 * self.R, color=rgb(250, 250, 250))
        self.sh = Entity(model='sphere', scale=(0.28, 0.01, 0.28), color=rgb(0, 0, 0, 120))
        self.reset()

    def reset(self, x=0, z=0):
        self.x, self.y, self.z = x, self.R, z
        self.vx = self.vy = self.vz = 0.0
        self.e.rotation = (0, 0, 0)
        self.sync_visual()

    def kick(self, vx, vy, vz):
        self.vx, self.vy, self.vz = vx, vy, vz

    def step(self, dt):
        dx, dz = self.vx * dt, self.vz * dt
        self.x += dx
        self.z += dz
        self.vy -= 9.81 * dt
        self.y += self.vy * dt
        grounded = self.y <= self.R
        if grounded:
            self.y = self.R
            self.vy = -self.vy * 0.53 if self.vy < -1.1 else 0.0
        drag = math.exp(-(0.65 if grounded else 0.16) * dt)
        self.vx *= drag
        self.vz *= drag
        if grounded and math.hypot(self.vx, self.vz) < 0.12:
            self.vx = self.vz = 0.0
        self.roll(dx, dz)

    def roll(self, dx, dz):
        travel = math.hypot(dx, dz)
        if travel:
            axis = Vec3(dz / travel, 0, -dx / travel)
            self.e.rotate(axis * math.degrees(travel / self.R), relative_to=self.e.parent)

    def sync_visual(self):
        self.e.position = (self.x, self.y, self.z)
        self.sh.position = (self.x, 0.05, self.z)
        size = 0.28 * max(0.3, 1 - self.y * 0.15)
        self.sh.scale = (size, 0.01, size)


def initialize():
    global score, ball, teams, players, clock, period, phase, restart, goal_timer
    global carrier, last_touch, pending_pass, touch_lock, decision_delay, statistics, active_shot, release_delay
    score = [0, 0]
    clock, period, goal_timer = 0.0, 1, 0.0
    carrier = last_touch = pending_pass = touch_lock = None
    active_shot = None
    release_delay = 0.0
    decision_delay = 0.0
    statistics = [
        dict(possession_seconds=0.0, passes=0, completed_passes=0, shots=0,
             shots_on_target=0, interceptions=0, saves=0)
        for _ in range(2)
    ]
    ball = Ball()
    teams = [[], []]
    for team in (0, 1):
        kit, shorts, gk_kit = KITS[team]
        direction = 1 if team == 0 else -1
        for number, (role, x, z) in enumerate(FORM, 1):
            speed = 6.4 if role == 'GK' else random.uniform(5.8, 7.1)
            player = Player(team, role, direction * x, direction * z,
                            gk_kit if role == 'GK' else kit, shorts, speed, number)
            player.reset()
            teams[team].append(player)
    referee = Player(2, 'REF', 0, 4, rgb(20, 20, 20), rgb(20, 20, 20), 4.5)
    players = teams[0] + teams[1] + [referee]
    set_restart('kickoff', 0, 0, 0)


def distance(player, x, z):
    return math.hypot(player.x - x, player.z - z)


def clearance(team, x, z):
    return min(distance(opponent, x, z) for opponent in teams[1 - team])


def lane_clearance(team, x, z, tx, tz, *, include_keeper=True):
    dx, dz = tx - x, tz - z
    length_squared = dx * dx + dz * dz
    if length_squared < 0.01:
        return 0.0
    gap = float('inf')
    for opponent in teams[1 - team]:
        if not include_keeper and opponent.role == 'GK':
            continue
        t = ((opponent.x - x) * dx + (opponent.z - z) * dz) / length_squared
        if 0 <= t <= 1:
            gap = min(gap, distance(opponent, x + t * dx, z + t * dz))
    return gap


def tactical_targets():
    targets = {players[-1]: (ball.x * 0.65, cl(ball.z * 0.65 + 6, -30, 30), 0.75)}
    future_x = cl(ball.x + ball.vx * 0.24, -HL + 0.4, HL - 0.4)
    future_z = cl(ball.z + ball.vz * 0.24, -HW + 0.4, HW - 0.4)
    if pending_pass is not None:
        receiver = pending_pass[1]
    else:
        receiver = None
    for team, squad in enumerate(teams):
        attacking = carrier is not None and carrier.team == team
        runner = min(squad[1:], key=lambda p: distance(p, future_x, future_z) / p.spd)
        if receiver is not None and receiver.team == team and carrier is None:
            runner = receiver
        keeper = squad[0]
        defending = not attacking and -keeper.atk * ball.x > HL - 15 and abs(ball.z) < 14
        if defending and distance(keeper, future_x, future_z) < 6.5:
            targets[keeper] = (future_x, future_z, 1)
        else:
            targets[keeper] = (keeper.bx, cl(ball.z * 0.24, -3.1, 3.1), 0.8)
        for p in squad[1:]:
            if p is carrier:
                lane = cl(p.z - ball.z * 0.12, -HW + 2, HW - 2)
                targets[p] = (p.atk * (HL - 0.8), lane, 0.72)
            elif p is runner and not attacking:
                targets[p] = (future_x, future_z, 1)
            else:
                # Maintain the formation while offering passing lanes or covering behind the press.
                push = 13 if attacking and p.role != 'DF' else (-4 if not attacking else 2)
                base_x = p.bx + ball.x * 0.36 + p.atk * push
                if attacking and p.role == 'FW':
                    base_x = p.atk * max(p.atk * base_x, p.atk * ball.x + 10)
                px = cl(base_x, -HL + 1, HL - 1)
                pz = cl(p.bz * (1 if attacking else 0.75) + ball.z * 0.23, -HW + 1, HW - 1)
                targets[p] = (px, pz, 0.82)
    return targets


def set_restart(kind, team, x, z):
    global phase, restart, carrier, last_touch, pending_pass, touch_lock, decision_delay
    phase = 'restart'
    carrier = last_touch = pending_pass = touch_lock = None
    decision_delay = 0
    ball.reset(x, z)
    if kind == 'kickoff':
        for p in players:
            p.reset()
    squad = teams[team]
    eligible = squad if kind == 'goal_kick' else squad[1:]
    taker = min(eligible, key=lambda p: distance(p, x, z))
    restart = (kind, team, taker)


def advance_restart(dt):
    global phase, restart
    kind, team, taker = restart
    for player in players:
        if player is taker:
            target = (ball.x, ball.z, 1)
        else:
            target = (player.bx, player.bz, 0.65)
        player.step(dt, target)
    if distance(taker, ball.x, ball.z) > 0.55:
        return
    phase, restart = 'playing', None
    receiver = select_pass(taker, restart_kind=kind)
    launch_pass(taker, receiver, lift=3.2 if kind in ('throw_in', 'corner') else 0.25)


def select_pass(player, restart_kind=None):
    def value(mate):
        gap = lane_clearance(player.team, ball.x, ball.z, mate.x, mate.z)
        progress = player.atk * (mate.x - ball.x)
        length = distance(mate, ball.x, ball.z)
        open_space = clearance(player.team, mate.x, mate.z)
        preferred_length = 12 if restart_kind == 'kickoff' else 16
        return (3.2 * min(gap, 4) + 1.65 * min(open_space, 7)
                + 1.05 * cl(progress, -12, 18) - 0.8 * abs(length - preferred_length))

    return max((p for p in teams[player.team][1:] if p is not player), key=value)


def release(player, tx, tz, speed, lift, animation='kick'):
    global carrier, last_touch, touch_lock, release_delay
    dx, dz = tx - ball.x, tz - ball.z
    length = math.hypot(dx, dz)
    if length < 0.05:
        dx, dz, length = player.atk, 0, 1
    ball.kick(dx * speed / length, lift, dz * speed / length)
    player.visual.play_animation(animation)
    carrier, last_touch, touch_lock = None, player, player
    release_delay = 0.075


def launch_pass(player, receiver, lift=0.15):
    global pending_pass
    length = distance(receiver, ball.x, ball.z)
    speed = cl(5 + length * 0.77, 9, 24)
    release(player, receiver.x, receiver.z, speed, lift)
    pending_pass = (player, receiver)
    statistics[player.team]['passes'] += 1


def decide_action(player):
    global pending_pass
    goal_x = player.atk * HL
    remaining = abs(goal_x - ball.x)
    pressure = clearance(player.team, ball.x, ball.z)
    keeper = teams[1 - player.team][0]
    tz = -2.7 if keeper.z >= 0 else 2.7
    shooting_lane = lane_clearance(player.team, ball.x, ball.z, goal_x, tz, include_keeper=False)
    if player.role == 'GK' and pressure < 5:
        release(player, player.atk * 18, -ball.z * 0.35, 25, 5)
        pending_pass = None
    elif remaining < 34 and abs(ball.z) < 17 and (shooting_lane > 0.82 or remaining < 7):
        travel = max(0.15, math.hypot(remaining, tz - ball.z) / 25)
        lift = (0.95 - ball.y) / travel + 4.905 * travel
        release(player, goal_x, tz, 26, min(7, lift))
        pending_pass = None
        statistics[player.team]['shots'] += 1
        return player.team
    else:
        receiver = select_pass(player)
        forward_pressure = lane_clearance(player.team, ball.x, ball.z,
                                          ball.x + 5 * player.atk, ball.z)
        if (player.role == 'GK' or forward_pressure < 1.2 or pressure < 2.6 or decision_delay <= -1.6
                or (player.atk * (receiver.x - player.x) > 9 and pressure < 8)):
            launch_pass(player, receiver)
    return None


def contact_ball(shot_team):
    global carrier, last_touch, pending_pass, touch_lock, decision_delay
    if touch_lock is not None and distance(touch_lock, ball.x, ball.z) > 1.4:
        touch_lock = None
    eligible = []
    pace = math.hypot(ball.vx, ball.vz)
    for p in players[:-1]:
        if p is touch_lock:
            continue
        keeper = p.role == 'GK' and -p.atk * ball.x >= HL - 16.5 and abs(ball.z) <= 20.16
        reach = 1.02 if keeper else (0.35 if shot_team is not None else 0.62)
        if distance(p, ball.x, ball.z) <= reach and ball.y <= (2.1 if keeper else 0.85):
            eligible.append((p, keeper))
    if not eligible:
        return shot_team
    p, keeper = min(eligible, key=lambda candidate: distance(candidate[0], ball.x, ball.z))
    previous_touch = last_touch
    last_touch = p
    controls_ball = keeper or pace <= 16 or (pending_pass is not None and p is pending_pass[1])
    if pending_pass is not None:
        passer, _ = pending_pass
        if p.team == passer.team and p is not passer and controls_ball:
            statistics[p.team]['completed_passes'] += 1
        pending_pass = None
    if previous_touch is not None and previous_touch.team != p.team and controls_ball and not keeper:
        statistics[p.team]['interceptions'] += 1
    if keeper and shot_team == 1 - p.team and shot_on_target(p):
        statistics[p.team]['saves'] += 1
        statistics[shot_team]['shots_on_target'] += 1
        animation = 'save'
        if abs(ball.z - p.z) > 0.58:
            side = (ball.z - p.z) * p.atk
            animation = 'dive_left' if side > 0 else 'dive_right'
        p.visual.play_animation(animation)
    if controls_ball:
        carrier, decision_delay = p, 0.22
        ball.kick(0, 0, 0)
    else:
        # A fast ball hitting an outfield player deflects away from the body.
        dx, dz = ball.x - p.x, ball.z - p.z
        norm = max(math.hypot(dx, dz), 0.1)
        if dx == dz == 0:
            dx, norm = -ball.vx, pace
        ball.kick(pace * 0.36 * dx / norm, 1.5, pace * 0.36 * dz / norm)
        touch_lock = p
    return None


def shot_on_target(keeper):
    goal_x = -keeper.atk * HL
    if keeper.atk * ball.vx >= -0.1:
        return False
    travel = (goal_x - ball.x) / ball.vx
    y = max(ball.R, ball.y + ball.vy * travel - 4.905 * travel**2)
    return (travel >= 0 and abs(ball.z + ball.vz * travel) < GOAL_HALF_WIDTH - ball.R
            and y < GOAL_HEIGHT - ball.R)


def resolve_goal_frame(previous):
    if abs(previous[0]) >= HL - ball.R - FRAME_RADIUS:
        return
    if abs(ball.x) < HL - ball.R - FRAME_RADIUS:
        return
    radius = ball.R + FRAME_RADIUS
    post = abs(abs(ball.z) - GOAL_HALF_WIDTH) < radius and ball.y <= GOAL_HEIGHT
    bar = abs(ball.y - GOAL_HEIGHT) < radius and abs(ball.z) <= GOAL_HALF_WIDTH + radius
    if post or bar:
        ball.x = math.copysign(HL - radius - 0.001, ball.x)
        ball.vx *= -0.62
        ball.vz *= 0.8
        if bar:
            ball.vy = -abs(ball.vy) * 0.6


def resolve_ball_boundaries(previous, shot_team):
    global phase, goal_timer, carrier, pending_pass
    x, y, z = previous
    crossings = []
    for before, after, limit, line in ((x, ball.x, HL, 'goal_line'), (z, ball.z, HW, 'touchline')):
        edge = math.copysign(limit + ball.R, after)
        if abs(after) > limit + ball.R and abs(before) <= limit + ball.R:
            crossings.append(((edge - before) / (after - before), line))
    if not crossings:
        return
    fraction, line = min(crossings)
    cross_x = x + (ball.x - x) * fraction
    cross_y = y + (ball.y - y) * fraction
    cross_z = z + (ball.z - z) * fraction
    if line == 'goal_line':
        attacker = 0 if cross_x > 0 else 1
        defender = 1 - attacker
        if (abs(cross_z) + ball.R < GOAL_HALF_WIDTH - FRAME_RADIUS
                and cross_y + ball.R < GOAL_HEIGHT - FRAME_RADIUS):
            score[attacker] += 1
            if shot_team == attacker:
                statistics[attacker]['shots_on_target'] += 1
            phase, goal_timer = 'goal', 2.25
            carrier = pending_pass = None
            ball.kick(0, 0, 0)
            for p in teams[attacker]:
                p.visual.play_animation('celebrate')
        elif last_touch is not None and last_touch.team == defender:
            set_restart('corner', attacker, math.copysign(HL - 0.26, cross_x),
                        math.copysign(HW - 0.26, cross_z))
        else:
            set_restart('goal_kick', defender, math.copysign(HL - 5.5, cross_x),
                        math.copysign(4, cross_z))
    else:
        team = 1 - last_touch.team if last_touch is not None else 0
        set_restart('throw_in', team, cl(cross_x, -HL + 0.3, HL - 0.3),
                    math.copysign(HW - 0.18, cross_z))


def update_game(dt):
    global clock, period, phase, goal_timer, carrier, decision_delay, active_shot, last_touch, release_delay
    if dt <= 0 or phase == 'finished':
        return
    if phase == 'goal':
        goal_timer -= dt
        if goal_timer <= 0:
            set_restart('kickoff', 1 - (0 if ball.x > 0 else 1), 0, 0)
        else:
            for p in players:
                p.visual.animate(dt, 0)
        return
    if phase == 'restart':
        active_shot = None
        advance_restart(dt)
        return

    clock = min(period * HALF_LENGTH, clock + dt * CLOCK_RATE)
    if clock >= period * HALF_LENGTH:
        if period == 2:
            phase = 'finished'
        else:
            period = 2
            set_restart('kickoff', 1, 0, 0)
        return
    if last_touch is not None:
        statistics[last_touch.team]['possession_seconds'] += dt
    targets = tactical_targets()
    for p in players:
        p.step(dt, targets[p])

    if carrier is not None:
        # Keep the ball at the carrier's feet and let a nearby opponent win it.
        previous_x, previous_z = ball.x, ball.z
        angle = math.radians(carrier.rotation_y)
        ball.x = cl(carrier.x + 0.45 * math.sin(angle), -HL + ball.R, HL - ball.R)
        ball.z = cl(carrier.z + 0.45 * math.cos(angle), -HW + ball.R, HW - ball.R)
        ball.y = ball.R
        ball.roll(ball.x - previous_x, ball.z - previous_z)
        if decision_delay <= 0:
            active_shot = decide_action(carrier)
        if carrier is not None and carrier.role != 'GK' and decision_delay < -0.2:
            challenger = min(teams[1 - carrier.team], key=lambda p: distance(p, ball.x, ball.z))
            if (distance(challenger, ball.x, ball.z) < 0.48
                    and carrier.atk * (challenger.x - carrier.x) > 0.25):
                carrier = challenger
                statistics[challenger.team]['interceptions'] += 1
                decision_delay = 0.22
        decision_delay -= dt
        if carrier is not None:
            # The latest controlled touch also drives the possession clock.
            last_touch = carrier
    if carrier is None:
        steps = math.ceil(dt / (1 / 180))
        for _ in range(steps):
            previous = (ball.x, ball.y, ball.z)
            ball.step(dt / steps)
            resolve_goal_frame(previous)
            resolve_ball_boundaries(previous, active_shot)
            if phase != 'playing':
                break
            release_delay -= dt / steps
            if release_delay <= 0:
                active_shot = contact_ball(active_shot)
            if carrier is not None:
                break
    ball.sync_visual()


def get_state():
    total_possession = sum(s['possession_seconds'] for s in statistics)
    return {
        'score_red': score[0], 'score_blue': score[1],
        'goal_active': phase == 'goal',
        'ball_position': (ball.x, ball.y, ball.z),
        'players': [{'team': p.team, 'role': p.role, 'position': tuple(p.position)} for p in players],
        'clock_seconds': int(clock), 'period': period, 'phase': phase,
        'restart': {'kind': restart[0], 'team': restart[1]} if restart is not None else None,
        'possession_team': last_touch.team if last_touch is not None and phase == 'playing' else None,
        'statistics': {
            name: {**stats, 'possession_percent': round(100 * stats['possession_seconds'] / total_possession, 1)
                   if total_possession else 0.0}
            for name, stats in zip(('red', 'blue'), statistics)
        },
    }
