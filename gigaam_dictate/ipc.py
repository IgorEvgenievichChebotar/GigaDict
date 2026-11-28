"""Локальный IPC: управление запущенным экземпляром (--toggle, --start, ...)."""
from __future__ import annotations

import getpass
import os
import sys
import tempfile
import threading
from multiprocessing.connection import Client, Listener
from pathlib import Path


def _family() -> str:
    return "AF_PIPE" if sys.platform.startswith("win") else "AF_UNIX"


def _address() -> str:
    if sys.platform.startswith("win"):
        try:
            user = getpass.getuser()
        except Exception:
            user = "user"
        return rf"\\.\pipe\gigadict-{user}"
    runtime = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return str(Path(runtime) / "gigadict.sock")


def _key(base: Path, create: bool):
    path = base / "ipc.key"
    try:
        if path.exists():
            return path.read_bytes()
        if not create:
            return None
        key = os.urandom(24)
        path.write_bytes(key)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return key
    except OSError:
        return None


def send(base: Path, command: str, timeout: float = 2.0):
    """Отправить команду запущенному экземпляру. None — экземпляр не найден."""
    key = _key(base, create=False)
    if key is None:
        return None
    conn = None
    try:
        conn = Client(_address(), family=_family(), authkey=key)
        conn.send(command)
        if conn.poll(timeout):
            return conn.recv()
        return None
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


class IpcServer:
    def __init__(self, base: Path, handler):
        self.handler = handler
        self._addr = _address()
        self._family = _family()
        key = _key(base, create=True)
        if sys.platform != "win32" and os.path.exists(self._addr) and send(base, "ping") is None:
            try:
                os.unlink(self._addr)
            except OSError:
                pass
        self._listener = Listener(self._addr, family=self._family, authkey=key)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._stopping = False

    def start(self) -> None:
        self._thread.start()

    def _loop(self) -> None:
        while not self._stopping:
            try:
                conn = self._listener.accept()
            except Exception:
                break
            try:
                command = conn.recv()
                reply = self.handler(command) or "ok"
                conn.send(reply)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass

    def stop(self) -> None:
        self._stopping = True
        try:
            self._listener.close()
        except Exception:
            pass
        if sys.platform != "win32":
            try:
                os.unlink(self._addr)
            except OSError:
                pass
