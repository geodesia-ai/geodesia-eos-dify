from collections.abc import Mapping
from pathlib import Path

from dify_plugin import Endpoint
from werkzeug import Request, Response

from eos_core.security import HEADERS

WEB = Path(__file__).resolve().parent.parent / "web"
FIXED = {"graph.js": "text/javascript; charset=utf-8", "app.js": "text/javascript; charset=utf-8", "app.css": "text/css; charset=utf-8", "hanken.woff2": "font/woff2", "newsreader.woff2": "font/woff2"}
PAGES = {"panel", "chat", "lab", "memory", "dashboard", "graph"}


class Pages(Endpoint):
    """Only fixed files of the package: no data. Data goes through /api."""

    def _invoke(self, r: Request, values: Mapping, settings: Mapping) -> Response:
        n = values.get("name", "")
        if n in FIXED: return Response((WEB / n).read_bytes(), content_type=FIXED[n], headers=dict(HEADERS) | ({"Cache-Control": "private, max-age=86400"} if n.endswith(".woff2") else {}))
        if n in PAGES: return Response((WEB / "shell.html").read_bytes(), content_type="text/html; charset=utf-8", headers=dict(HEADERS))
        return Response("Not found", status=404, content_type="text/plain; charset=utf-8", headers=dict(HEADERS))
