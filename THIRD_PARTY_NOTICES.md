# Компоненты сторонних разработчиков

В состав PaintsDB входят CPython 3.12, SQLite, pywebview 6.2.1, pythonnet и библиотеки для работы с Excel. В ZIP в каталоге `licenses` находятся уведомления Python, pywebview, pythonnet, clr_loader, cffi, pycparser, bottle, proxy_tools, typing_extensions, openpyxl, et_xmlfile и загрузчика PyInstaller. [Лицензия Python](https://docs.python.org/3/license.html) · [Условия PyInstaller](https://pyinstaller.org/en/stable/license.html)

Файлы Microsoft.Web.WebView2.Core.dll, Microsoft.Web.WebView2.WinForms.dll и WebView2Loader.dll относятся к SDK Microsoft.Web.WebView2 1.0.3856.49. Тексты производителя включены в `licenses/Microsoft.Web.WebView2`. Движок предоставляет системный Microsoft Edge WebView2 Runtime. [Пакет SDK](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3856.49) · [Распространение WebView2 Runtime](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution)

Клиент MCP в навыке использует Windows PowerShell и системную библиотеку .NET. Официальный Python SDK MCP применяется при тестировании совместимости. Состав установочного окружения приложения зафиксирован в `requirements-lock.txt`.
