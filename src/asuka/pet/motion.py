import math
import random
from typing import Dict, Optional, Tuple

# How she holds herself when nothing else is going on, a mood or a state changes some of it
CALM = {'tilt': 0.0, 'nod': 0.0, 'turn': 0.0, 'lean': 0.0, 'eyes': 1.0, 'joy': 0.0, 'brows': 0.0, 'frown': 0.0,
        'worry': 0.0, 'blush': 0.0, 'gaze_x': 0.0, 'gaze_y': 0.0, 'energy': 1.0}
MOODS = {
    'neutral': {'mouth': 'smile'},
    'happy': {'mouth': 'smile', 'brows': 0.8, 'joy': 1.0, 'blush': 0.35, 'tilt': 2.0, 'energy': 1.6},
    'teasing': {'mouth': 'smirk', 'brows': 0.3, 'eyes': 0.68, 'tilt': -4.0, 'turn': 0.4, 'nod': -0.2},
    'soft': {'mouth': 'smile', 'worry': 1.0, 'eyes': 0.82, 'tilt': 3.5, 'nod': 0.3, 'blush': 0.2, 'energy': 0.6},
    'annoyed': {'mouth': 'pout', 'frown': 1.0, 'brows': -0.5, 'eyes': 0.72, 'turn': -0.7, 'gaze_x': 0.5},
    'flustered': {'mouth': 'wobble', 'worry': 0.6, 'brows': 0.6, 'blush': 1.0, 'turn': -0.5, 'nod': 0.5,
                  'gaze_x': -0.9, 'gaze_y': 0.4, 'energy': 1.5},
}
STATES = {
    'listening': {},
    'hearing': {'brows': 0.5, 'tilt': 5.0, 'nod': 0.1, 'lean': 1.2},
    'thinking': {'brows': 0.3, 'tilt': -4.0, 'turn': 0.6, 'nod': -0.7, 'gaze_x': 0.8, 'gaze_y': -0.9},
    'speaking': {},
    'asleep': {'eyes': 0.0, 'tilt': 6.0, 'nod': 1.0, 'energy': 0.45},
    'muted': {'eyes': 0.85},
}
# Seconds a mood stays on her face after she's done talking
MOOD_FADES = 6.0
# Seconds she stays flustered after a poke
POKED = 1.4
# Stiffness and damping, with less damping than 2 * sqrt(stiffness) it overshoots a little
SPRINGS = {'tilt': (60, 11), 'nod': (70, 12), 'turn': (60, 12), 'lean': (40, 8), 'eyes': (900, 60), 'joy': (400, 40),
           'brows': (160, 18), 'frown': (120, 20), 'worry': (120, 20), 'blush': (12, 7), 'gaze_x': (300, 30),
           'gaze_y': (300, 30), 'energy': (10, 6), 'hair': (38, 4.5), 'squash': (260, 14), 'swing': (45, 5)}
# Longer steps would blow the springs up after a slow frame
STEP = 1 / 120
GRAVITY = 5200.0
# How loud her voice is when her mouth starts to open and when it's wide open
QUIET, LOUD = 0.02, 0.25


