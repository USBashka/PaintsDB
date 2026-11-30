"""Per-user preferences and discovery of running desktop instances."""
import json
import logging
import os
import secrets
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

THEMES = ("system", "light", "dark")


def write_json(path, values):
    stream = tempfile.NamedTemporaryFile("w", dir=path.parent, suffix=".tmp", delete=False, encoding="utf-8")
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(values, stream, ensure_ascii=False)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class Settings:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "settings.json"
        self._lock = threading.Lock()

    def read(self):
        try:
            values = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return {}
        except (UnicodeError, ValueError):
            logging.warning("Некорректный файл настроек PaintsDB")
            return {}
        return values if isinstance(values, dict) else {}

    @contextmanager
    def _edit(self):
        import msvcrt
        with self._lock, (self.directory / "settings.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                values = self.read()
                yield values
                write_json(self.path, values)
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

    def token(self):
        with self._edit() as values:
            if not isinstance(values.get("mcp_token"), str) or not values["mcp_token"]:
                values["mcp_token"] = secrets.token_urlsafe(32)
            return values["mcp_token"]

    def remember_database(self, path):
        with self._edit() as values:
            values["last_database"] = str(path)

    def set_theme(self, theme):
        if theme not in THEMES:
            raise ValueError("Неизвестная тема оформления")
        with self._edit() as values:
            values["theme"] = theme

    @property
    def theme(self):
        value = self.read().get("theme")
        return value if value in THEMES else "system"

    @contextmanager
    def advertise(self, server):
        directory = self.directory / "instances"
        directory.mkdir(exist_ok=True)
        path = directory / f"{os.getpid()}.json"
        write_json(path, {"port": server.port, "token": server.token})
        try:
            yield
        finally:
            path.unlink(missing_ok=True)
