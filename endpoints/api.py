import json
from collections.abc import Mapping
from typing import Any

from dify_plugin import Endpoint
from werkzeug import Request, Response

from eos_core import archivio, chat, configura, esempi, registro, servizio, sicurezza
from eos_core.client import EosClient, ErroreIndirizzo
from eos_core.documenti import DocumentiNonValidi, leggi_documenti

MAX_CORPO = 5 * 1024 * 1024
LIMITI = {"pannello": sicurezza.Limite(240, 60), "laboratorio": sicurezza.Limite(30, 60), "chat": sicurezza.Limite(20, 60), "altro": sicurezza.Limite(240, 60)}


class Rifiuto(Exception):
    def __init__(self, stato: int, messaggio: str): self.stato, self.messaggio = stato, messaggio


def rispondi(d: Any, stato: int = 200) -> Response:
    return Response(json.dumps(d, ensure_ascii=False).encode("utf-8", "replace"), status=stato, content_type="application/json; charset=utf-8", headers=dict(sicurezza.INTESTAZIONI))


def _t(d: dict, k: str, n: int) -> str:
    v = d.get(k)
    if v is None: return ""
    if not isinstance(v, str) or len(v) > n: raise Rifiuto(400, f"invalid field: {k}")
    return v


class Api(Endpoint):
    def _invoke(self, r: Request, values: Mapping, settings: Mapping) -> Response:
        try: return self._smista(r, values.get("azione", ""), settings)
        except Rifiuto as e: return rispondi({"messaggio": e.messaggio}, e.stato)
        except (DocumentiNonValidi, ErroreIndirizzo) as e: return rispondi({"messaggio": str(e)}, 400)
        except Exception as e: return rispondi({"messaggio": f"internal error ({type(e).__name__})"}, 500)       # mai il testo dell'eccezione: può contenere dati

    def _smista(self, r: Request, az: str, s: Mapping) -> Response:
        s = {**s, **configura.salvata(self.session.storage)}            # stessa configurazione degli strumenti
        f = {"pannello": self._pannello, "chat": self._chat, "laboratorio": self._laboratorio, "esempi": self._esempi, "memoria": self._memoria, "rivedi": self._rivedi, "cruscotto": self._cruscotto, "sapere": self._sapere, "domande": self._domande, "costruzione": self._costruzione}.get(az)
        if f is None: raise Rifiuto(404, "not found")
        if not LIMITI.get(az, LIMITI["altro"]).passa(): raise Rifiuto(429, "too many requests")
        if (r.mimetype or "").lower() != "application/json": raise Rifiuto(415, "application/json is required")
        if r.content_length is None or r.content_length > MAX_CORPO: raise Rifiuto(413, "request too large")
        try: d = json.loads(r.get_data())
        except (ValueError, RecursionError): raise Rifiuto(400, "invalid JSON") from None
        if not isinstance(d, dict): raise Rifiuto(400, "invalid JSON")
        return f(d, s)

    def _eos(self, s: Mapping, **k) -> EosClient: return EosClient(s.get("eos_url") or "", s.get("eos_key") or "", **k)

    def _pannello(self, d, s):
        i = _t(d, "id", 64)
        if not sicurezza.RE_ID.match(i): raise Rifiuto(400, "invalid link")
        v = archivio.Archivio(self.session.storage).carica(i)
        if v is None: raise Rifiuto(404, "panel not found or expired")
        return rispondi(v)

    def _esempi(self, d, s): return rispondi({"esempi": esempi.ESEMPI})

    def _laboratorio(self, d, s):
        q = _t(d, "domanda", 4000).strip(); a = _t(d, "risposta", 60000); g = d.get("documenti")
        if not q or not isinstance(g, list) or not 0 < len(g) <= 20: raise Rifiuto(400, "a question and 1 to 20 documents are required")
        docs = leggi_documenti([{"text": _t(x, "testo", 200000), "title": _t(x, "titolo", 1000), "valid_from": _t(x, "valido_dal", 10), "valid_to": _t(x, "valido_al", 10), "version": _t(x, "versione", 100), "source_id": _t(x, "fonte", 200)} for x in g if isinstance(x, dict)])
        # niente memoria: una prova del laboratorio non deve sporcare ciò che EOS ricorda delle fonti vere
        v = servizio.valuta_e_mostra(self._eos(s), servizio.corpo_valuta(q, docs, a, memoria=False, as_of=_t(d, "alla_data", 10)))
        servizio.pubblica(self.session.storage, v, "", "laboratorio", 7)
        return rispondi(v)

    def _memoria(self, d, s):
        app = (_t(d, "applicazione", 64) or servizio.applicazione(s.get("applicazione")))
        if not servizio.RE_APP.match(app): raise Rifiuto(400, "invalid application name")
        eos, out = self._eos(s, tentativi=1), {}
        for k, c in (("conflitti", "conflicts"), ("proposte", "proposals"), ("storia", "commits")):
            e = eos.conoscenza(c, app, limit=50); x = e.dati.get("data") if e.ok else None
            out[k] = {"dati": [y for y in x if isinstance(y, dict)] if isinstance(x, list) else [], "errore": "" if e.ok else f"{e.messaggio} ({e.codice})"}
        return rispondi(out)

    def _sapere(self, d, s):
        """La conoscenza: niente = soggetti e argomenti; documento + argomento, cerca, brano = le affermazioni o il testo da cui vengono."""
        b = d.get("brano"); p = {k: v for k, v in (("documento", _t(d, "documento", 256)), ("argomento", _t(d, "argomento", 200)), ("cerca", _t(d, "cerca", 200)), ("brano", b if isinstance(b, int) and not isinstance(b, bool) and b > 0 else 0)) if v}
        e = self._eos(s, tentativi=1).sapere(servizio.applicazione(s.get("applicazione")), **p)
        if not e.ok: raise Rifiuto(404 if e.stato == 404 else 502, "not found" if e.stato == 404 else f"{e.messaggio} ({e.codice})")
        return rispondi(e.dati)

    def _rivedi(self, d, s):
        dec, nome, mot, app, i = _t(d, "decisione", 20), _t(d, "nome", 60).strip(), _t(d, "motivo", 500).strip(), (_t(d, "applicazione", 64) or servizio.applicazione(s.get("applicazione"))), _t(d, "id", 200)
        if dec not in ("APPROVE", "REJECT") or not nome or not mot or not i or not servizio.RE_APP.match(app): raise Rifiuto(400, "name, reason and decision are required")
        e = self._eos(s, tentativi=1).rivedi(i, {"decision": dec, "rationale": mot, "reviewer": {"kind": "human", "id": nome}, "application": app})
        if not e.ok: raise Rifiuto(502 if e.stato in (0, 401, 403) or e.stato >= 500 else 409, f"{e.messaggio} ({e.codice})")
        return rispondi({"fatto": True})

    def _cruscotto(self, d, s):
        righe = archivio.Archivio(self.session.storage).indice(); c = archivio.cruscotto(righe)
        for x in c["righe"] + c["senza_fonti"]: x["collegamento"] = x["id"]
        return rispondi(c)

    def _costruzione(self, d, s):
        """Accende il lavoratore del grafo, se la configurazione c'è, e ne mostra lo stato con i documenti di EOS."""
        if not s.get("eos_url") or not s.get("dify_chiave"): return rispondi({"fase": "da_configurare", "documenti": []})
        eos = self._eos(s, tentativi=1); app = servizio.applicazione(s.get("applicazione")); w = registro.avvia(eos, app, configura.dify(s)).stato
        e = eos.chiama("GET", "/v2/knowledge/documents", parametri={"application": app}, timeout=15); D = [x for x in e.dati["data"] if x.get("active", True)] if e.ok else []
        return rispondi({k: w[k] for k in ("fase", "ora", "errore", "pronti")} | {"totale": w["documenti"], "documenti": [{"titolo": x["title"], "brani": x.get("passages", 0), "nomi": x.get("recognised_names", [])[:8], "pronto": bool(x.get("revision"))} for x in D[:500]]})

    def _domande(self, d, s): return rispondi({"domande": [x.strip()[:300] for x in str(s.get("domande") or "").split("|") if x.strip()][:6]})

    def _chat(self, d, s):
        q = _t(d, "domanda", 4000).strip(); a = s.get("app"); app = a.get("app_id") if isinstance(a, dict) else None
        if not q: raise Rifiuto(400, "empty question")
        if not app: raise Rifiuto(503, "no Dify app selected in the endpoint settings")
        g = chat.flusso(lambda: self.session.app.chat.invoke(app_id=app, query=q, inputs={"eos": d.get("eos") != "no"}, response_mode="streaming", conversation_id=_t(d, "conversazione", 64)), archivio.Archivio(self.session.storage))
        return Response(g, content_type="text/event-stream; charset=utf-8", headers=dict(sicurezza.INTESTAZIONI) | {"X-Accel-Buffering": "no"})
