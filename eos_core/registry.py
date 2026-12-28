"""The graph builds itself: every document of the Dify knowledge bases enters the EOS graph whole (title, names, passages -> sentences and claims).
One background worker per configuration: it starts at the first question or when the pages are opened, then looks again every minute. New, changed and removed documents are updated on their own.
It never raises: a problem becomes a state and a warning."""
from __future__ import annotations
import base64, threading, time
from typing import Iterable, List, Optional
from urllib.parse import urlsplit
import httpx
from .client import EosClient, check_address

EVERY, LOTTO, PAGES, MARK = 60.0, 50, 20000, "dify:"
_lock = threading.Lock(); _jobs: dict = {}

ORIGINALS, PESO, TOGETHER_RE = {"pdf": "pdf", "html": "html", "htm": "html", "md": "markdown", "markdown": "markdown"}, 11_000_000, 2000      # the largest file that is sent; the passages in the call that carries the file


def original(name: str, payload: bytes) -> Optional[dict]:
    """The file the way EOS wants it (headings, pages and tables are read from there), None if it is not of a type EOS reads."""
    kind = "pdf" if payload[:5] == b"%PDF-" else ORIGINALS.get(name.rsplit(".", 1)[-1].lower())
    if not kind or (kind == "pdf") != (payload[:5] == b"%PDF-") or not payload.strip() or len(payload) > PESO: return None
    return {"kind": kind, "content": base64.b64encode(payload).decode() if kind == "pdf" else payload.decode("utf-8", "replace")}


def download(c: httpx.Client, via: str, **k) -> bytes:
    """A file, never keeping in memory more of it than EOS accepts."""
    with c.stream("GET", via, timeout=60, **k) as r:
        r.raise_for_status(); parts, n = [], 0
        for b in r.iter_bytes():
            n += len(b); parts.append(b)
            if n > PESO: raise ValueError("file_too_large")
    return b"".join(parts)



class DifyDocuments:
    """Reads the knowledge bases with the "Knowledge API key" of Dify."""
    def __init__(self, url: str, key: str, transport: Optional[httpx.BaseTransport] = None):
        self._t = transport; self.c = httpx.Client(base_url=check_address(url), headers={"Authorization": "Bearer " + (key or "").strip()}, timeout=20, trust_env=False, transport=transport)

    def _pages(self, via: str):
        p = 1
        while True:
            r = self.c.get(via, params={"page": p, "limit": 100}); r.raise_for_status(); d = r.json(); yield from d["data"]
            if not d.get("has_more"): return
            p += 1

    def listing(self) -> List[dict]:
        """[{id, title, revision, base, doc}]: the identifier is the one that travels with the passages (documents.py): the metadata field source/source_id, otherwise the one of Dify."""
        out: dict = {}
        for b in self._pages("/datasets"):
            for x in self._pages(f"/datasets/{b['id']}/documents"):
                if x.get("indexing_status") != "completed" or x.get("archived") or x.get("enabled") is False: continue
                m = {str(k.get("name")).lower(): k.get("value") for k in x.get("doc_metadata") or [] if k.get("value")}
                i = str(m.get("source_id") or m.get("source") or m.get("id_fonte") or m.get("fonte") or x["id"])[:256]; d = out.setdefault(i, {"id": i, "title": str(m.get("title") or m.get("titolo") or x["name"])[:512], "parts": [], "file": str(x["name"])})
                d["parts"].append((b["id"], x["id"], f"{x.get('word_count')}:{x.get('tokens')}"))            # the same source can be in several documents (articles of one law)
        for d in out.values(): d["revision"] = (MARK + "2:" + ",".join(sorted(p[2] for p in d["parts"])))[:200]
        return list(out.values())

    def passages(self, d: dict) -> List[str]:
        return [y["content"][:50000] for b, x, _ in d["parts"] for y in self._pages(f"/datasets/{b}/documents/{x}/segments") if y.get("enabled", True) and str(y.get("content") or "").strip()]

    def original(self, d: dict) -> Optional[dict]:
        """The file uploaded to Dify (1.11+), from the same address as Dify: only the path of the signed link is used. None = it is not there or cannot be read, and the passages are enough."""
        if len(d["parts"]) != 1 or d.get("file", "").rsplit(".", 1)[-1].lower() not in ORIGINALS: return None
        try:
            b, x, _ = d["parts"][0]; r = self.c.get(f"/datasets/{b}/documents/{x}/download"); r.raise_for_status(); u = urlsplit(r.json()["url"]); s = urlsplit(str(self.c.base_url))
            with httpx.Client(timeout=60, trust_env=False, transport=self._t) as c: return original(d["file"], download(c, f"{s.scheme}://{s.netloc}{u.path}" + (f"?{u.query}" if u.query else "")))
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError): return None


