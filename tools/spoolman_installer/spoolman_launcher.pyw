"""Starts Spoolman (https://github.com/Donkie/Spoolman, MIT) without a window, for the Kobra 4 Spoolman installer.

Layout made by build.ps1: python\ (embeddable Python, Spoolman.exe = its pythonw.exe, libraries in Lib\site-packages)
and app\ (the Spoolman release). Data and the log go to %LOCALAPPDATA%\Spoolman. Port 7912, or the first argument.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "app")
PYTHON = os.path.join(HERE, "python", "python.exe")
DATA = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Spoolman")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 7912

os.makedirs(DATA, exist_ok=True)
os.environ.setdefault("SPOOLMAN_DIR_DATA", os.path.join(DATA, "data"))
os.environ["SPOOLMAN_HOST"] = "0.0.0.0"
os.environ["SPOOLMAN_PORT"] = str(PORT)
os.environ.setdefault("TZ", "Europe/Madrid")
os.chdir(APP)
if APP not in sys.path:
    sys.path.insert(0, APP)

log = open(os.path.join(DATA, "spoolman.log"), "a", encoding="utf-8", buffering=1)
sys.stdout = sys.stderr = log

# Spoolman runs `alembic upgrade head` as a separate program. The embeddable Python has no alembic.exe, so run it
# as a module of the console python.exe, hidden.
_run = subprocess.run


def run(args, *a, **kw):
    if isinstance(args, (list, tuple)) and args and args[0] == "alembic":
        args = [PYTHON, "-m", "alembic", *args[1:]]
        kw.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        kw.setdefault("stdout", log)
        kw.setdefault("stderr", log)
    return _run(args, *a, **kw)


subprocess.run = run

import uvicorn  # noqa: E402

uvicorn.run("spoolman.main:app", host="0.0.0.0", port=PORT)
