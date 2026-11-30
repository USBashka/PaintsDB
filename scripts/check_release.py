"""Open the shipped demo through the native dialog, then restart the packaged EXE."""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

import clr
from System.Runtime.InteropServices import RuntimeEnvironment

sys.path.append(str(Path(RuntimeEnvironment.GetRuntimeDirectory()) / "WPF"))
clr.AddReference("UIAutomationClient")
clr.AddReference("UIAutomationTypes")
from System import IntPtr
from System.Diagnostics import Process
from System.Windows.Automation import AutomationElement as Element, ControlType, InvokePattern
from System.Windows.Automation import PropertyCondition, TreeScope, ValuePattern

ROOT = Path(__file__).resolve().parents[1]


def wait_for(check, message, timeout=25):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.15)
    raise TimeoutError(message)


def find(root, field, value):
    return root.FindFirst(TreeScope.Descendants, PropertyCondition(field, value))


def open_with_native_dialog(window, path):
    button = wait_for(lambda: find(window, Element.NameProperty, "Открыть базу"), "Кнопка открытия базы")
    button.GetCurrentPattern(InvokePattern.Pattern).Invoke()
    # The common file dialog is owned by this PaintsDB window.
    dialog = wait_for(lambda: find(window, Element.ClassNameProperty, "#32770"), "Системный диалог Windows")
    combo = wait_for(lambda: find(dialog, Element.AutomationIdProperty, "1148"), "Поле имени файла")
    edit = find(combo, Element.ControlTypeProperty, ControlType.Edit) or combo
    edit.GetCurrentPattern(ValuePattern.Pattern).SetValue(str(path))
    # IDOK is a direct Win32 dialog control. Shell items can reuse ID 1 in the UIA subtree.
    hwnd = ctypes.c_void_p(dialog.Current.NativeWindowHandle)
    ok_button = ctypes.windll.user32.GetDlgItem(hwnd, 1)
    if not ok_button:
        raise RuntimeError("В диалоге отсутствует кнопка открытия файла")
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(ok_button), 0x00F5, 0, 0)  # BM_CLICK


def main(archive):
    qa = ROOT / ".qa"
    qa.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=qa, prefix="Выпуск "))
    with ZipFile(archive) as bundle:
        bundle.extractall(folder)
    exe = folder / "PaintsDB.exe"
    db = folder / "demo/Демонстрация.paintsdb"
    profile = folder / "Профиль"
    profile.mkdir()
    (profile / "settings.json").write_text('{"theme":"dark"}', encoding="utf-8")
    env = {**os.environ, "PAINTSDB_DATA_DIR": str(profile)}
    skill = folder / "skills/paintsdb-recipes/scripts/paintsdb.ps1"

    def call_skill(name, arguments=None):
        path = folder / "аргументы.json"
        path.write_text(json.dumps(arguments or {}, ensure_ascii=False), encoding="utf-8")
        command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   str(skill), name, "-ArgumentsFile", str(path)]
        result = subprocess.run(command, cwd=folder, env=env, capture_output=True, encoding="utf-8", timeout=20)
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return json.loads(result.stdout)["data"]

    app = subprocess.Popen([str(exe)], cwd=folder, env=env)
    child = None
    try:
        def instance():
            if app.poll() is not None:
                raise RuntimeError(f"PaintsDB завершился с кодом {app.returncode}")
            return next((profile / "instances").glob("*.json"), None)

        descriptor = wait_for(instance, "Регистрация приложения")
        child = Process.GetProcessById(int(descriptor.stem))

        def main_handle():
            child.Refresh()
            return child.MainWindowHandle.ToInt64()

        handle = wait_for(main_handle, "Окно PaintsDB")
        window = Element.FromHandle(IntPtr(handle))
        assert call_skill("paints_status")["context"] is None
        open_with_native_dialog(window, db)
        wait_for(lambda: find(window, Element.NameProperty, "Основной состав"), "Отображение рецептов")
        status = call_skill("paints_status")
        assert Path(status["path"]) == db
        rows = call_skill("paints_list_recipes", {"context": status["context"]})
        assert len(rows) == 3
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(handle), 0x10, 0, 0)
        assert app.wait(timeout=25) == 0
        assert not descriptor.exists()
    finally:
        if app.poll() is None:
            if child is not None and not child.HasExited:
                child.Kill()
            app.kill()
            app.wait(timeout=10)

    report = folder / "повторный запуск.json"
    subprocess.run([str(exe), "--smoke", str(report)], cwd=folder, env=env, check=True, timeout=60)
    smoke = json.loads(report.read_text(encoding="utf-8"))
    assert smoke["webview2"] and smoke["ready"] and smoke["protocol"] == "file:" and not smoke["errors"]
    assert smoke["theme"] == "dark" and db.name in smoke["body"] and "Основной состав" in smoke["body"]
    assert report.with_suffix(".png").stat().st_size > 0
    print("WebView2, системный диалог, три рецепта через MCP и восстановление темы и базы проверены.")
    print(folder)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
