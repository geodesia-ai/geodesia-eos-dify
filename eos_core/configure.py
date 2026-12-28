"""One configuration only: the native Dify form ("Plugins → Geodesia EOS"). The tools copy it into the storage of the plugin, inside the Dify server,
so the graph pages do not ask again for address and keys (which never go back to the browser)."""
from __future__ import annotations
import json
from typing import Any, List
from . import registry
from .client import EosClient

FIELDS = ("eos_url", "eos_key", "dify_url", "dify_key", "application")
DIFY = "http://nginx/v1"


def saved(storage: Any) -> dict:
    try: x = json.loads(storage.get("config")) if storage.exist("config") else {}
    except Exception: return {}                                                         # noqa: BLE001 - without storage the pages use the endpoint settings
    return {k: v for k, v in x.items() if k in FIELDS and isinstance(v, str) and v} if isinstance(x, dict) else {}


def ricopia(modules: Any, storage: Any) -> dict:
    c = dict(modules or {}); n = {k: str(c[k]) for k in FIELDS if c.get(k)}
    try:
        if n != saved(storage): storage.set("config", json.dumps(n).encode())
    except Exception: pass                                                              # noqa: BLE001 - only the pages need it: the check goes on
    return c


def eos(c: dict, **k) -> EosClient: return EosClient(c.get("eos_url") or "", c.get("eos_key") or "", **k)


def dify(c: dict) -> registry.DifyDocuments: return registry.DifyDocuments(c.get("dify_url") or DIFY, c.get("dify_key") or "")


def try_it(c: dict) -> List[str]:
    """The problems, in order, in the words of the person who has to fix them; none = everything is connected."""
    from .service import application
    try: e = eos(c, timeout=20, attempts=1)
    except ValueError as x: return [f"EOS address: {x}"]
    r = e.capabilities()                                                                    # this one asks for the key: /ready does not, so it would not be enough
    if not r.ok: return [f"EOS address: nobody answers at {e.url} ({r.code})" if r.state == 0 else f"EOS key: refused by EOS ({r.code})" if r.state in (401, 403) else f"EOS: {r.message} ({r.code})"]
    r = e.call("GET", "/v2/knowledge/documents", params={"application": application(c.get("application"))}, timeout=20)
    if not r.ok and not (r.code == "store_disabled" and "no memory for this application" in r.message): return ["EOS graph: this EOS has no graph; EOS 1.5 or newer with the memory on is needed" + f" ({r.code})"]
    if not c.get("dify_key"): return ["Dify Knowledge API key: missing; it is needed to build the graph from your documents"]
    try: dify(c).c.get("/datasets", params={"page": 1, "limit": 1}).raise_for_status()
    except Exception as x: return [f"Dify Knowledge API key or address: Dify did not accept them ({type(x).__name__})"]           # noqa: BLE001
    return []