class Job:
    def __init__(self, eos: EosClient, app: str, dify: DifyDocuments):
        self.eos, self.app, self.dify, self.before, self.alive = eos, app, dify, set(), False
        self.state: dict = {"phase": "pending", "documents": 0, "ready_count": 0, "now_at": "", "error": "", "ready_ids": set(), "finished": 0.0}

    full = reads = True                                            # reads: EOS can read the original file (from 1.14)

    def _send(self, d: dict) -> None:
        r = self.eos.call("PUT", "/v2/knowledge/documents", {"application": self.app, "documents": [d]}, timeout=330 if "original" in d else 120)
        if not r.ok and "original" in d and r.code not in ("eos_unreachable", "unauthorized", "invalid_api_key"):                                       # a file that EOS cannot read does not stop the loading: the passages remain
            if r.code == "unknown_field" and r.param.endswith("original"): self.reads = False
            P = d["passages"]; end = {k: d[k] for k in ("revision", "complete") if k in d}; base = {k: x for k, x in d.items() if k not in ("original", "revision", "complete")}
            for k in range(0, len(P), LOTTO): self._send({**base, "passages": P[k:k + LOTTO], "append": k > 0, **(end if k + LOTTO >= len(P) else {"complete": False} if self.full else {})})
            return
        if r.code == "unknown_field" and "complete" in d: self.full = False; return self._send({k: x for k, x in d.items() if k != "complete"})      # an EOS that cannot keep the old text until the last chunk
        if not r.ok: raise RuntimeError(r.code)

    def round(self) -> None:
        """One full pass. The version is written only with the last batch: a document interrupted halfway counts as unfinished and is taken up again."""
        s = self.state
        try:
            s.update(phase="reads", error=""); e = self.eos.call("GET", "/v2/knowledge/documents", params={"application": self.app}, timeout=30)
            if not e.ok and e.code != "store_disabled": raise RuntimeError(e.code)     # store_disabled = application still without a graph: it is the first time
            known = {x["id"]: x for x in e.payload["data"]} if e.ok else {}; D = self.dify.listing()
            done = lambda d: (n := known.get(d["id"])) is not None and n.get("active", True) and n.get("revision") == d["revision"] and n["title"] == d["title"]
            s.update(documents=len(D), ready_ids={d["id"] for d in D if done(d)}); s["ready_count"] = len(s["ready_ids"]); fare = [d for d in D if not done(d)]
            while fare:
                fare.sort(key=lambda d: d["id"] not in self.before); d = fare.pop(0); s.update(phase="builds", now_at=d["title"]); P = self.dify.passages(d)       # first the documents of the question being asked
                base = {"id": d["id"], "title": d["title"], "text": "\n".join(P)[:PAGES]}
                o = self.dify.original(d) if self.reads and P else None; k = 0
                while k < max(1, len(P)):
                    step = TOGETHER_RE if o else LOTTO; end = k + step >= len(P); s["now_at"] = f"{d['title']} ({min(k + step, len(P))}/{len(P)})"; self._send({**base, "passages": P[k:k + step], "append": k > 0, **({"original": o} if o else {}), **({"revision": d["revision"]} if end else {"complete": False} if self.full else {})}); k += step; o = None
                s["ready_ids"].add(d["id"]); s["ready_count"] += 1
            alive = {d["id"] for d in D}
            for n in known.values():                                                  # removed from Dify: they are not deleted, but no longer count
                if n["id"] not in alive and n.get("active") and str(n.get("revision") or "").startswith(MARK): self._send({"id": n["id"], "title": n["title"], "names": n.get("names") or [], "revision": n["revision"], "active": False})
            s.update(phase="ready", now_at="")
        except Exception as e:                                                       # noqa: BLE001 - it is tried again at the next round
            s.update(phase="error", now_at="", error=str(e)[:80] if isinstance(e, RuntimeError) else type(e).__name__)
        s["finished"] = time.monotonic()

    def _always(self, k: tuple) -> None:
        while _jobs.get(k) is self: self.round(); time.sleep(EVERY)


def start(eos: EosClient, app: str, dify: DifyDocuments) -> Job:
    """The worker of this configuration, started if it is not running yet. A new configuration of the same application stops the previous one."""
    k = (eos.url, app, str(dify.c.base_url))
    with _lock:
        w = _jobs.get(k)
        if w is None or w.eos._key != eos._key or w.dify.c.headers["authorization"] != dify.c.headers["authorization"]:
            _jobs.clear(); w = _jobs[k] = Job(eos, app, dify)
        if not w.alive: w.alive = True; threading.Thread(target=w._always, args=(k,), daemon=True).start()
    return w


def wait_for(w: Job, sources: Iterable[str], seconds: float = 10.0) -> List[str]:
    """Gives priority to the documents of the question and waits for them a short while; then a warning says what is still missing."""
    ids = {str(x) for x in sources if x}; w.before |= ids; end = time.monotonic() + seconds
    while time.monotonic() < end:
        s = w.state
        if s["phase"] in ("ready", "error") or (s["phase"] == "builds" and ids <= s["ready_ids"]): break
        time.sleep(.2)
    s = w.state
    return [f"plugin:graph_not_updated:{s['error']}"] if s["phase"] == "error" else [] if s["phase"] == "ready" or (ids and ids <= s["ready_ids"]) else [f"plugin:graph_building:{s['ready_count']}/{s['documents']}"]
