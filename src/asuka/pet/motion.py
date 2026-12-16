import math
import random
from typing import Dict, Tuple

from asuka.pet import mind

# Stiffness and damping, under 2 * sqrt(stiffness) it overshoots a little
SPRINGS = {'tilt': (60, 11), 'nod': (70, 12), 'turn': (60, 12), 'lean': (40, 8), 'eyes': (900, 60), 'joy': (400, 40),
           'brows': (160, 18), 'frown': (120, 20), 'worry': (120, 20), 'blush': (12, 7), 'gaze_x': (300, 30),
           'gaze_y': (300, 30), 'energy': (10, 6), 'hair': (38, 4.5), 'squash': (260, 14), 'swing': (45, 5)}
# Longer steps would blow the springs up after a slow frame
STEP = 1 / 120
GRAVITY = 5200.0
# Landing faster than this startles her, her own hops are slower
HARD_LANDING = 2200.0
# How loud her voice is when her mouth starts to open and is wide open
QUIET, LOUD = 0.02, 0.25
# In pixels of the drawing, like her hoodie starting at SHOULDERS
FACE_X = 515.0
FOREHEAD, SHOULDERS = 170.0, 400.0


class Motion:
    def __init__(self):
        self.mind = mind.Mind()
        self.voice = 0.0
        self.mouth = 0.0
        # How much of each closed mouth shows, so one fades into the next
        self.lips: Dict[str, float] = {'smile': 1.0, 'smirk': 0.0, 'pout': 0.0, 'wobble': 0.0}
        self.breath = 0.0
        # Above the taskbar, in pixels of the drawing
        self.height = 0.0
        self.held = False
        self.sideways = 0.0
        self.values: Dict[str, float] = dict.fromkeys(SPRINGS, 0.0)
        self.speeds: Dict[str, float] = dict.fromkeys(SPRINGS, 0.0)
        self._fall_speed = 0.0
        self._usual_loudness = 0.0
        self._stress_at = 0.0

    def update(self, state: str, mood: str, voice: float, music: bool) -> None:
        if state != self.mind.state:
            if self.mind.sleeping:
                self.hop(420)
            elif state == 'hearing':
                self.hop(260)
            self.mind.change_state(state)
        self.voice = voice
        if state == 'speaking':
            self.mind.feel(mood)
        self.mind.hear_music(music)

    def hop(self, speed: float) -> None:
        if not self.held and self.height == 0:
            self._fall_speed = speed

    def poke(self, x: float, y: float) -> None:
        mood = 'happy' if y < FOREHEAD else 'flustered' if y < SHOULDERS else 'annoyed'
        if self.mind.poked(mood):
            self.hop(480)
        # Away from the finger
        side = 1 if x < FACE_X else -1
        self.speeds['tilt'] += side * 45
        self.speeds['turn'] += side * 5

    def stroke(self, x: float, y: float) -> None:
        self.mind.stroked(x, y)
        self.speeds['hair'] += max(-40.0, min(40.0, x * 0.8))

    def advance(self, seconds: float) -> None:
        self.mind.picked_up = self.held or self.height > 150
        if self.held:
            self.mind.carried(self.sideways)
        self.mind.step(seconds)
        target = self.mind.pose()
        self.breath += seconds * (1.5 + 0.5 * self.values['energy'])
        loud = self._loudness()
        if self.mind.state == 'speaking':
            self._gesture(target, loud, seconds)
        target['squash'] -= 0.016 * self.mouth
        target['swing'] = max(-9.0, min(9.0, self.sideways * 0.008)) if self.held else 0.0
        mouth = max(loud, target.pop('open'))
        for shape, shown in self.lips.items():
            self.lips[shape] += ((shape == self.mind.mouth) - shown) * min(1.0, seconds * 16)
        steps = max(1, math.ceil(seconds / STEP))
        for _ in range(steps):
            self._step(target, mouth, seconds / steps)

    def _loudness(self) -> float:
        if self.mind.state != 'speaking':
            return 0.0
        loud = math.log(max(self.voice, 1e-6) / QUIET) / math.log(LOUD / QUIET)
        return max(0.0, min(1.0, loud))

    # People nod along when they talk and raise their brows at a stressed word
    def _gesture(self, target: Dict[str, float], loud: float, seconds: float) -> None:
        now = self.mind.time
        target['nod'] += 0.25 * self.mouth * math.sin(now * 5.3)
        target['tilt'] += 1.6 * math.sin(now * 1.7) + 1.5 * self.mouth
        if loud - self._usual_loudness > 0.4 and now > self._stress_at:
            self._stress_at = now + random.uniform(0.5, 1.8)
            self.speeds['nod'] += random.uniform(3, 7)
            self.speeds['brows'] += random.uniform(0, 12)
            self.speeds['tilt'] += random.uniform(-20, 20)
        self._usual_loudness += (loud - self._usual_loudness) * min(1.0, seconds * 4)

    def _step(self, target: Dict[str, float], mouth: float, dt: float) -> None:
        # Hair stays behind when her head or the whole window moves
        target['hair'] = (-0.16 * self.speeds['tilt'] - 5 * self.speeds['turn']
                          - max(-60.0, min(60.0, self.sideways * 0.05)))
        for name, value in target.items():
            stiffness, damping = SPRINGS[name]
            self.speeds[name] += ((value - self.values[name]) * stiffness - self.speeds[name] * damping) * dt
            self.values[name] += self.speeds[name] * dt
        # Opens faster than it closes
        self.mouth += (mouth - self.mouth) * min(1.0, dt * (38 if mouth > self.mouth else 20))
        self._fall(dt)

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
            self.mind.landed(-self._fall_speed > HARD_LANDING)
            self.height = self._fall_speed = 0.0

    # In quickly, out slowly
    @property
    def chest(self) -> float:
        return math.sin(self.breath + 0.5 * math.sin(self.breath))

    # How far down and how turned it is, side is 1 for the left one
    def brow(self, side: int) -> Tuple[float, float]:
        values = self.values
        lift = values['frown'] * 4 - values['brows'] * 7 + (1 - min(1.0, values['eyes'])) * 3
        # A frown pulls the inner ends down, a worried look pulls them up
        return lift, side * (values['frown'] * 13 - values['worry'] * 11)
