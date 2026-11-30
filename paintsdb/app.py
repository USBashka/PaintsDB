import argparse
import ctypes
import json
import logging
import os
import threading
from pathlib import Path

from .mcp_server import MCPServer
from .service import Service
from .settings import Settings
from .webview_host import capture_preview, create_window, require_webview2, start_window, wait_for_js


class Bridge:
    def __init__(self, service, server, settings, startup_error=None):
        self._service = service
        self._server = server
        self._settings = settings
        self._startup_error = startup_error
        self._window = None

    def request(self, operation, args=None, context=None):
        return self._service.dispatch(operation, args, context)

    def get_preferences(self):
        return {"theme": self._settings.theme, "startup_error": self._startup_error}

    def set_theme(self, theme):
        self._settings.set_theme(theme)
        return theme

    def set_titlebar_dark(self, dark):
        if self._window and self._window.native:
            handle = ctypes.c_void_p(self._window.native.Handle.ToInt64())
            enabled = ctypes.c_int(bool(dark))
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(enabled), ctypes.sizeof(enabled))

    def choose_file(self, purpose):
        import webview
        dialogs = {
            "open": (webview.FileDialog.OPEN, ("База PaintsDB (*.paintsdb;*.sqlite;*.db)", "Все файлы (*.*)"), ""),
            "create": (webview.FileDialog.SAVE, ("База PaintsDB (*.paintsdb)",), "Краски.paintsdb"),
            "backup": (webview.FileDialog.SAVE, ("База PaintsDB (*.paintsdb)",), "Краски-копия.paintsdb"),
            "import": (webview.FileDialog.OPEN, ("Книга Excel (*.xlsx)",), ""),
            "export": (webview.FileDialog.SAVE, ("Книга Excel (*.xlsx)",), "Компоненты.xlsx"),
        }
        if purpose not in dialogs:
            return None
        kind, filters, filename = dialogs[purpose]
        result = self._window.create_file_dialog(kind, allow_multiple=False, file_types=filters, save_filename=filename)
        if not result:
            return None
        path = result[0] if isinstance(result, (tuple, list)) else result
        if not Path(path).suffix:
            path += {"create": ".paintsdb", "backup": ".paintsdb", "export": ".xlsx"}.get(purpose, "")
        return path

    def mcp_settings(self):
        return {"url": self._server.url, "token": self._server.token}


def protect_unsaved_changes(window):
    approved = threading.Event()
    pending = threading.Lock()

    def decide():
        try:
            dirty = window.evaluate_js("Boolean(window.dirty)")
            if not dirty or window.create_confirmation_dialog("PaintsDB", "Закрыть приложение без сохранения изменений?"):
                approved.set()
                window.destroy()
        except Exception:
            logging.exception("Не удалось проверить несохранённые изменения")
        finally:
            pending.release()

    def closing():
        if approved.is_set():
            return True
        if pending.acquire(blocking=False):
            threading.Thread(target=decide, daemon=True).start()
        return False

    window.events.closing += closing


def smoke_check(window, destination):
    try:
        wait_for_js(window, "Boolean(window.appReady)", 25)
        result = window.evaluate_js("""({
            ready: window.appReady, title: document.title, body: document.body.innerText,
            theme: document.documentElement.dataset.theme, webview2: !!window.chrome?.webview,
            protocol: location.protocol, userAgent: navigator.userAgent, errors: window.uiErrors
        })""")
        capture_preview(window, destination.with_suffix(".png"))
    except Exception as exc:
        logging.exception("Ошибка проверки WebView2")
        result = {"ready": False, "errors": [str(exc)]}
    destination.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    window.destroy()
    return result.get("ready") and result.get("webview2") and not result.get("errors")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database")
    parser.add_argument("--data-dir")
    parser.add_argument("--smoke", type=Path, metavar="RESULT_JSON")
    args = parser.parse_args()
    base = Path(args.data_dir or os.environ.get("PAINTSDB_DATA_DIR")
                or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PaintsDB").resolve()
    settings = Settings(base)
    logging.basicConfig(filename=base / "paintsdb.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    try:
        require_webview2()
    except RuntimeError as error:
        if args.smoke:
            args.smoke.write_text(json.dumps({"ready": False, "errors": [str(error)]}, ensure_ascii=False), encoding="utf-8")
        else:
            ctypes.windll.user32.MessageBoxW(None, str(error), "PaintsDB", 0x10)
        raise SystemExit(1)

    service = Service(on_database_opened=settings.remember_database)
    server = MCPServer(service, token=settings.token())
    smoke_ok = False
    try:
        database = args.database or settings.read().get("last_database")
        opened = service.dispatch("open_database", {"path": database}) if database else None
        startup_error = opened["error"]["message"] if opened and not opened["ok"] else None
        bridge = Bridge(service, server, settings, startup_error)
        window = create_window(bridge)
        protect_unsaved_changes(window)

        def ready():
            nonlocal smoke_ok
            if args.smoke:
                smoke_ok = smoke_check(window, args.smoke)

        server.start()
        with settings.advertise(server):
            start_window(ready, base / f"webview-{os.getpid()}")
    finally:
        server.stop()
        service.close()
    if args.smoke and not smoke_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
