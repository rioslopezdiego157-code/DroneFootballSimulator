"""Persona 3: simulación del partido, táctica y física del balón."""
import math
import random
from pathlib import Path
from typing import NamedTuple

from PIL import Image
from ursina import Entity, Texture, Vec3

from config import HL, HW, cl, rgb
from players import ACTION_DURATIONS, PlayerVisual


GOAL_HALF_WIDTH = 3.66
GOAL_HEIGHT = 2.44
FRAME_RADIUS = 0.06
CLOCK_RATE = 15
HALF_LENGTH = 45 * 60
FORMATION_RESPONSE = {
    'DF': (0.24, 0.15, 1.5), 'MF': (0.34, 0.23, 1.15),
    'FW': (0.40, 0.19, 0.9),
}
ATTACK_FLANK = {'left': -1, 'right': 1, 'central': 0, 'support': 0}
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


class PassPlan(NamedTuple):
    receiver: 'Player'
    x: float
    z: float
    progress: float
    space: float
    lane: float


class Player(Entity):
    def __init__(self, team, role, bx, bz, kit, shorts, speed, number=None):
        super().__init__(position=(bx, 0, bz))
        self.team = team
        self.atk = 1 if team == 0 else -1
        self.role = role
        self.number = number
        self.bx, self.bz = bx, bz
        self.spd = speed
        self.vx = self.vz = 0.0
        self.visual = PlayerVisual(self, kit, shorts, role, number)

    def reset(self):
        self.x, self.z = self.bx, self.bz
        self.vx = self.vz = 0.0
        self.rotation_y = self.atk * 90

    def step(self, dt, target, settle_radius=0.08):
        tx, tz, pace = target
        dx, dz = tx - self.x, tz - self.z
        gap = math.hypot(dx, dz)
        positional = settle_radius > 0.08
        acceleration = 6.0 if positional else 20.0
        braking = 8.0 if positional else 22.0
        desired_speed = min(self.spd * pace, math.sqrt(2 * braking * max(0, gap - settle_radius)))
        scale = desired_speed / gap if gap else 0.0
        change_x, change_z = dx * scale - self.vx, dz * scale - self.vz
        change = math.hypot(change_x, change_z)
        limit = braking if desired_speed < math.hypot(self.vx, self.vz) else acceleration
        blend = min(1.0, limit * dt / change) if change else 0.0
        old_x, old_z = self.x, self.z
        self.x = cl(old_x + (self.vx + change_x * blend) * dt, -HL + 0.2, HL - 0.2)
        self.z = cl(old_z + (self.vz + change_z * blend) * dt, -HW + 0.15, HW - 0.15)
        self.vx, self.vz = (self.x - old_x) / dt, (self.z - old_z) / dt
        speed = math.hypot(self.vx, self.vz)
        look_x, look_z = self.vx, self.vz
        if positional and speed < 0.35:
            look_x, look_z = ball.x - self.x, ball.z - self.z
        if math.hypot(look_x, look_z) > 0.05:
            heading = math.degrees(math.atan2(look_x, look_z))
            difference = (heading - self.rotation_y + 180) % 360 - 180
            self.rotation_y += cl(difference, -240 * dt, 240 * dt)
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


