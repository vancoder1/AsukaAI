import math
import random
import time
from typing import Dict, List, Tuple

Pose = Dict[str, float]
Point = Tuple[float, float]

# How she holds herself, a mood, a state or something she does changes some of it
CALM = {'tilt': 0.0, 'nod': 0.0, 'turn': 0.0, 'lean': 0.0, 'eyes': 1.0, 'joy': 0.0, 'brows': 0.0, 'frown': 0.0,
        'worry': 0.0, 'blush': 0.0, 'gaze_x': 0.0, 'gaze_y': 0.0, 'energy': 1.0, 'squash': 0.0, 'open': 0.0}
MOODS = {
    'neutral': {},
    'happy': {'brows': 0.8, 'joy': 1.0, 'blush': 0.35, 'tilt': 2.0, 'energy': 1.6},
    'teasing': {'brows': 0.3, 'eyes': 0.68, 'tilt': -4.0, 'turn': 0.4, 'nod': -0.2},
    'soft': {'worry': 1.0, 'eyes': 0.82, 'tilt': 3.5, 'nod': 0.3, 'blush': 0.2, 'energy': 0.6},
    'annoyed': {'frown': 1.0, 'brows': -0.5, 'eyes': 0.72, 'turn': -0.7, 'gaze_x': 0.5},
    'flustered': {'worry': 0.6, 'brows': 0.6, 'blush': 1.0, 'turn': -0.5, 'nod': 0.5, 'gaze_x': -0.9, 'gaze_y': 0.4,
                  'energy': 1.5},
}
MOUTHS = {'neutral': 'smile', 'happy': 'smile', 'teasing': 'smirk', 'soft': 'smile', 'annoyed': 'pout',
          'flustered': 'wobble'}
STATES = {
    'listening': {},
    'hearing': {'brows': 0.5, 'tilt': 5.0, 'nod': 0.1, 'lean': 1.2},
    'thinking': {'brows': 0.3, 'tilt': -4.0, 'turn': 0.6, 'nod': -0.7, 'gaze_x': 0.8, 'gaze_y': -0.9},
    'speaking': {},
    'asleep': {'eyes': 0.0, 'tilt': 6.0, 'nod': 1.0, 'energy': 0.45},
    'muted': {'eyes': 0.85},
}
PICKED_UP = {'eyes': 1.12, 'brows': 1.2, 'open': 0.35}
# Small things she does, each one is a few poses with the seconds she stays in them
ACTS = {
    'nod': [(0.16, {'nod': 0.9}), (0.2, {'nod': -0.2})],
    'perk': [(0.9, {'brows': 0.9, 'eyes': 1.08, 'nod': -0.2})],
    'stretch': [(0.4, {'squash': 0.02, 'eyes': 0.6}),
                (1.6, {'squash': -0.03, 'nod': -1.0, 'eyes': 0.0, 'tilt': 5.0, 'lean': 1.5, 'brows': 0.6}),
                (0.5, {'squash': 0.008, 'eyes': 0.8})],
    'yawn': [(0.5, {'eyes': 0.6, 'nod': -0.3}),
             (1.7, {'eyes': 0.0, 'nod': -0.9, 'open': 0.85, 'tilt': 3.0, 'worry': 0.7, 'squash': -0.012}),
             (0.8, {'eyes': 0.5, 'nod': 0.3})],
    'look_around': [(1.3, {'gaze_x': -1.0, 'turn': -0.6, 'tilt': -2.0}),
                    (1.5, {'gaze_x': 1.0, 'turn': 0.6, 'tilt': 2.0, 'brows': 0.4})],
    'shake': [(0.14, {'tilt': 7.0, 'turn': 0.5, 'eyes': 0.0}), (0.14, {'tilt': -7.0, 'turn': -0.5, 'eyes': 0.0}),
              (0.14, {'tilt': 6.0, 'turn': 0.4, 'eyes': 0.0}), (0.14, {'tilt': -4.0, 'turn': -0.3, 'eyes': 0.0})],
    'sigh': [(0.9, {'squash': -0.012, 'nod': -0.3, 'brows': 0.3}),
             (1.4, {'squash': 0.012, 'nod': 0.6, 'eyes': 0.6, 'worry': 0.4})],
    'hum': [(0.8, {'tilt': 4.0, 'joy': 1.0}), (0.8, {'tilt': -4.0, 'joy': 1.0}), (0.8, {'tilt': 4.0, 'joy': 1.0}),
            (0.8, {'tilt': -3.0, 'joy': 1.0})],
    'peek': [(2.2, {'tilt': 7.0, 'lean': 2.0, 'nod': 0.3, 'brows': 0.7})],
    'nod_off': [(1.8, {'eyes': 0.35, 'nod': 0.6}), (1.6, {'eyes': 0.0, 'nod': 1.3, 'tilt': 4.0}),
                (0.6, {'eyes': 1.12, 'nod': -0.4, 'brows': 1.0})],
    'wake': [(0.5, {'eyes': 0.35, 'nod': 0.3}), (0.14, {'eyes': 0.0}), (0.5, {'eyes': 0.7}), (0.14, {'eyes': 0.0})],
}
# What she picks from when nobody needs her, the second one is for late at night
IDLE = {'look_around': 4, 'peek': 3, 'stretch': 2, 'hum': 2, 'sigh': 1, 'shake': 1, 'yawn': 1}
LATE = {**IDLE, 'yawn': 6, 'nod_off': 5, 'hum': 0}
# Seconds between two of them, and between nods while she hears you out
IDLE_GAP, NOD_GAP = (12, 40), (1.8, 4.5)
# Seconds a mood stays on her face after she's done talking, then it slowly wears off
MOOD_FADES, AFTERGLOW = 6.0, 25.0
# Seconds from the first yawn until she's asleep
DROWSY = 7.0
# Pokes in a row before she has enough
PATIENCE = 3
# The cursor is close to her face under this
NEAR = 0.45


