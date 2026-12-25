from collections.abc import Mapping
from pathlib import Path

from dify_plugin import Endpoint
from werkzeug import Request, Response

from eos_core.sicurezza import INTESTAZIONI

WEB = Path(__file__).resolve().parent.parent / "web"
FISSI = {"grafo.js": "text/javascript; charset=utf-8", "app.js": "text/javascript; charset=utf-8", "app.css": "text/css; charset=utf-8", "hanken.woff2": "font/woff2", "newsreader.woff2": "font/woff2"}
PAGINE = {"pannello", "chat", "laboratorio", "memoria", "cruscotto", "grafo"}


class Pagine(Endpoint):
    """Solo file fissi del pacchetto: nessun dato. I dati passano da /api."""

    def _invoke(self, r: Request, values: Mapping, settings: Mapping) -> Response:
        n = values.get("nome", "")
        if n in FISSI: return Response((WEB / n).read_bytes(), content_type=FISSI[n], headers=dict(INTESTAZIONI) | ({"Cache-Control": "private, max-age=86400"} if n.endswith(".woff2") else {}))
        if n in PAGINE: return Response((WEB / "guscio.html").read_bytes(), content_type="text/html; charset=utf-8", headers=dict(INTESTAZIONI))
        return Response("Not found", status=404, content_type="text/plain; charset=utf-8", headers=dict(INTESTAZIONI))
