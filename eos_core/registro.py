"""Il grafo si costruisce da solo: ogni documento delle basi di conoscenza di Dify entra intero nel grafo di EOS (titolo, nomi, brani -> frasi e affermazioni).
Un solo lavoratore in sottofondo per configurazione: parte alla prima domanda o aprendo le pagine, poi riguarda ogni minuto. Nuovi, cambiati e tolti si aggiornano da soli.
Non solleva mai: un problema diventa uno stato e un avviso."""
from __future__ import annotations
import threading, time
from typing import Iterable, List, Optional
import httpx
from .client import EosClient, controlla_indirizzo

OGNI, LOTTO, PAGINE, SEGNO = 60.0, 50, 20000, "dify:"
_serratura = threading.Lock(); _lavori: dict = {}


class DifyDocumenti:
    """Lettura delle basi di conoscenza con la «Knowledge API key» di Dify."""
    def __init__(self, url: str, chiave: str, transport: Optional[httpx.BaseTransport] = None):
        self.c = httpx.Client(base_url=controlla_indirizzo(url), headers={"Authorization": "Bearer " + (chiave or "").strip()}, timeout=20, trust_env=False, transport=transport)

    def _pagine(self, via: str):
        p = 1
        while True:
            r = self.c.get(via, params={"page": p, "limit": 100}); r.raise_for_status(); d = r.json(); yield from d["data"]
            if not d.get("has_more"): return
            p += 1

    def elenco(self) -> List[dict]:
        """[{id, title, revision, base, doc}]: l'identificativo è lo stesso che accompagna i brani (documenti.py): il metadato fonte/source_id, altrimenti quello di Dify."""
        out: dict = {}
        for b in self._pagine("/datasets"):
            for x in self._pagine(f"/datasets/{b['id']}/documents"):
                if x.get("indexing_status") != "completed" or x.get("archived") or x.get("enabled") is False: continue
                m = {str(k.get("name")).lower(): k.get("value") for k in x.get("doc_metadata") or [] if k.get("value")}
                i = str(m.get("source_id") or m.get("id_fonte") or m.get("fonte") or x["id"])[:256]; d = out.setdefault(i, {"id": i, "title": str(m.get("title") or m.get("titolo") or x["name"])[:512], "parti": []})
                d["parti"].append((b["id"], x["id"], f"{x.get('word_count')}:{x.get('tokens')}"))            # la stessa fonte può stare in più documenti (articoli di una legge)
        for d in out.values(): d["revision"] = (SEGNO + ",".join(sorted(p[2] for p in d["parti"])))[:200]
        return list(out.values())

    def brani(self, d: dict) -> List[str]:
        return [y["content"][:50000] for b, x, _ in d["parti"] for y in self._pagine(f"/datasets/{b}/documents/{x}/segments") if y.get("enabled", True) and str(y.get("content") or "").strip()]


class Lavoro:
    def __init__(self, eos: EosClient, app: str, dify: DifyDocumenti):
        self.eos, self.app, self.dify, self.prima, self.vivo = eos, app, dify, set(), False
        self.stato: dict = {"fase": "in_attesa", "documenti": 0, "pronti": 0, "ora": "", "errore": "", "pronti_id": set(), "finito": 0.0}

    intero = True

    def _manda(self, d: dict) -> None:
        r = self.eos.chiama("PUT", "/v2/knowledge/documents", {"application": self.app, "documents": [d]}, timeout=120)
        if r.codice == "unknown_field" and "complete" in d: self.intero = False; return self._manda({k: x for k, x in d.items() if k != "complete"})      # EOS che non sa tenere il testo vecchio fino all'ultimo pezzo
        if not r.ok: raise RuntimeError(r.codice)

    def giro(self) -> None:
        """Una passata completa. La versione si scrive solo con l'ultimo lotto: un documento interrotto a metà risulta non finito e si riprende."""
        s = self.stato
        try:
            s.update(fase="legge", errore=""); e = self.eos.chiama("GET", "/v2/knowledge/documents", parametri={"application": self.app}, timeout=30)
            if not e.ok and e.codice != "store_disabled": raise RuntimeError(e.codice)     # store_disabled = applicazione ancora senza grafo: è la prima volta
            noti = {x["id"]: x for x in e.dati["data"]} if e.ok else {}; D = self.dify.elenco()
            fatto = lambda d: (n := noti.get(d["id"])) is not None and n.get("active", True) and n.get("revision") == d["revision"] and n["title"] == d["title"]
            s.update(documenti=len(D), pronti_id={d["id"] for d in D if fatto(d)}); s["pronti"] = len(s["pronti_id"]); fare = [d for d in D if not fatto(d)]
            while fare:
                fare.sort(key=lambda d: d["id"] not in self.prima); d = fare.pop(0); s.update(fase="costruisce", ora=d["title"]); P = self.dify.brani(d)       # prima i documenti della domanda in corso
                base = {"id": d["id"], "title": d["title"], "text": "\n".join(P)[:PAGINE]}
                for k in range(0, max(1, len(P)), LOTTO):
                    fine = k + LOTTO >= len(P); s["ora"] = f"{d['title']} ({min(k + LOTTO, len(P))}/{len(P)})"; self._manda({**base, "passages": P[k:k + LOTTO], "append": k > 0, **({"revision": d["revision"]} if fine else {"complete": False} if self.intero else {})})
                s["pronti_id"].add(d["id"]); s["pronti"] += 1
            vivi = {d["id"] for d in D}
            for n in noti.values():                                                  # tolti da Dify: non si cancellano, ma non contano più
                if n["id"] not in vivi and n.get("active") and str(n.get("revision") or "").startswith(SEGNO): self._manda({"id": n["id"], "title": n["title"], "names": n.get("names") or [], "revision": n["revision"], "active": False})
            s.update(fase="pronto", ora="")
        except Exception as e:                                                       # noqa: BLE001 - si riprova al giro dopo
            s.update(fase="errore", ora="", errore=str(e)[:80] if isinstance(e, RuntimeError) else type(e).__name__)
        s["finito"] = time.monotonic()

    def _sempre(self, k: tuple) -> None:
        while _lavori.get(k) is self: self.giro(); time.sleep(OGNI)


def avvia(eos: EosClient, app: str, dify: DifyDocumenti) -> Lavoro:
    """Il lavoratore di questa configurazione, acceso se non lo è già. Una configurazione nuova della stessa applicazione spegne quella di prima."""
    k = (eos.url, app, str(dify.c.base_url))
    with _serratura:
        w = _lavori.get(k)
        if w is None or w.eos._chiave != eos._chiave or w.dify.c.headers["authorization"] != dify.c.headers["authorization"]:
            _lavori.clear(); w = _lavori[k] = Lavoro(eos, app, dify)
        if not w.vivo: w.vivo = True; threading.Thread(target=w._sempre, args=(k,), daemon=True).start()
    return w


def aspetta(w: Lavoro, fonti: Iterable[str], secondi: float = 10.0) -> List[str]:
    """Dà precedenza ai documenti della domanda e li aspetta per poco; poi un avviso dice che cosa manca ancora."""
    ids = {str(x) for x in fonti if x}; w.prima |= ids; fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        s = w.stato
        if s["fase"] in ("pronto", "errore") or (s["fase"] == "costruisce" and ids <= s["pronti_id"]): break
        time.sleep(.2)
    s = w.stato
    return [f"plugin:grafo_non_aggiornato:{s['errore']}"] if s["fase"] == "errore" else [] if s["fase"] == "pronto" or (ids and ids <= s["pronti_id"]) else [f"plugin:grafo_in_costruzione:{s['pronti']}/{s['documenti']}"]
