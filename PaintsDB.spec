# Windows x64, system WebView2 Runtime
from PyInstaller.utils.hooks import copy_metadata

a = Analysis(
    ['main.py'],
    pathex=[], binaries=[],
    datas=[('paintsdb/ui', 'paintsdb/ui'), ('paintsdb/schema.sql', 'paintsdb')] + copy_metadata('pywebview'),
    hiddenimports=['webview.platforms.winforms', 'webview.platforms.edgechromium'],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['webview.platforms.qt', 'webview.platforms.cef', 'webview.platforms.mshtml',
              'webview.platforms.gtk', 'webview.platforms.cocoa', 'webview.platforms.android',
              'PySide6', 'PyQt6', 'tkinter', 'mcp', 'uvicorn', 'pydantic', 'cryptography',
              'pytest', 'IPython', 'pandas', 'numpy', 'setuptools', 'cffi._shimmed_dist_utils'],
)
# pywebview also ships helpers for Android and the old IE control.
unused_helpers = ('pywebview-android.jar', 'WebBrowserInterop.x86.dll', 'WebBrowserInterop.x64.dll')
a.datas = [entry for entry in a.datas if not entry[0].endswith(unused_helpers)]
a.binaries = [entry for entry in a.binaries if not entry[0].endswith(unused_helpers)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='PaintsDB', console=False, upx=False,
          icon='paintsdb/ui/paintsdb.ico')
