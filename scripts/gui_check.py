"""Exercise the production WebView2 host and the skill against a temporary demo."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpyxl import Workbook
from create_demo import create_demo
from paintsdb.app import Bridge, protect_unsaved_changes
from paintsdb.excel import HEADERS
from paintsdb.mcp_server import MCPServer
from paintsdb.service import Service
from paintsdb.settings import Settings
from paintsdb.webview_host import capture_preview, create_window, require_webview2, start_window, wait_for_js


def prepare_excel(path):
    book = Workbook()
    book.active.append(HEADERS)
    for row in [
        ("A", "Белая база", "2026-10", 1100, 1, 1000),
        ("D", "Вариант 1", "2026-10", 100, 1, 1000),
        ("D", "Вариант 2", "2026-10", 200, 1, 1000),
        ("E", "Без цены", "2026-10", None, 1, None),
        ("F", "", "2026-10", 100, 1, 1000),
    ]:
        book.active.append(row)
    book.save(path)


class TestBridge(Bridge):
    def choose_file(self, purpose):
        if purpose == "import":
            return str(self._settings.directory.parent / "input.xlsx")
        return super().choose_file(purpose)

    def checkpoint(self, name):
        if not name.replace("-", "").isalnum():
            raise ValueError(name)
        capture_preview(self._window, self._settings.directory.parent / (name + ".png"))
        return True

    def _call_skill(self, name, arguments):
        folder = self._settings.directory.parent
        argument_file = folder / "arguments.json"
        argument_file.write_text(json.dumps(arguments, ensure_ascii=False), encoding="utf-8")
        command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   str(ROOT / "skills/paintsdb-recipes/scripts/paintsdb.ps1"), name,
                   "-ArgumentsFile", str(argument_file)]
        env = {**os.environ, "LOCALAPPDATA": str(folder), "PAINTSDB_DATA_DIR": ""}
        proc = subprocess.run(command, capture_output=True, encoding="utf-8", env=env, timeout=25)
        if proc.returncode:
            raise RuntimeError(proc.stderr or proc.stdout)
        return json.loads(proc.stdout)["data"]

    def simulate_mcp_edit(self, identity):
        context = self._call_skill("paints_status", {})["context"]
        recipe = self._call_skill("paints_get_recipe", {"id": identity, "context": context})
        return self._call_skill("paints_save_recipe", {
            "id": identity, "context": context, "revision": recipe["revision"],
            "name": "Изменено через MCP", "color_code": recipe["color_code"],
            "manufactured_on": recipe["manufactured_on"], "lines": recipe["lines"],
        })

    def switch_database(self):
        context = self._call_skill("paints_status", {})["context"]
        path = self._settings.directory.parent / "Новая.paintsdb"
        return self._call_skill("paints_create_database", {"path": str(path), "context": context})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--height", type=int, default=850)
    options = parser.parse_args()
    require_webview2()
    (ROOT / ".qa").mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="gui-", dir=ROOT / ".qa"))
    settings = Settings(folder / "PaintsDB")
    create_demo(folder / "demo.paintsdb")
    prepare_excel(folder / "input.xlsx")
    service = Service(on_database_opened=settings.remember_database)
    opened = service.dispatch("open_database", {"path": str(folder / "demo.paintsdb")})
    assert opened["ok"], opened
    server = MCPServer(service, port=0, token=settings.token()).start()
    result = {"ok": False, "error": "Окно закрылось до завершения проверки"}

    try:
        bridge = TestBridge(service, server, settings)
        window = create_window(bridge, title="PaintsDB — проверка", height=options.height)
        protect_unsaved_changes(window)

        def check():
            nonlocal result
            try:
                wait_for_js(window, "Boolean(window.appReady)", 30)
                window.run_js((ROOT / "tests/gui_scenario.js").read_text(encoding="utf-8"))
                wait_for_js(window, "Boolean(window.qaResult)", 100)
                result = window.evaluate_js("window.qaResult")
            except Exception as exc:
                result = {"ok": False, "error": str(exc)}
            finally:
                window.evaluate_js("window.dirty = false")
                window.destroy()

        with settings.advertise(server):
            start_window(check, folder / "webview")
    finally:
        server.stop()
        service.close()
        report = json.dumps(result, ensure_ascii=False, indent=2)
        (folder / "result.json").write_text(report, encoding="utf-8")
        print(folder)
        print(report)
    return 0 if result.get("ok") and not result.get("errors") else 1


if __name__ == "__main__":
    raise SystemExit(main())
