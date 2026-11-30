"""MCP tool descriptions and JSON schemas for the shared application service."""
import inspect
import json

from .service import OPERATIONS, Service


DESCRIPTIONS = {
    "status": "Текущий открытый файл, database_id и context. Получите context перед вызовами. После смены базы старый context недействителен.",
    "create_database": "Создать новую SQLite-базу без перезаписи существующего файла и открыть её в приложении.",
    "open_database": "Открыть существующую базу PaintsDB в интерфейсе. Некорректный файл не заменяет текущую базу.",
    "save_component": "Создать или исправить компонент, алиасы и необязательную месячную цену. Для изменения нужны id и revision. Алиасы — список строк; price содержит period, package_price, volume_liters, grams_per_liter.",
    "save_recipe": "Сохранить изготовление. Все реквизиты необязательны; дата по умолчанию сегодня. lines: [{component_id: int, mass_expression: str}]. Передавайте исходное выражение, включая кап=1г. Для правки обязательны id и revision. Полный исходный расчёт обязателен; неизвестные компоненты и отсутствующие цены дают ошибку.",
    "calculate": "Рассчитать lines [{component_id, mass_expression}] по выбранному месяцу period. target_mass — необязательная масса партии. Нет цены: total=null и список missing, без частичной суммы.",
    "apply_import": "Атомарно применить явно выбранные ключи selected_rows из preview_import. Повторы кода: выбрать ровно одну строку. Неполный прайс создаёт только компонент; чужие алиасы и рецепты сохраняются.",
    "preview_import": "Проверить XLSX: вернуть token, строки с key, errors, warnings, selected. Ничего не записывает. period необязателен для переопределения месяца.",
    "compare_recipes": "Сравнить от 1 до 12 рецептов одного цвета на 1000 г по ценам period. Не изменяет рецепты.",
    "cost_history": "История стоимости ids в диапазоне start/end ГГГГ-ММ. mode: per_kg или batch. Для нескольких рецептов допускается только per_kg и один цвет.",
    "list_recipes": "Поиск по реквизитам, фильтры color_code и manufactured_month. sort: created_at, updated_at, manufactured_on, color_code, name, mass_grams, cost. cost_mode: selected, snapshot, current, per_kg.",
    "list_components": "Поиск query по коду, названию и алиасам; точные совпадения кода/алиаса выше. sort: code, name, price_per_gram, updated_at. При неоднозначном совпадении предложить выбор, не подставлять автоматически.",
    "delete_component": "Удалить компонент по id и revision. Используемый в рецептах компонент удалить нельзя.",
    "delete_recipe": "Удалить только указанный рецепт по id и revision. Другие варианты цвета сохраняются.",
    "save_price": "Записать или обновить ценовые параметры component_id за period; нужна актуальная revision компонента. Исходные снимки рецептов не меняются.",
    "delete_price": "Удалить месячную цену; нужна revision компонента. Снимки рецептов сохраняются, пересчёт может стать недоступен.",
    "export_components": "Выгрузить компоненты и использованные месячные ценовые параметры в XLSX. Существующий файл не перезаписывается.",
    "backup_database": "Создать согласованную резервную копию SQLite по новому пути path. Для восстановления открыть копию через open_database.",
    "events": "Изменения интерфейса и MCP после номера after; содержит имена удалённых записей.",
    "get_recipe": "Прочитать рецепт с исходными выражениями, снимком, выбранным и текущим расчётами. period необязателен.",
    "get_component": "Прочитать компонент, алиасы, revision и полный месячный прайс.",
    "evaluate_mass": "Безопасно вычислить выражение массы: числа, + - * /, скобки, кап. Без исполнения программного кода.",
}


PARAM_TYPES = {
    "id": "integer", "component_id": "integer", "revision": "integer", "after": "integer",
    "descending": "boolean", "price": "object", "target_mass": "number",
    "package_price": "number", "volume_liters": "number", "grams_per_liter": "number",
}
ARRAY_ITEMS = {"lines": "object", "ids": "integer", "aliases": "string", "selected_rows": "string"}
JSON_TYPES = {"integer": (int,), "number": (int, float), "boolean": (bool,), "string": (str,),
              "object": (dict,), "array": (list,), "null": (type(None),)}


def tool_schema(operation):
    properties = {}
    required = []
    for param in inspect.signature(getattr(Service, operation)).parameters.values():
        if param.name == "self":
            continue
        kind = "array" if param.name in ARRAY_ITEMS else PARAM_TYPES.get(param.name, "string")
        schema = {"type": [kind, "null"] if param.default is None else kind}
        if kind == "array":
            schema["items"] = {"type": ARRAY_ITEMS[param.name]}
        if param.default is inspect.Parameter.empty:
            required.append(param.name)
        else:
            schema["default"] = param.default
        properties[param.name] = schema
    if operation not in ("status", "events", "evaluate_mass"):
        if operation in ("open_database", "create_database"):
            properties["context"] = {"type": ["string", "null"], "default": None}
        else:
            properties["context"] = {"type": "string"}
            required.append("context")
    return {"name": "paints_" + operation, "description": DESCRIPTIONS[operation],
            "inputSchema": {"type": "object", "properties": properties, "required": required,
                            "additionalProperties": False},
            "outputSchema": {"type": "object", "properties": {"ok": {"type": "boolean"}, "data": {}},
                             "required": ["ok", "data"]}}


TOOLS = {tool["name"]: tool for tool in map(tool_schema, OPERATIONS)}


def matches(value, schema):
    kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    if not any(type(value) in JSON_TYPES[kind] for kind in kinds):
        return False
    return not isinstance(value, list) or all(matches(item, schema["items"]) for item in value)


def tool_result(payload, failed=False):
    result = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
              "isError": failed}
    if not failed:
        result["structuredContent"] = payload
    return result


def call_tool(service, name, arguments):
    schema = TOOLS[name]["inputSchema"]
    for key in schema["required"]:
        if key not in arguments:
            return tool_result({"code": "validation", "field": key, "message": "Пропущен обязательный параметр"}, True)
    for key, value in arguments.items():
        if key not in schema["properties"] or not matches(value, schema["properties"][key]):
            return tool_result({"code": "validation", "field": key, "message": "Некорректный параметр"}, True)
    kwargs = arguments.copy()
    context = kwargs.pop("context", None)
    response = service.dispatch(name.removeprefix("paints_"), kwargs, context, source="mcp")
    if not response["ok"]:
        return tool_result(response["error"], True)
    return tool_result(response)
