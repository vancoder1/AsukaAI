import ctypes
from ctypes import wintypes

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# From processthreadsapi.h
PROCESS_POWER_THROTTLING = 4
THROTTLING_VERSION = 1
THROTTLE_EXECUTION_SPEED = 0x1


class ThrottlingState(ctypes.Structure):
    _fields_ = [('version', wintypes.ULONG), ('control_mask', wintypes.ULONG), ('state_mask', wintypes.ULONG)]


def stop_throttling() -> None:
    # Windows puts a window in the background on the slow cores, her voice gets 3x slower
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    state = ThrottlingState(THROTTLING_VERSION, THROTTLE_EXECUTION_SPEED, 0)
    if not kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), PROCESS_POWER_THROTTLING,
                                          ctypes.byref(state), ctypes.sizeof(state)):
        logger.error(f'Failed to turn off power throttling: error {ctypes.get_last_error()}')