def initialize(seed=None):
    global score, ball, teams, players, clock, period, phase, restart, goal_timer
    global carrier, last_touch, pending_pass, touch_lock, decision_delay, statistics, active_shot, release_delay
    global tactics_rng
    tactics_rng = random.Random(seed)
    score = [0, 0]
    clock, period, goal_timer = 0.0, 1, 0.0
    carrier = last_touch = pending_pass = touch_lock = None
    active_shot = None
    release_delay = 0.0
    decision_delay = 0.0
    statistics = [
        dict(possession_seconds=0.0, passes=0, completed_passes=0, shots=0,
             shots_on_target=0, crosses=0, completed_crosses=0,
             interceptions=0, tackles=0, blocks=0, saves=0)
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


def in_crossing_zone(team):
    direction = 1 if team == 0 else -1
    return direction * ball.x >= HL - 26 and abs(ball.z) >= 13.5


def box_run(player):
    wing = math.copysign(1, ball.z if cross_target is None else cross_wing)
    near_post = player.bz * wing > 0
    return (player.atk * (HL - (10 if near_post else 13)),
            wing * (5 if near_post else -6.5))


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


def tactical_targets(dt):
    global formation_x, formation_z, attack_team, attack_style
    # The formation follows the play over several frames. The press reads the live ball.
    blend = 1 - math.exp(-dt / 0.8)
    formation_x += (ball.x - formation_x) * blend
    formation_z += (ball.z - formation_z) * blend
    positional_radii = {}
    targets = {players[-1]: (ball.x * 0.65, cl(ball.z * 0.65 + 6, -30, 30), 0.75)}
    future_x = cl(ball.x + ball.vx * 0.24, -HL + 0.4, HL - 0.4)
    future_z = cl(ball.z + ball.vz * 0.24, -HW + 0.4, HW - 0.4)
    receiver = pending_pass[1] if pending_pass is not None else None
    attacking_team = carrier.team if carrier is not None else (
        receiver.team if receiver is not None else None
    )
    if attacking_team is not None and attacking_team != attack_team:
        attack_team = attacking_team
        attack_style = tactics_rng.choice(('left', 'right', 'central', 'support'))
    for team, squad in enumerate(teams):
        attacking = attacking_team == team
        runner = min(squad[1:], key=lambda p: distance(p, future_x, future_z) / p.spd)
        previous_runner = pressers[team]
        if previous_runner is not None:
            previous_eta = distance(previous_runner, future_x, future_z) / previous_runner.spd
            best_eta = distance(runner, future_x, future_z) / runner.spd
            if previous_eta < best_eta + 0.38:
                runner = previous_runner
        if receiver is not None and receiver.team == team and carrier is None:
            runner = receiver
        block = None
        block_z = 0.0
        if active_shot == 1 - team and abs(ball.vx) > 1:
            for defender in squad[1:]:
                travel = (defender.x - ball.x) / ball.vx
                if 0.06 <= travel <= 0.45:
                    intercept_z = ball.z + ball.vz * travel
                    if abs(defender.z - intercept_z) <= 0.55 + defender.spd * travel:
                        block, block_z = defender, intercept_z
                        break
        pressers[team] = None if attacking else runner
        cover = None
        mark = None
        if carrier is not None and not attacking:
            outlets = [p for p in teams[carrier.team][1:] if p is not carrier
                       and carrier.atk * (p.x - ball.x) > 2]
            if outlets:
                mark = min(outlets, key=lambda p: distance(p, ball.x, ball.z))
                cover = min((p for p in squad[1:] if p is not runner),
                            key=lambda p: distance(p, mark.x, mark.z))
        keeper = squad[0]
        defending = not attacking and -keeper.atk * ball.x > HL - 15 and abs(ball.z) < 14
        if active_shot == 1 - team and keeper.atk * ball.vx < -1:
            travel = (keeper.bx - ball.x) / ball.vx
            if 0 < travel < 0.55:
                intercept_z = cl(ball.z + ball.vz * travel, -3.15, 3.15)
                targets[keeper] = (keeper.bx, intercept_z, 0.9)
            else:
                targets[keeper] = (keeper.bx, cl(ball.z * 0.24, -3.1, 3.1), 0.8)
        elif defending and distance(keeper, future_x, future_z) < 6.5:
            targets[keeper] = (future_x, future_z, 1)
        else:
            targets[keeper] = (keeper.bx, cl(ball.z * 0.24, -3.1, 3.1), 0.8)
        for p in squad[1:]:
            if p is carrier:
                targets[p] = (*dribble_space(p)[0], 0.91)
            elif p is receiver:
                aim = cross_target if cross_target is not None and (ball.y > 0.85 or ball.vy > 1) else (future_x, future_z)
                targets[p] = (*aim, 1)
            elif attacking and p.role == 'FW' and (in_crossing_zone(team) or cross_target is not None):
                targets[p] = (*box_run(p), 0.98)
            elif p is block:
                targets[p] = (p.x, block_z, 1)
            elif p is runner and not attacking:
                press_x = future_x - p.atk * 0.55 if carrier is not None else future_x
                targets[p] = (press_x, future_z, 1.07)
            elif p is cover:
                targets[p] = (mark.x - p.atk * 1.25, mark.z * 0.8 + ball.z * 0.2, 0.83)
                positional_radii[p] = 0.65
            else:
                # Maintain the formation while offering passing lanes or covering behind the press.
                push = 13 if attacking and p.role != 'DF' else (-4 if not attacking else 2)
                follow_x, follow_z, radius = FORMATION_RESPONSE[p.role]
                base_x = p.bx + formation_x * follow_x + p.atk * push
                if attacking and (p.role == 'FW' or (p.role == 'MF' and abs(p.bz) > 15)):
                    lead = 14 if p.role == 'FW' else 6
                    if p.bz * formation_z > 0:
                        lead -= 3
                    base_x = p.atk * max(p.atk * base_x, p.atk * formation_x + lead)
                px = cl(base_x, -HL + 1, HL - 1)
                pz = cl(p.bz * (1 if attacking else 0.75) + formation_z * follow_z, -HW + 1, HW - 1)
                if attacking and p.role != 'DF':
                    flank = ATTACK_FLANK[attack_style] * p.atk
                    if flank and p.bz * flank > 0:
                        pz = cl(pz + flank * 5, -HW + 1, HW - 1)
                    elif attack_style == 'central':
                        pz *= 0.78
                pace = 0.95 if attacking and p.role != 'DF' else 0.72
                targets[p] = (px, pz, pace)
                positional_radii[p] = radius
    return targets, positional_radii


def set_restart(kind, team, x, z):
    global phase, restart, carrier, last_touch, pending_pass, touch_lock, decision_delay
    global formation_x, formation_z, pressers
    global attack_team, attack_style, duel_player, duel_time
    global cross_target, cross_wing
    phase = 'restart'
    carrier = last_touch = pending_pass = touch_lock = None
    cross_target, cross_wing = None, 0.0
    decision_delay = 0
    formation_x, formation_z = x, z
    pressers = [None, None]
    attack_team, attack_style = None, 'support'
    duel_player, duel_time = None, 0.0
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
    plan = select_pass(taker, restart_kind=kind)
    animation = 'keeper_kick' if kind == 'goal_kick' and taker.role == 'GK' else 'kick'
    launch_pass(taker, plan, lift=3.2 if kind in ('throw_in', 'corner') else 0.25,
                animation=animation)


def select_pass(player, restart_kind=None):
    def value(plan):
        length = math.hypot(plan.x - ball.x, plan.z - ball.z)
        preferred_length = 12 if restart_kind == 'kickoff' else 17
        flank = ATTACK_FLANK[attack_style] * player.atk
        width = 0.22 * flank * plan.z if flank else -0.12 * abs(plan.z)
        if attack_style == 'support':
            preferred_length -= 5
        return (3.6 * min(plan.lane, 4) + 2 * min(plan.space, 6) + width
                + 1.15 * cl(plan.progress, -10, 20) - 0.65 * abs(length - preferred_length))

    options = []
    for mate in teams[player.team][1:]:
        length = distance(mate, ball.x, ball.z)
        if mate is player or length < 3 or length > 34:
            continue
        lead_time = min(0.65, length / 25)
        positions = [(mate.x, mate.z)]
        if restart_kind is None and mate.role != 'DF':
            positions.append((
                cl(mate.x + mate.vx * lead_time + player.atk * 1.2, -HL + 2, HL - 2),
                cl(mate.z + mate.vz * lead_time, -HW + 1, HW - 1),
            ))
        for x, z in positions:
            options.append(PassPlan(
                mate, x, z, player.atk * (x - ball.x), clearance(player.team, x, z),
                lane_clearance(player.team, ball.x, ball.z, x, z),
            ))
    viable = [p for p in options if p.lane >= 1.25 and p.space >= 1.8]
    candidates = viable or (options if restart_kind else [])
    if not candidates:
        return None
    ranked = sorted(((value(plan), plan) for plan in candidates), key=lambda pair: pair[0], reverse=True)
    best = ranked[0][0]
    shortlist = [(score, plan) for score, plan in ranked[:5] if score >= best - 8]
    return tactics_rng.choices([plan for _, plan in shortlist],
                               weights=[math.exp((score - best) / 4) for score, _ in shortlist])[0]


def dribble_space(player):
    x = cl(player.x + player.atk * 7, -HL + 0.8, HL - 0.8)
    # Look for space ahead, including runs up either side of the nearest defender.
    def value(target):
        tx, tz = target
        lane = lane_clearance(player.team, player.x, player.z, tx, tz)
        space = clearance(player.team, tx, tz)
        flank = ATTACK_FLANK[attack_style] * player.atk
        return min(lane, 3.5) + 0.42 * min(space, 7) - 0.11 * abs(tz - player.z) + 0.11 * flank * (tz - player.z)

    targets = [(x, cl(player.z + lateral, -HW + 2, HW - 2)) for lateral in (0, -4.5, 4.5)]
    target = max(targets, key=value)
    return target, value(target)


def select_cross(player):
    if not in_crossing_zone(player.team):
        return None
    options = []
    for striker in teams[player.team][1:]:
        if striker is player or striker.role != 'FW':
            continue
        run_x, run_z = box_run(striker)
        for x, z in ((run_x, run_z), (run_x - 2.3 * player.atk, run_z * 0.72)):
            length = math.hypot(x - ball.x, z - ball.z)
            flight = cl(.9 + length / 29, 1.3, 2.05)
            run_time = distance(striker, x, z) / striker.spd
            space = clearance(player.team, x, z)
            if run_time > flight * 0.78 or space < 1.75:
                continue
            opponents = teams[1 - player.team]
            opponent_time = min(distance(rival, x, z) / rival.spd for rival in opponents[1:])
            if opponent_time < run_time + 0.12:
                continue
            score = min(space, 5) + (flight - run_time) - .045 * abs(z)
            options.append((score, striker, x, z, flight))
    return max(options, key=lambda option: option[0], default=None)


def launch_cross(player, target):
    global pending_pass, cross_target, cross_wing
    _, receiver, x, z, flight = target
    length = math.hypot(x - ball.x, z - ball.z)
    # Invert the ball's air drag to reach the target at a playable height.
    speed = length * .16 / -math.expm1(-.16 * flight)
    lift = (0.55 - ball.y) / flight + 4.905 * flight
    release(player, x, z, speed, lift)
    pending_pass = (player, receiver)
    cross_target, cross_wing = (x, z), ball.z
    statistics[player.team]['passes'] += 1
    statistics[player.team]['crosses'] += 1


def release(player, tx, tz, speed, lift, animation='kick'):
    global carrier, last_touch, touch_lock, release_delay
    global duel_player, duel_time
    global cross_target
    dx, dz = tx - ball.x, tz - ball.z
    length = math.hypot(dx, dz)
    if length < 0.05:
        dx, dz, length = player.atk, 0, 1
    ball.kick(dx * speed / length, lift, dz * speed / length)
    player.visual.play_animation(animation)
    carrier, last_touch, touch_lock = None, player, player
    release_delay = 0.075
    duel_player, duel_time = None, 0.0
    cross_target = None


def launch_pass(player, plan, lift=0.15, animation='kick'):
    global pending_pass
    if plan is None:
        release(player, ball.x + player.atk * 10, ball.z * 0.65, 13, lift, animation)
        return
    length = math.hypot(plan.x - ball.x, plan.z - ball.z)
    speed = cl(8 + length * 0.65, 10, 28)
    release(player, plan.x, plan.z, speed, lift, animation)
    pending_pass = (player, plan.receiver)
    statistics[player.team]['passes'] += 1


def decide_action(player):
    global pending_pass
    goal_x = player.atk * HL
    remaining = abs(goal_x - ball.x)
    pressure = clearance(player.team, ball.x, ball.z)
    if player.role == 'GK' and pressure < 5:
        release(player, player.atk * 18, -ball.z * 0.35, 25, 5, 'keeper_kick')
        return None
    if player.role == 'GK':
        launch_pass(player, select_pass(player), lift=0.4, animation='roll_out')
        return None

    cross = select_cross(player)
    if cross is not None:
        launch_cross(player, cross)
        return None

    plan = select_pass(player)
    if remaining < 28 and abs(ball.z) < 19:
        keeper = teams[1 - player.team][0]
        angles = [
            (lane_clearance(player.team, ball.x, ball.z, goal_x, z, include_keeper=False), z)
            for z in (-3.0, -1.8, 0.0, 1.8, 3.0)
        ]
        shooting_lane, tz = tactics_rng.choices(angles, weights=[
            math.exp(1.5 * min(gap, 2) + 0.45 * abs(z - keeper.z))
            for gap, z in angles
        ])[0]
        teammate_closer = plan is not None and plan.progress > 7 and abs(plan.z) < 12
        minimum_lane = 0.45 if remaining < 18 else 0.72
        if shooting_lane >= minimum_lane and (remaining < 18 or (pressure < 5 and not teammate_closer)):
            travel = max(0.12, math.hypot(remaining, tz - ball.z) / 27)
            height = tactics_rng.uniform(0.6, 1.65)
            tz += tactics_rng.uniform(-0.45, 0.45)
            lift = (height - ball.y) / travel + 4.905 * travel
            release(player, goal_x, tz, 28, min(8, lift))
            pending_pass = None
            statistics[player.team]['shots'] += 1
            return player.team

    _, space_ahead = dribble_space(player)
    if plan is not None:
        forward = plan.progress >= 4
        if (forward and (plan.progress >= 9 or space_ahead < 2.5 or pressure < 3)
                or not forward and (pressure < 3.4 or attack_style == 'support')):
            launch_pass(player, plan)
    return None


def contact_ball(shot_team):
    global carrier, last_touch, pending_pass, touch_lock, decision_delay
    global cross_target
    if touch_lock is not None and distance(touch_lock, ball.x, ball.z) > 1.4:
        touch_lock = None
    eligible = []
    pace = math.hypot(ball.vx, ball.vz)
    for p in players[:-1]:
        if p is touch_lock:
            continue
        keeper = p.role == 'GK' and -p.atk * ball.x >= HL - 16.5 and abs(ball.z) <= 20.16
        blocking = shot_team == 1 - p.team
        reach = 1.02 if keeper else (0.57 if blocking else 0.62)
        height = 2.1 if keeper else (1.25 if blocking else 0.85)
        if distance(p, ball.x, ball.z) <= reach and ball.y <= height:
            eligible.append((p, keeper))
    if not eligible:
        return shot_team
    p, keeper = min(eligible, key=lambda candidate: distance(candidate[0], ball.x, ball.z))
    previous_touch = last_touch
    last_touch = p
    controls_ball = keeper or pace <= 16 or (pending_pass is not None and p is pending_pass[1])
    cross_received = False
    if pending_pass is not None:
        passer, _ = pending_pass
        if p.team == passer.team and p is not passer and controls_ball:
            statistics[p.team]['completed_passes'] += 1
            if cross_target is not None:
                statistics[p.team]['completed_crosses'] += 1
                cross_received = True
        pending_pass = None
        cross_target = None
    if not keeper and shot_team == 1 - p.team:
        statistics[p.team]['blocks'] += 1
    elif not keeper and controls_ball and previous_touch is not None and previous_touch.team != p.team:
        statistics[p.team]['interceptions'] += 1
    save_animation = None
    if keeper and shot_team == 1 - p.team and shot_on_target(p):
        statistics[p.team]['saves'] += 1
        statistics[shot_team]['shots_on_target'] += 1
        heading = math.radians(p.rotation_y)
        lateral = (ball.x - p.x) * math.cos(heading) - (ball.z - p.z) * math.sin(heading)
        if abs(lateral) > 0.53:
            save_animation = 'dive_left' if lateral < 0 else 'dive_right'
        else:
            save_animation = 'save_low' if ball.y < 0.72 else 'save'
        p.visual.play_animation(save_animation)
    if controls_ball:
        carrier = p
        decision_delay = ACTION_DURATIONS[save_animation] if save_animation else (0.10 if cross_received else 0.22)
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
    global phase, goal_timer, carrier, pending_pass, cross_target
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
            carrier = pending_pass = cross_target = None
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


def contest_possession(dt):
    global carrier, decision_delay, duel_player, duel_time
    if duel_time < 0:
        duel_time = min(0.0, duel_time + dt)
        return
    if carrier.role == 'GK':
        return
    challenger = min(teams[1 - carrier.team][1:], key=lambda p: distance(p, ball.x, ball.z))
    gap = distance(challenger, ball.x, ball.z)
    goal_side = carrier.atk * (challenger.x - carrier.x)
    if gap > 1.12 or goal_side < -0.4:
        duel_player, duel_time = None, 0.0
        return
    if challenger is not duel_player:
        duel_player, duel_time = challenger, 0.0
    duel_time += dt
    if duel_time < 0.13:
        return
    duel_time = 0.0
    chance = cl(0.43 + (0.8 - gap) * 0.5 + goal_side * 0.20, 0.20, 0.78)
    if tactics_rng.random() < chance:
        carrier = challenger
        statistics[challenger.team]['tackles'] += 1
        decision_delay = 0.26
        # Give the winner time to secure the ball before the opponent can challenge again.
        duel_player, duel_time = None, -0.3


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
    targets, positional_radii = tactical_targets(dt)
    for p in players:
        p.step(dt, targets[p], positional_radii.get(p, 0.08))

    if carrier is not None:
        # Keep the ball at the carrier's feet and let a nearby opponent win it.
        previous_x, previous_z = ball.x, ball.z
        angle = math.radians(carrier.rotation_y)
        ball.x = cl(carrier.x + 0.45 * math.sin(angle), -HL + ball.R, HL - ball.R)
        ball.z = cl(carrier.z + 0.45 * math.cos(angle), -HW + ball.R, HW - ball.R)
        ball.y = ball.R
        ball.roll(ball.x - previous_x, ball.z - previous_z)
        contest_possession(dt)
        decision_delay -= dt
        if decision_delay <= 0:
            active_shot = decide_action(carrier)
            decision_delay = 0.20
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