class Motion:
    def __init__(self):
        self.state = 'asleep'
        self.mood = 'neutral'
        self.voice = 0.0
        self.mouth = 0.0
        self.mouth_shape = 'smile'
        self.time = 0.0
        self.breath = 0.0
        # Above the taskbar, in pixels of the drawing
        self.height = 0.0
        self.held = False
        self.sideways = 0.0
        # From -1 to 1 as seen from her eyes, None once it rested for a while
        self.cursor: Optional[Tuple[float, float]] = None
        self.values: Dict[str, float] = dict.fromkeys(SPRINGS, 0.0)
        self.speeds: Dict[str, float] = dict.fromkeys(SPRINGS, 0.0)
        self._fall_speed = 0.0
        self._mood_until = 0.0
        self._poked_until = 0.0
        self._blink_at = 2.0
        self._blinks = 0
        self._glance_at = 3.0
        self._glance = (0.0, 0.0)

    def update(self, state: str, mood: str, voice: float) -> None:
        if state != self.state:
            self._change_state(state)
        self.voice = voice
        if state == 'speaking':
            self.mood = mood
            self._mood_until = self.time + MOOD_FADES

    def _change_state(self, state: str) -> None:
        if self.state == 'asleep':
            self.hop(420)
        elif state == 'hearing':
            self.hop(260)
        self.state = state

    def hop(self, speed: float) -> None:
        if not self.held and self.height == 0:
            self._fall_speed = speed

    def poke(self) -> None:
        self._poked_until = self.time + POKED
        self.hop(480)

    def _target(self) -> Dict[str, float]:
        mood = self.mood if self.time < self._mood_until and self.state != 'asleep' else 'neutral'
        if self.time < self._poked_until:
            mood = 'flustered'
        pose = {**CALM, **MOODS[mood]}
        self.mouth_shape = pose.pop('mouth')
        for name, value in STATES[self.state].items():
            pose[name] = pose[name] * value if name in ('eyes', 'energy') else pose[name] + value
        if self.held:
            pose.update(eyes=1.12, joy=0.0, brows=1.2)
        elif self.state == 'asleep':
            return pose
        # Laughing eyes all the time look like a mask, so they come and go
        pose['joy'] *= math.sin(self.time * 0.9) > -0.2
        look_x, look_y = self.cursor or self._glance
        pose['gaze_x'] += look_x
        pose['gaze_y'] += look_y
        pose['turn'] += look_x * 0.55
        pose['nod'] += look_y * 0.4
        if self._blinks and self.time >= self._blink_at:
            pose['eyes'] = 0.0
        return pose

    def advance(self, seconds: float) -> None:
        steps = max(1, math.ceil(seconds / STEP))
        for _ in range(steps):
            self._step(seconds / steps)

    def _step(self, dt: float) -> None:
        self.time += dt
        self._blink_and_glance()
        target = self._target()
        self.breath += dt * (1.5 + 0.5 * self.values['energy'])
        if self.state == 'speaking':
            # People nod along a little when they talk
            target['nod'] += 0.5 * self.mouth * math.sin(self.time * 5.3)
            target['tilt'] += 2.2 * math.sin(self.time * 1.7) + 1.5 * self.mouth
        else:
            target['tilt'] += 1.2 * math.sin(self.time * 0.6)
        target['squash'] = -0.016 * self.mouth
        target['swing'] = max(-9.0, min(9.0, self.sideways * 0.008)) if self.held else 0.0
        # Hair stays behind when her head or the whole window moves
        target['hair'] = (-0.16 * self.speeds['tilt'] - 5 * self.speeds['turn']
                          - max(-60.0, min(60.0, self.sideways * 0.05)))
        for name, value in target.items():
            stiffness, damping = SPRINGS[name]
            self.speeds[name] += ((value - self.values[name]) * stiffness - self.speeds[name] * damping) * dt
            self.values[name] += self.speeds[name] * dt
        self._move_mouth(dt)
        self._fall(dt)

    def _blink_and_glance(self) -> None:
        if self.time >= self._blink_at and not self._blinks:
            self._blinks = 2 if random.random() < 0.18 else 1
        elif self._blinks and self.time >= self._blink_at + 0.11:
            self._blinks -= 1
            self._blink_at = self.time + (0.13 if self._blinks else random.uniform(1.8, 5.5))
        if self.time >= self._glance_at:
            self._glance_at = self.time + random.uniform(1.2, 5.0)
            away = random.random() < 0.55
            self._glance = (random.uniform(-0.9, 0.9), random.uniform(-0.4, 0.5)) if away else (0.0, 0.0)

    def _move_mouth(self, dt: float) -> None:
        target = 0.0
        if self.held:
            target = 0.35
        elif self.state == 'speaking':
            loud = math.log(max(self.voice, 1e-6) / QUIET) / math.log(LOUD / QUIET)
            target = max(0.0, min(1.0, loud))
        # Opens faster than it closes
        self.mouth += (target - self.mouth) * min(1.0, dt * (38 if target > self.mouth else 20))

    def _fall(self, dt: float) -> None:
        if self.held:
            self._fall_speed = 0.0
            return
        if self.height == 0 and self._fall_speed <= 0:
            return
        self._fall_speed -= GRAVITY * dt
        self.height += self._fall_speed * dt
        if self.height <= 0:
            self.speeds['squash'] += min(2.6, -self._fall_speed * 0.0022)
            self.height = self._fall_speed = 0.0

    # How far down and how turned it is, side is 1 for the left one
    def brow(self, side: int) -> Tuple[float, float]:
        values = self.values
        lift = values['frown'] * 4 - values['brows'] * 7 + (1 - min(1.0, values['eyes'])) * 3
        # A frown pulls the inner ends down, a worried look pulls them up
        return lift, side * (values['frown'] * 13 - values['worry'] * 11)
