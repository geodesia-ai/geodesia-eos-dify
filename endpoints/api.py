import json
from collections.abc import Mapping
from typing import Any

from dify_plugin import Endpoint
from werkzeug import Request, Response

from eos_core import archive, chat, configure, examples, registry, service, security
from eos_core.client import EosClient, AddressError
from eos_core.documents import InvalidDocuments, read_documents

MAX_BODY = 5 * 1024 * 1024
LIMITS = {"panel": security.Limit(240, 60), "lab": security.Limit(30, 60), "chat": security.Limit(20, 60), "other": security.Limit(240, 60)}


class Refusal(Exception):
    def __init__(self, state: int, message: str): self.state, self.message = state, message


def reply(d: Any, state: int = 200) -> Response:
    return Response(json.dumps(d, ensure_ascii=False).encode("utf-8", "replace"), status=state, content_type="application/json; charset=utf-8", headers=dict(security.HEADERS))


def _t(d: dict, k: str, n: int) -> str:
    v = d.get(k)
    if v is None: return ""
    if not isinstance(v, str) or len(v) > n: raise Refusal(400, f"invalid field: {k}")
    return v


class Api(Endpoint):
    def _invoke(self, r: Request, values: Mapping, settings: Mapping) -> Response:
        try: return self._dispatch(r, values.get("action", ""), settings)
        except Refusal as e: return reply({"message": e.message}, e.state)
        except (InvalidDocuments, AddressError) as e: return reply({"message": str(e)}, 400)
        except Exception as e: return reply({"message": f"internal error ({type(e).__name__})"}, 500)       # never the text of the exception: it may hold data

    def _dispatch(self, r: Request, az: str, s: Mapping) -> Response:
        s = {**s, **configure.saved(self.session.storage)}            # same settings as the tools
        f = {"panel": self._panel, "chat": self._chat, "lab": self._lab, "examples": self._examples, "memory": self._memory, "review": self._review, "dashboard": self._dashboard, "knowledge": self._knowledge, "questions": self._questions, "building": self._building}.get(az)
        if f is None: raise Refusal(404, "not found")
        if not LIMITS.get(az, LIMITS["other"]).passes(): raise Refusal(429, "too many requests")
        if (r.mimetype or "").lower() != "application/json": raise Refusal(415, "application/json is required")
        if r.content_length is None or r.content_length > MAX_BODY: raise Refusal(413, "request too large")
        try: d = json.loads(r.get_data())
        except (ValueError, RecursionError): raise Refusal(400, "invalid JSON") from None
        if not isinstance(d, dict): raise Refusal(400, "invalid JSON")
        return f(d, s)

    def _eos(self, s: Mapping, **k) -> EosClient: return EosClient(s.get("eos_url") or "", s.get("eos_key") or "", **k)

    def _panel(self, d, s):
        i = _t(d, "id", 64)
        if not security.RE_ID.match(i): raise Refusal(400, "invalid link")
        v = archive.Archive(self.session.storage).load(i)
        if v is None: raise Refusal(404, "panel not found or expired")
        return reply(v)

    def _examples(self, d, s): return reply({"examples": examples.EXAMPLES})

    def _lab(self, d, s):
        q = _t(d, "question", 4000).strip(); a = _t(d, "answer", 60000); g = d.get("documents")
        if not q or not isinstance(g, list) or not 0 < len(g) <= 20: raise Refusal(400, "a question and 1 to 20 documents are required")
        docs = read_documents([{"text": _t(x, "text", 200000), "title": _t(x, "title", 1000), "valid_from": _t(x, "valid_from", 10), "valid_to": _t(x, "valid_to", 10), "version": _t(x, "version", 100), "source_id": _t(x, "source", 200)} for x in g if isinstance(x, dict)])
        # no memory: a try in the lab must not touch what EOS remembers of the real sources
        v = service.evaluate_and_show(self._eos(s), service.evaluation_body(q, docs, a, memory=False, as_of=_t(d, "as_of", 10)))
        service.publish(self.session.storage, v, "", "lab", 7)
        return reply(v)

    def _memory(self, d, s):
        app = (_t(d, "application", 64) or service.application(s.get("application")))
        if not service.RE_APP.match(app): raise Refusal(400, "invalid application name")
        eos, out = self._eos(s, attempts=1), {}
        for k, c in (("conflicts", "conflicts"), ("proposals", "proposals"), ("history", "commits")):
            e = eos.knowledge_section(c, app, limit=50); x = e.payload.get("data") if e.ok else None
            out[k] = {"payload": [y for y in x if isinstance(y, dict)] if isinstance(x, list) else [], "error": "" if e.ok else f"{e.message} ({e.code})"}
        return reply(out)

    def _knowledge(self, d, s):
        """The knowledge: nothing = subjects and topics; document + topic, search, passage = the claims or the text they come from."""
        b = d.get("passage"); p = {k: v for k, v in (("document", _t(d, "document", 256)), ("topic", _t(d, "topic", 200)), ("search", _t(d, "search", 200)), ("passage", b if isinstance(b, int) and not isinstance(b, bool) and b > 0 else 0)) if v}
        e = self._eos(s, attempts=1).knowledge(service.application(s.get("application")), **p)
        if not e.ok: raise Refusal(404 if e.state == 404 else 502, "not found" if e.state == 404 else f"{e.message} ({e.code})")
        return reply(e.payload)

    def _review(self, d, s):
        dec, name, mot, app, i = _t(d, "decision", 20), _t(d, "name", 60).strip(), _t(d, "reason", 500).strip(), (_t(d, "application", 64) or service.application(s.get("application"))), _t(d, "id", 200)
        if dec not in ("APPROVE", "REJECT") or not name or not mot or not i or not service.RE_APP.match(app): raise Refusal(400, "name, reason and decision are required")
        e = self._eos(s, attempts=1).review(i, {"decision": dec, "rationale": mot, "reviewer": {"kind": "human", "id": name}, "application": app})
        if not e.ok: raise Refusal(502 if e.state in (0, 401, 403) or e.state >= 500 else 409, f"{e.message} ({e.code})")
        return reply({"done": True})

    def _dashboard(self, d, s):
        rows = archive.Archive(self.session.storage).index(); c = archive.dashboard(rows)
        for x in c["rows"] + c["without_sources"]: x["link"] = x["id"]
        return reply(c)

    def _building(self, d, s):
        """Starts the graph worker, if it is configured, and shows its state with the documents of EOS."""
        if not s.get("eos_url") or not s.get("dify_key"): return reply({"phase": "not_configured", "documents": []})
        eos = self._eos(s, attempts=1); app = service.application(s.get("application")); w = registry.start(eos, app, configure.dify(s)).state
        e = eos.call("GET", "/v2/knowledge/documents", params={"application": app}, timeout=15); D = [x for x in e.payload["data"] if x.get("active", True)] if e.ok else []
        return reply({k: w[k] for k in ("phase", "now_at", "error", "ready_count")} | {"total": w["documents"], "documents": [{"title": x["title"], "passages": x.get("passages", 0), "names": x.get("recognised_names", [])[:8], "ready": bool(x.get("revision"))} for x in D[:500]]})

    def _questions(self, d, s): return reply({"questions": [x.strip()[:300] for x in str(s.get("questions") or "").split("|") if x.strip()][:6]})

    def _chat(self, d, s):
        q = _t(d, "question", 4000).strip(); a = s.get("app"); app = a.get("app_id") if isinstance(a, dict) else None
        if not q: raise Refusal(400, "empty question")
        if not app: raise Refusal(503, "no Dify app selected in the endpoint settings")
        g = chat.stream(lambda: self.session.app.chat.invoke(app_id=app, query=q, inputs={"eos": d.get("eos") != "no"}, response_mode="streaming", conversation_id=_t(d, "conversation", 64)), archive.Archive(self.session.storage))
        return Response(g, content_type="text/event-stream; charset=utf-8", headers=dict(security.HEADERS) | {"X-Accel-Buffering": "no"})
