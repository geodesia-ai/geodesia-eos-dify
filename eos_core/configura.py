"""Una sola configurazione: il modulo nativo di Dify («Plugins → Geodesia EOS»). Gli strumenti la ricopiano nella memoria del plugin, dentro il server di Dify,
così le pagine del grafo non chiedono di nuovo indirizzo e chiavi (che non tornano mai al browser)."""
from __future__ import annotations
import json
from typing import Any, List
from . import registro
from .client import EosClient

CAMPI = ("eos_url", "eos_key", "dify_url", "dify_chiave", "applicazione")
DIFY = "http://nginx/v1"


def salvata(storage: Any) -> dict:
    try: x = json.loads(storage.get("config")) if storage.exist("config") else {}
    except Exception: return {}                                                         # noqa: BLE001 - senza memoria le pagine usano le impostazioni dell'endpoint
    return {k: v for k, v in x.items() if k in CAMPI and isinstance(v, str) and v} if isinstance(x, dict) else {}


def ricopia(moduli: Any, storage: Any) -> dict:
    c = dict(moduli or {}); n = {k: str(c[k]) for k in CAMPI if c.get(k)}
    try:
        if n != salvata(storage): storage.set("config", json.dumps(n).encode())
    except Exception: pass                                                              # noqa: BLE001 - serve solo alle pagine: la verifica va avanti
    return c


def eos(c: dict, **k) -> EosClient: return EosClient(c.get("eos_url") or "", c.get("eos_key") or "", **k)


def dify(c: dict) -> registro.DifyDocumenti: return registro.DifyDocumenti(c.get("dify_url") or DIFY, c.get("dify_chiave") or "")


def prova(c: dict) -> List[str]:
    """I problemi, in ordine, con le parole di chi deve risolverli; nessuno = tutto collegato."""
    from .servizio import applicazione
    try: e = eos(c, timeout=20, tentativi=1)
    except ValueError as x: return [f"EOS address: {x}"]
    r = e.capacita()                                                                    # chiede la chiave: /ready no, quindi non basterebbe
    if not r.ok: return [f"EOS address: nobody answers at {e.url} ({r.codice})" if r.stato == 0 else f"EOS key: refused by EOS ({r.codice})" if r.stato in (401, 403) else f"EOS: {r.messaggio} ({r.codice})"]
    r = e.chiama("GET", "/v2/knowledge/documents", parametri={"application": applicazione(c.get("applicazione"))}, timeout=20)
    if not r.ok and not (r.codice == "store_disabled" and "no memory for this application" in r.messaggio): return ["EOS graph: this EOS has no graph; EOS 1.5 or newer with the memory on is needed" + f" ({r.codice})"]
    if not c.get("dify_chiave"): return ["Dify Knowledge API key: missing; it is needed to build the graph from your documents"]
    try: dify(c).c.get("/datasets", params={"page": 1, "limit": 1}).raise_for_status()
    except Exception as x: return [f"Dify Knowledge API key or address: Dify did not accept them ({type(x).__name__})"]           # noqa: BLE001
    return []
