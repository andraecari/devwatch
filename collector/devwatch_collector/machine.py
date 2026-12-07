from __future__ import annotations

import platform
import socket

from . import __version__


def info() -> dict:
    system = platform.system()
    if system == "Darwin":
        os_version = "macOS " + platform.mac_ver()[0]
    elif system == "Linux":
        os_version = _linux_pretty_name() or platform.release()
    elif system == "Windows":
        os_version = "Windows " + platform.release() + " (" + platform.version() + ")"
    else:
        os_version = platform.release()
    return {
        "hostname": socket.gethostname(),
        "os": system,
        "os_version": os_version,
        "collector_version": __version__,
    }


def default_name() -> str:
    return socket.gethostname().split(".")[0].lower()


def _linux_pretty_name() -> str | None:
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return None
