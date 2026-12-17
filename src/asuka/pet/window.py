import ctypes
import json
import math
import sys
import threading
import time
from ctypes import wintypes
from typing import Any, Optional, Tuple

import glfw
import moderngl

from asuka.pet import motion, painter

# From winuser.h
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
WS_EX_APPWINDOW = 0x40000
WS_EX_NOACTIVATE = 0x08000000
# A fullscreen app, a fullscreen game and a presentation, from shellapi.h
FULLSCREEN = {2, 3, 4}
# Frames a second, each one costs the graphics driver some work
FLYING_FPS, BUSY_FPS, CALM_FPS, ASLEEP_FPS = 60, 30, 20, 10
# Pixels the cursor can slip before a click turns into dragging
CLICK_SLOP = 5
# Pixels of the drawing away where she looks all the way to the side
FAR = 500
# Slower is just your hand shaking, in pixels of the drawing a second
STROKE = 90.0
# Hops this high still fit in the window, above that the whole window moves
HOP_ROOM = 100.0

user32 = ctypes.WinDLL('user32')
shell32 = ctypes.WinDLL('shell32')
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]


class PetWindow:
    def __init__(self, size: int, place_file: str):
        self.size = size
        self.place_file = place_file
        self.body = motion.Motion()
        self._message = ('asleep', 'neutral', 0.0, False)
        self._closed = threading.Event()
        # Where on the window she got grabbed and where the cursor was then
        self._grabbed: Optional[Tuple[float, float, int, int]] = None
        self._through = False
        self._hidden = False
        self._checked_at = 0.0
        self._placed: Optional[Tuple[int, int]] = None
        self._cursor = (0, 0)
        self._in_front: Optional[int] = None
        # The middle of her where she was put down last
        self._put = self._read_place()
        self.window = self._initialize_window()
        self.painter = painter.Painter(moderngl.create_context())

    def _initialize_window(self) -> Any:
        glfw.init()
        for hint, value in ((glfw.VISIBLE, False), (glfw.DECORATED, False), (glfw.RESIZABLE, False),
                            (glfw.FLOATING, True), (glfw.FOCUS_ON_SHOW, False), (glfw.TRANSPARENT_FRAMEBUFFER, True),
                            (glfw.CONTEXT_VERSION_MAJOR, 3), (glfw.CONTEXT_VERSION_MINOR, 3)):
            glfw.window_hint(hint, value)
        self._stand()
        window = glfw.create_window(self.width, self.height, 'Asuka', None, None)
        if not window:
            raise RuntimeError('Failed to open her window, it needs OpenGL 3.3')
        self._drawn_size = self.width, self.height
        self._hide_from_taskbar(glfw.get_win32_window(window))
        glfw.make_context_current(window)
        glfw.swap_interval(0)
        glfw.set_mouse_button_callback(window, self._on_button)
        return window

    # A click on her leaves the keyboard with the app you type in too
    def _hide_from_taskbar(self, handle: int) -> None:
        style = user32.GetWindowLongPtrW(handle, GWL_EXSTYLE)
        style = style & ~WS_EX_APPWINDOW | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        user32.SetWindowLongPtrW(handle, GWL_EXSTYLE, style)

    # Over the taskbar she isn't on any of them, so it's the closest
    def _closest_monitor(self, x: float, y: float) -> Any:
        def away(monitor: Any) -> float:
            left, top, width, height = glfw.get_monitor_workarea(monitor)
            return math.hypot(max(left - x, 0, x - left - width), max(top - y, 0, y - top - height))
        return min(glfw.get_monitors(), key=away)

    # Always from where she was put, so she goes back once an unplugged screen is there again
    def _stand(self) -> None:
        monitor = self._closest_monitor(*self._put)
        left, top, width, height = glfw.get_monitor_workarea(monitor)
        self.height = min(round(self.size * glfw.get_monitor_content_scale(monitor)[0]), height)
        self.width = round(self.height * painter.VIEW_WIDTH / painter.VIEW_HEIGHT)
        self.scale = self.height / painter.VIEW_HEIGHT
        self.x = max(left, min(self._put[0] - self.width / 2, left + width - self.width))
        self.floor = top + height - self.height
        self.y = self.floor

    def _read_place(self) -> Tuple[float, float]:
        try:
            with open(self.place_file, encoding='utf-8') as file:
                place = json.load(file)
            # Older versions only saved her left side
            return (place['x'], place['y']) if 'y' in place else (place['x'] + self.size / 2, 0)
        # Cut off when the computer went down in the middle of saving it
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            # The right corner of the main screen
            return math.inf, math.inf

    def _save_place(self) -> None:
        with open(self.place_file, 'w', encoding='utf-8') as file:
            json.dump({'x': round(self._put[0]), 'y': round(self._put[1])}, file)

    def _listen(self) -> None:
        for line in sys.stdin:
            state, mood, voice, sound = line.split()
            self._message = state, mood, float(voice), sound == 'music'
        # The pipe closes with her process, even when that one crashes
        self._closed.set()

    def _on_button(self, window: Any, button: int, action: int, mods: int) -> None:
        if button == glfw.MOUSE_BUTTON_RIGHT and action == glfw.PRESS:
            print('mic', flush=True)
        elif button == glfw.MOUSE_BUTTON_LEFT and action == glfw.PRESS:
            self._grabbed = self._cursor[0] - self.x, self._cursor[1] - self.y, *self._cursor
        elif button == glfw.MOUSE_BUTTON_LEFT and self._grabbed:
            self._grabbed = None
            if self.body.held:
                self._drop()
            else:
                self.body.poke(*self._on_drawing(*self._cursor))

    def _drop(self) -> None:
        feet = self.y + self.height
        self._put = self.x + self.width / 2, self.y + self.height / 2
        self._stand()
        self.body.height = max(0.0, (self.floor + self.height - feet) / self.scale + HOP_ROOM)
        self.body.held = False
        self._save_place()

    def _follow_cursor(self, seconds: float) -> None:
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        moved_x, moved_y = (point.x - self._cursor[0]) / self.scale, (point.y - self._cursor[1]) / self.scale
        self._cursor = point.x, point.y
        sideways = self._drag(seconds) if self._grabbed else 0.0
        self.body.sideways += (sideways - self.body.sideways) * min(1.0, seconds * 12)
        self.body.mind.cursor = self._from_her_eyes(point.x, point.y)
        if (not self._grabbed and math.hypot(moved_x, moved_y) > STROKE * seconds and self._over_her()
                and self._on_drawing(point.x, point.y)[1] < motion.SHOULDERS):
            self.body.stroke(moved_x, moved_y)

    def _from_her_eyes(self, x: float, y: float) -> Tuple[float, float]:
        x, y = self._on_drawing(x, y)
        return math.tanh((x - painter.FACE[0]) / FAR), math.tanh((y - painter.FACE[1]) / FAR)

    def _drag(self, seconds: float) -> float:
        grab_x, grab_y, start_x, start_y = self._grabbed
        x, y = self._cursor
        if not self.body.held:
            if math.hypot(x - start_x, y - start_y) < CLICK_SLOP:
                return 0.0
            self.body.held = True
            self.body.height = HOP_ROOM
        moved = x - grab_x - self.x
        self.x, self.y = x - grab_x, y - grab_y
        return moved / self.scale / seconds

    def _on_drawing(self, x: float, y: float) -> Tuple[float, float]:
        hop = min(self.body.height, HOP_ROOM)
        return (x - self.x) / self.scale + painter.VIEW_LEFT, (y - self.y) / self.scale + painter.VIEW_TOP + hop

    def _over_her(self) -> bool:
        x, y = self._on_drawing(*self._cursor)
        return (0 <= x < painter.ART and 0 <= y < painter.ART
                and self.painter.mask[int(y) * painter.MASK // painter.ART, int(x) * painter.MASK // painter.ART])

    # Clicks next to her go to whatever is behind
    def _let_clicks_through(self) -> None:
        through = not (self._over_her() or self._grabbed)
        if through != self._through:
            self._through = through
            glfw.set_window_attrib(self.window, glfw.MOUSE_PASSTHROUGH, through)

    def _check_screen(self) -> None:
        if time.perf_counter() - self._checked_at < 1:
            return
        self._checked_at = time.perf_counter()
        # The taskbar or the resolution can change while she stands there, and a screen that's off can leave none
        if glfw.get_monitors() and not self.body.held and not self.body.height:
            self._stand()
        self._look_at_window()
        state = ctypes.c_int()
        shell32.SHQueryUserNotificationState(ctypes.byref(state))
        # Asking that makes Windows take her for frozen, any message clears it
        glfw.post_empty_event()
        hidden = state.value in FULLSCREEN
        if hidden != self._hidden:
            self._hidden = hidden
            (glfw.hide_window if hidden else glfw.show_window)(self.window)

    # Only where it is, not what it is
    def _look_at_window(self) -> None:
        handle = user32.GetForegroundWindow()
        rect = wintypes.RECT()
        if not user32.GetWindowRect(handle, ctypes.byref(rect)):
            return
        self.body.mind.window = self._from_her_eyes((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2)
        if handle != self._in_front:
            self._in_front = handle
            self.body.mind.noticed()

    def _wait(self, last: float) -> None:
        if self._hidden:
            glfw.wait_events_timeout(1)
            return
        glfw.poll_events()
        # GLFW's own wait is only good to 16ms, that made her stutter
        time.sleep(max(0.0, last + 1 / self._fps() - time.perf_counter()))

    def _fps(self) -> int:
        if self._grabbed or self.body.height:
            return FLYING_FPS
        if self.body.mind.sleeping:
            return ASLEEP_FPS
        return BUSY_FPS if self.body.mind.lively else CALM_FPS

    def _draw(self) -> None:
        if not self.body.held:
            self.y = self.floor - max(0.0, self.body.height - HOP_ROOM) * self.scale
        size = self.width, self.height
        if size != self._drawn_size:
            glfw.set_window_size(self.window, *size)
            self.painter.context.viewport = 0, 0, *size
            self._drawn_size = size
        place = round(self.x), round(self.y)
        if place != self._placed:
            glfw.set_window_pos(self.window, *place)
            self._placed = place
        self.painter.draw(self.body)
        glfw.swap_buffers(self.window)

    def run(self) -> None:
        threading.Thread(target=self._listen, daemon=True).start()
        self._draw()
        glfw.show_window(self.window)
        last = time.perf_counter()
        while not self._closed.is_set():
            self._wait(last)
            now = time.perf_counter()
            seconds, last = min(now - last, 0.1), now
            self._check_screen()
            self.body.update(*self._message)
            if not self._hidden:
                self._follow_cursor(seconds)
                self._let_clicks_through()
                self.body.advance(seconds)
                self._draw()
        glfw.terminate()


if __name__ == '__main__':
    PetWindow(int(sys.argv[1]), sys.argv[2]).run()
