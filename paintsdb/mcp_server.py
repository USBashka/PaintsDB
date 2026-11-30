"""Stateless Streamable HTTP endpoint for PaintsDB's local MCP tools."""
import errno
import json
import logging
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__
from .mcp_tools import TOOLS, call_tool

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
MAX_BODY = 8 * 1024 * 1024


class RPCError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def dispatch_rpc(service, method, params):
    if method == "initialize":
        requested = params.get("protocolVersion")
        if not isinstance(requested, str):
            raise RPCError(-32602, "Требуется protocolVersion")
        return {"protocolVersion": requested if requested in VERSIONS else VERSIONS[0],
                "capabilities": {"tools": {}}, "serverInfo": {"name": "PaintsDB", "version": __version__},
                "instructions": "Сначала вызовите paints_status. Передавайте его context при работе с открытой базой."}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": list(TOOLS.values())}
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or name not in TOOLS or not isinstance(arguments, dict):
            raise RPCError(-32602, "Неизвестный инструмент или некорректные аргументы")
        return call_tool(service, name, arguments)
    raise RPCError(-32601, "Неизвестный метод MCP")


class MCPRequest(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, payload=None, **headers):
        data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8") if payload is not None else b""
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        if data:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def authorized(self):
        if self.path != "/mcp":
            self.reply(404)
        elif "Origin" in self.headers:
            self.reply(403)
        elif not secrets.compare_digest(self.headers.get("Authorization", "").encode("latin1"),
                                        self.server.authorization):
            self.reply(401, **{"WWW-Authenticate": 'Bearer realm="PaintsDB"'})
        elif self.headers.get("MCP-Protocol-Version", VERSIONS[0]) not in VERSIONS:
            self.reply(400)
        else:
            return True
        return False

    def do_GET(self):
        if self.authorized():
            self.reply(405, Allow="POST")

    do_DELETE = do_GET

    def do_POST(self):
        if not self.authorized():
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415)
            return
        accepted = self.headers.get("Accept", "*/*").lower()
        if "*/*" not in accepted and "application/json" not in accepted:
            self.reply(406)
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.reply(411)
            return
        if not 0 <= length <= MAX_BODY:
            self.reply(413)
            return
        self.connection.settimeout(15)
        identity = None
        try:
            message = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                raise RPCError(-32600, "Некорректный запрос JSON-RPC")
            if "id" not in message and isinstance(message.get("method"), str):
                self.reply(202)
                return
            identity = message.get("id")
            if type(identity) not in (str, int):
                identity = None
                raise RPCError(-32600, "Некорректный идентификатор запроса")
            if "method" not in message and ("result" in message or "error" in message):
                self.reply(202)
                return
            if not isinstance(message.get("method"), str):
                raise RPCError(-32600, "Отсутствует метод JSON-RPC")
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise RPCError(-32602, "Параметры должны быть объектом")
            result = dispatch_rpc(self.server.service, message["method"], params)
        except (UnicodeError, ValueError, RecursionError):
            self.rpc_error(400, identity, -32700, "Некорректный JSON")
        except RPCError as error:
            self.rpc_error(400 if error.code == -32600 else 200, identity, error.code, str(error))
        except TimeoutError:
            self.reply(408)
        except Exception:
            logging.exception("Ошибка MCP")
            self.rpc_error(500, identity, -32603, "Внутренняя ошибка MCP")
        else:
            self.reply(200, {"jsonrpc": "2.0", "id": identity, "result": result})

    def rpc_error(self, status, identity, code, message):
        self.reply(status, {"jsonrpc": "2.0", "id": identity, "error": {"code": code, "message": message}})


class LoopbackServer(ThreadingHTTPServer):
    allow_reuse_address = False


class MCPServer:
    def __init__(self, service, port=47831, token=None):
        self.token = token or secrets.token_urlsafe(32)
        try:
            httpd = LoopbackServer(("127.0.0.1", port), MCPRequest)
        except OSError as exc:
            if not port or exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise
            httpd = LoopbackServer(("127.0.0.1", 0), MCPRequest)
        httpd.service = service
        httpd.authorization = ("Bearer " + self.token).encode("utf-8")
        self.httpd = httpd
        self.port = httpd.server_port
        self.url = f"http://127.0.0.1:{self.port}/mcp"
        self.thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        if self.thread.is_alive():
            self.httpd.shutdown()
            self.thread.join()
        self.httpd.server_close()
