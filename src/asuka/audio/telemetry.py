import ctypes
import os
import sys

import moonshine_voice
import onnxruntime

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# Where these are in OrtApi, from onnxruntime_c_api.h
CREATE_ENV = 3
DISABLE_TELEMETRY = 6
LOG_ERRORS = 3


# Microsoft's builds report to it on Windows, and Moonshine brings one of its own
def turn_off() -> None:
    onnxruntime.disable_telemetry_events()
    if sys.platform != 'win32':
        return
    library = ctypes.WinDLL(os.path.join(os.path.dirname(moonshine_voice.__file__), 'onnxruntime.dll'))
    library.OrtGetApiBase.restype = ctypes.POINTER(ctypes.c_void_p)
    get_api = ctypes.WINFUNCTYPE(ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32)(library.OrtGetApiBase()[0])
    api = get_api(1)
    env = ctypes.c_void_p()
    create_env = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p)(api[CREATE_ENV])
    disable = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(api[DISABLE_TELEMETRY])
    if create_env(LOG_ERRORS, b'asuka', ctypes.byref(env)) or disable(env):
        logger.error("Failed to turn off the telemetry in Moonshine's ONNX Runtime")
