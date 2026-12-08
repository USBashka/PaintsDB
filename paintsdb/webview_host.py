"""Windows host for the local HTML interface."""
import time
from pathlib import Path


def require_webview2():
    import winreg
    framework = r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, framework) as handle:
            release, _ = winreg.QueryValueEx(handle, "Release")
    except OSError:
        release = 0
    if release < 394802:
        raise RuntimeError("Для PaintsDB требуется .NET Framework 4.6.2 или новее.")
    key = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as handle:
                version, _ = winreg.QueryValueEx(handle, "pv")
                if int(version.split(".")[0]) >= 86:
                    return
        except (OSError, ValueError):
            continue
    raise RuntimeError("Для PaintsDB требуется Microsoft Edge WebView2 Runtime. "
                       "Установите Evergreen Runtime с сайта Microsoft и снова откройте приложение.")


def create_window(bridge, *, title="PaintsDB", height=820):
    import webview
    webview.settings["ALLOW_DOWNLOADS"] = False
    webview.settings["ALLOW_FILE_URLS"] = False
    window = webview.create_window(
        title, url=(Path(__file__).resolve().with_name("ui") / "index.html").as_uri(), js_api=bridge,
        width=1280, height=height, min_size=(900, 620),
        background_color="#202124" if bridge.get_preferences()["theme"] == "dark" else "#ffffff",
    )
    bridge._window = window
    return window


def start_window(callback, profile):
    import webview
    icon = Path(__file__).resolve().with_name("ui") / "paintsdb.ico"
    webview.start(callback, gui="edgechromium", private_mode=True, storage_path=str(profile), icon=str(icon))


def capture_preview(window, path):
    # Start the asynchronous WebView2 capture on the window thread, wait on the caller.
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat
    from System import Action
    from System.IO import File

    stream = File.Create(str(path))
    tasks = []
    def capture():
        core = window.native.webview.CoreWebView2
        tasks.append(core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, stream))
    try:
        window.native.Invoke(Action(capture))
        if not tasks[0].Wait(10000):
            raise TimeoutError("WebView2 не вернул снимок окна")
    finally:
        stream.Dispose()


def wait_for_js(window, expression, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if window.evaluate_js(expression):
            return
        time.sleep(0.1)
    raise TimeoutError("Истекло время ожидания интерфейса")
