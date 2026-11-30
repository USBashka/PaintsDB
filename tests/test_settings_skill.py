import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from paintsdb.mcp_server import MCPServer
from paintsdb.service import OPERATIONS, Service
from paintsdb.settings import Settings

SKILL = Path(__file__).resolve().parents[1] / "skills/paintsdb-recipes/scripts/paintsdb.ps1"


def test_legacy_preferences_survive_database_switch_and_restart(tmp_path):
    settings = Settings(tmp_path)
    settings.path.write_text(json.dumps({"mcp_token": "existing-token", "last_database": "old",
                                         "other": 23}), encoding="utf-8")
    assert settings.theme == "system"
    settings.set_theme("dark")
    service = Service(on_database_opened=settings.remember_database)
    db = tmp_path / "Рецепты.paintsdb"
    try:
        assert service.dispatch("create_database", {"path": str(db)}, source="mcp")["ok"]
        assert not service.dispatch("open_database", {"path": str(tmp_path / "нет")}, service.context)["ok"]
    finally:
        service.close()
    reopened = Settings(tmp_path)
    assert reopened.read() == {"last_database": str(db), "mcp_token": "existing-token", "theme": "dark", "other": 23}
    assert reopened.token() == "existing-token"
    with pytest.raises(ValueError):
        reopened.set_theme("unknown")
    assert reopened.theme == "dark"


def test_simultaneous_settings_updates_merge(tmp_path):
    one, two = Settings(tmp_path), Settings(tmp_path)
    with ThreadPoolExecutor(max_workers=2) as pool:
        theme = pool.submit(one.set_theme, "light")
        database = pool.submit(two.remember_database, "База")
        theme.result()
        database.result()
    assert one.theme == "light" and two.read()["last_database"] == "База"


def test_skill_discovers_active_instance_and_actual_port(tmp_path):
    settings = Settings(tmp_path / "PaintsDB")
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path), "PAINTSDB_DATA_DIR": ""}

    def run(*args, check=True):
        cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SKILL), *args]
        proc = subprocess.run(cmd, env=env, cwd=tmp_path, capture_output=True, encoding="utf-8", timeout=20)
        assert server.token not in proc.stdout + proc.stderr
        if check:
            assert proc.returncode == 0, proc.stderr + proc.stdout
            return json.loads(proc.stdout)
        return proc

    service = Service()
    occupied = MCPServer(service, port=0).start()
    server = MCPServer(service, port=occupied.port).start()
    try:
        assert server.port != occupied.port
        with settings.advertise(server):
            assert run("-ListInstances") == [os.getpid()]
            assert {t["name"] for t in run("-ListTools")} == {"paints_" + name for name in OPERATIONS}
            assert run("paints_status")["data"]["context"] is None
            arguments = tmp_path / "аргументы.json"
            arguments.write_text(json.dumps({"expression": "20+15+кап"}, ensure_ascii=False), encoding="utf-8")
            assert run("paints_evaluate_mass", "-ArgumentsFile", str(arguments))["data"]["mass_grams"] == 36
            failed = run("paints_get_recipe", check=False)
            assert failed.returncode == 1
            assert json.loads(failed.stdout)["code"] == "validation"
        assert run("-ListInstances") == []
        assert run("paints_status", check=False).returncode == 1
    finally:
        server.stop()
        occupied.stop()
        service.close()
