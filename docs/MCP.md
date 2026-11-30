# PaintsDB и MCP

## Навык со встроенным клиентом

Откройте [paintsdb-recipes](../skills/paintsdb-recipes/SKILL.md) в харнессе с доступом к PowerShell на этом компьютере. В комплект навыка входит скрипт, который находит запущенный PaintsDB, согласует версию протокола и вызывает инструмент. В ZIP навык находится по тому же пути. Для переноса скопируйте папку `paintsdb-recipes` целиком.

Этот пример ищет компонент по алиасу. Выполните его из корня репозитория или распакованного ZIP.

```powershell
$mcp = (Resolve-Path ./skills/paintsdb-recipes/scripts/paintsdb.ps1).Path
$status = & $mcp paints_status | ConvertFrom-Json
& $mcp paints_list_components -Arguments @{ context = $status.data.context; query = 'белый' }
& $mcp -ListTools
```

При отдельных профилях используйте каталог из `--data-dir` в параметре `-DataDir` или общей переменной `PAINTSDB_DATA_DIR`. При нескольких активных окнах вызовите `-ListInstances` и укажите `-InstanceId`. Операции с базой используют `context`, который выдаёт выбранное окно. Код завершения 0 означает успех. При ошибке прикладного инструмента клиент возвращает код 1 и JSON с полем `code`.

## Прямое подключение MCP

Для харнесса с собственным HTTP-клиентом адрес и Bearer-токен доступны в **Файл → Подключение MCP**. Сервер слушает `127.0.0.1`. Если порт 47831 занят, приложение получает свободный порт. Пример подходит клиентам, которые читают раздел `mcpServers`.

```json
{
  "mcpServers": {
    "paintsdb": {
      "url": "http://127.0.0.1:47831/mcp",
      "headers": { "Authorization": "Bearer <токен из приложения>" }
    }
  }
}
```

Сервер использует Streamable HTTP с JSON-ответами, аутентификацией и проверкой Origin. Поддерживаются редакции 2025-03-26, 2025-06-18 и 2025-11-25. Протокол проверяется независимым клиентом из официального Python SDK. [Спецификация транспорта](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

Сначала вызовите `paints_status`. Каждое обращение к данным требует возвращённый `context`. Это идентификатор текущего открытия файла, а не постоянный database_id. После переключения базы старый context отклоняется. Создание и открытие базы также требуют текущий context, если база уже открыта.

Инструменты: `list_components`, `get_component`, `save_component`, `save_price`, `delete_price`, `delete_component`, `evaluate_mass`, `calculate`, `list_recipes`, `get_recipe`, `save_recipe`, `delete_recipe`, `compare_recipes`, `cost_history`, `preview_import`, `apply_import`, `export_components`, `backup_database`, `create_database`, `open_database`, `status`, `events` — с префиксом `paints_`.

## Пример рецепта

```json
{
  "context": "<из paints_status>",
  "color_code": "DEMO-101",
  "manufactured_on": "2026-08-20",
  "lines": [{ "component_id": 1, "mass_expression": "20+15+кап" }]
}
```

Реквизиты необязательны. Отсутствующая дата означает текущий день. Для исправления передаются id и revision из свежего чтения. Запись без полной цены на дату изготовления отклоняется. Изменения применяются сразу и отражаются в уведомлении интерфейса. Неизвестный код не подменяется похожим.

Ответ: `{ok:true,data:...}`. Ошибка MCP имеет `isError=true` и JSON с code, message, field. Коды: `no_database`, `database_changed`, `validation`, `not_found`, `missing_price`, `conflict`, `in_use`, `stale_import`, `operation_failed`.
