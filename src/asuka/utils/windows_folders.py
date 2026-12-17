import ctypes
import os

from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# From shlobj.h
CSIDL_FLAG_CREATE = 0x8000
CSIDL = {'Documents': 0x05, 'Music': 0x0D, 'Videos': 0x0E, 'Desktop': 0x10, 'Pictures': 0x27}


# OneDrive and IT departments move these, so they don't come from the user folder
def find(csidl: int) -> str:
    path = ctypes.create_unicode_buffer(260)
    result = ctypes.windll.shell32.SHGetFolderPathW(None, csidl | CSIDL_FLAG_CREATE, None, 0, path)
    if result:
        logger.error(f'Failed to find the folder {csidl:#x}: error {result & 0xffffffff:#x}')
        raise OSError(f'Failed to find the folder {csidl:#x}')
    return path.value