def _mix(pose: Pose, changes: Pose, amount: float = 1.0) -> None:
    for name, value in changes.items():
        if name in ('eyes', 'energy'):
            pose[name] *= 1 + (value - 1) * amount
        else:
            pose[name] += value * amount


def _mirrored(changes: Pose, side: int) -> Pose:
    return {name: value * side if name in ('tilt', 'turn', 'lean', 'gaze_x') else value
            for name, value in changes.items()}


# Decides what she looks at, feels and does on her own, Motion moves her body there
class Mind:
    def __init__(self):
        self.time = 0.0
        self.state = 'asleep'
        self.mood = 'neutral'
        self.music = False
        self.picked_up = False
        # Where things are from her eyes, from -1 to 1, the middle is you
        self.cursor: Point = (0.0, 0.0)
        self.window: Point = (0.0, 0.0)
        self.look: Point = (0.0, 0.0)
        self.watching = False
        self._side = 1
        self._mood_until = 0.0
        self._reacts_until = 0.0
        self._petted_until = 0.0
        self._dizzy_until = 0.0
        self._asleep_at = 0.0
        # These wear off with time
        self._pokes = self._strokes = self._shakes = self._curiosity = 0.0
        self._stroke: Point = (0.0, 0.0)
        self._pulled = 0.0
        self._last_cursor: Point = (0.0, 0.0)
        self._tired_at = self._curious_at = 0.0
        self._look_at = self._notice_at = 0.0
        self._act: List[Tuple[float, Pose]] = []
        self._act_at = random.uniform(*IDLE_GAP)
        self._blink_at = 2.0
        self._blinks = 0
        self._stance: Pose = {}
        self._posture: Pose = {'tilt': 0.0, 'lean': 0.0, 'turn': 0.0}
        self._shift_at = 0.0
        self._groove = 0.0
        self._grooving = False
        self._groove_until = 0.0

    @property
    def sleeping(self) -> bool:
        return self.state == 'asleep' and self.time >= self._asleep_at

    @property
    def reacting(self) -> bool:
        return self.time < self._reacts_until

    # Moving enough to be worth more frames
    @property
    def lively(self) -> bool:
        return bool(self._act) or self.reacting or self.watching or self.state in ('hearing', 'thinking', 'speaking')

    @property
    def _free(self) -> bool:
        return self.state in ('listening', 'muted') and not (self.reacting or self.picked_up)

    def change_state(self, state: str) -> None:
        was_sleeping = self.sleeping
        self.state = state
        self._side = random.choice((-1, 1))
        self._look_at = self.time
        self._act_at = self.time + random.uniform(*(NOD_GAP if state == 'hearing' else IDLE_GAP))
        self._act.clear()
        if state == 'asleep':
            self._asleep_at = self.time + DROWSY
            self.do('yawn')
        elif was_sleeping:
            self.do('wake')
            if state == 'listening':
                self.do('stretch')

    def feel(self, mood: str) -> None:
        self.mood = mood
        self._mood_until = self.time + MOOD_FADES

    def hear_music(self, music: bool) -> None:
        if music and not self.music:
            self._grooving = True
            self._groove_until = self.time + random.uniform(20, 60)
            if self._free:
                self.do('perk')
        self.music = music

    def do(self, name: str) -> None:
        side = random.choice((-1, 1))
        pace = random.uniform(0.85, 1.2)
        ends = self._act[-1][0] if self._act else self.time
        for seconds, changes in ACTS[name]:
            ends += seconds * pace
            self._act.append((ends, _mirrored(changes, side)))

    def _react(self, mood: str, seconds: float) -> None:
        self._act.clear()
        self.mood = mood
        self._mood_until = self._reacts_until = self.time + seconds

    # False when she has had enough of it
    def poked(self, mood: str) -> bool:
        self._pokes += 1
        if self._pokes > PATIENCE:
            self._react('annoyed', min(12.0, 2 * self._pokes))
            return False
        self._react(mood, 1.4)
        return True

    # Back and forth over her hair, passing by doesn't count
    def stroked(self, x: float, y: float) -> None:
        if x * self._stroke[0] + y * self._stroke[1] < 0:
            self._strokes = min(4.0, self._strokes + 1)
        self._stroke = x, y
        if self._strokes > 2:
            self._react('happy', 1.2)
            self._petted_until = self._reacts_until
            self._pokes = 0.0

    def carried(self, sideways: float) -> None:
        if abs(sideways) < 800:
            return
        if sideways * self._pulled < 0:
            self._shakes += 1
        self._pulled = sideways
        if self._shakes > 3:
            self._dizzy_until = self.time + 3

    def landed(self, hard: bool) -> None:
        if self.time < self._dizzy_until:
            self._dizzy_until = self.time + 2.5
            self._react('flustered', 2.5)
        elif hard:
            self._react('flustered', 1.2)

    # Another window came to the front
    def noticed(self) -> None:
        if not self._free or self._act or self.time < self._notice_at:
            return
        self._notice_at = self.time + random.uniform(15, 40)
        self.watching = False
        self.look = self.window
        self._look_at = self._curious_at = self.time + random.uniform(1.2, 2.2)
        self.do('perk')

    def step(self, seconds: float) -> None:
        self.time += seconds
        self._pokes = max(0.0, self._pokes - seconds / 5)
        self._strokes = max(0.0, self._strokes - seconds)
        self._shakes = max(0.0, self._shakes - seconds)
        while self._act and self._act[0][0] <= self.time:
            self._act.pop(0)
        self._blink()
        self._watch_cursor(seconds)
        if self.watching:
            self.look = self.cursor
        elif self.time >= self._look_at:
            self._look_somewhere()
        self._fidget()
        self._shift(seconds)
        self._move_to_music(seconds)

    def _blink(self) -> None:
        if self.time >= self._blink_at and not self._blinks:
            self._blinks = 2 if random.random() < 0.18 else 1
        elif self._blinks and self.time >= self._blink_at + 0.11:
            self._blinks -= 1
            self._blink_at = self.time + (0.13 if self._blinks else random.uniform(1.8, 5.5))

    # Fast or close by catches her eye, after a while she's had enough of it
    def _watch_cursor(self, seconds: float) -> None:
        moved = math.dist(self.cursor, self._last_cursor)
        self._last_cursor = self.cursor
        near = math.hypot(*self.cursor) < NEAR
        self._curiosity = min(1.0, self._curiosity * math.exp(-0.7 * seconds) + moved * (2.0 if near else 0.7))
        if not self._free:
            self.watching = False
        elif self.watching:
            if self._curiosity < 0.1 or (self.time > self._tired_at and not near):
                self.watching = False
                self._curious_at = self.time + random.uniform(4, 12)
        elif self._curiosity > 0.4 and (near or self.time > self._curious_at):
            self.watching = True
            self._tired_at = self.time + random.uniform(3, 8)

    def _look_somewhere(self) -> None:
        self._look_at = self.time + random.uniform(0.8, 4.0)
        roll = random.random()
        x, y = 0.0, 0.0
        if self.state == 'speaking' and roll < 0.25 or self._free and roll < 0.3:
            x, y = random.uniform(-0.9, 0.9), random.uniform(-0.4, 0.5)
        elif self._free and roll < 0.6:
            x, y = self.window
        # People blink when their eyes jump, and never hold them perfectly still
        if math.dist((x, y), self.look) > 0.6 and not self._blinks:
            self._blink_at = self.time
        self.look = x + random.uniform(-0.07, 0.07), y + random.uniform(-0.05, 0.05)

    def _fidget(self) -> None:
        if self.time < self._act_at:
            return
        self._act_at = self.time + random.uniform(*(NOD_GAP if self.state == 'hearing' else IDLE_GAP))
        if self._act:
            return
        if self.state == 'hearing':
            self.do('nod')
        elif self._free:
            hour = time.localtime().tm_hour
            acts = LATE if hour >= 23 or hour < 5 else IDLE
            self.do(random.choices(list(acts), list(acts.values()))[0])

    # Nobody stands the same way for long
    def _shift(self, seconds: float) -> None:
        if self.time >= self._shift_at:
            self._shift_at = self.time + random.uniform(5, 14)
            self._stance = {'tilt': random.uniform(-3, 3), 'lean': random.uniform(-0.8, 0.8),
                            'turn': random.uniform(-0.2, 0.2)}
        for name, value in self._stance.items():
            self._posture[name] += (value - self._posture[name]) * min(1.0, seconds * 1.2)

    def _move_to_music(self, seconds: float) -> None:
        if self.time >= self._groove_until:
            self._grooving = not self._grooving
            self._groove_until = self.time + random.uniform(20, 60)
        wanted = self.music and self._grooving and self._free
        self._groove += (wanted - self._groove) * min(1.0, seconds * 1.5)

    def _feeling(self) -> Tuple[str, float]:
        if self.time < self._mood_until:
            return self.mood, 1.0
        return self.mood, 0.6 * math.exp((self._mood_until - self.time) / AFTERGLOW)

    @property
    def mouth(self) -> str:
        mood, strength = self._feeling()
        return MOUTHS[mood] if strength > 0.3 and (self.state != 'asleep' or self.reacting) else 'smile'

    def pose(self) -> Pose:
        pose = dict(CALM)
        if self.state != 'asleep' or self.reacting:
            mood, strength = self._feeling()
            _mix(pose, MOODS[mood], strength)
            # Laughing eyes all the time look like a mask, so they come and go
            pose['joy'] = float(pose['joy'] > 0.9 and math.sin(self.time * 0.9) > -0.2)
        awake = max(0.0, min(1.0, (self._asleep_at - self.time) / DROWSY)) if self.state == 'asleep' else 1.0
        _mix(pose, _mirrored(STATES[self.state], self._side), 1 - awake if self.state == 'asleep' else 1.0)
        if self._act:
            _mix(pose, self._act[0][1])
        if self.picked_up:
            _mix(pose, PICKED_UP)
            pose['joy'] = 0.0
        if self.time < self._petted_until:
            # Leans into your hand
            _mix(pose, {'tilt': 7 * self.cursor[0], 'nod': 0.3, 'blush': 0.4})
            pose['joy'] = 1.0
        if self.time < self._dizzy_until:
            _mix(pose, {'gaze_x': math.cos(self.time * 9), 'gaze_y': math.sin(self.time * 9),
                        'tilt': 5 * math.sin(self.time * 4)})
        else:
            x, y = self.look
            _mix(pose, {'gaze_x': x, 'gaze_y': y, 'turn': x * 0.55, 'nod': y * 0.4}, awake)
        beat = self.time * 5.6
        _mix(pose, self._posture, awake)
        _mix(pose, {'tilt': 3.5 * math.sin(beat), 'nod': -0.35 * math.cos(2 * beat)}, self._groove)
        pose['gaze_x'] = max(-1.3, min(1.3, pose['gaze_x']))
        pose['gaze_y'] = max(-1.3, min(1.3, pose['gaze_y']))
        if self._blinks and self.time >= self._blink_at:
            pose['eyes'] = 0.0
        return pose
