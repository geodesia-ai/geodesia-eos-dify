from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import servizio
from eos_core.client import ErroreIndirizzo, Esito
from tools import base

COSA = {"conflitti": "conflicts", "proposte": "proposals", "storia": "commits", "debito": "debt"}


class MemoriaERicevute(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c, cosa = tool_parameters, base.credenziali(self), tool_parameters.get("cosa") or "conflitti"
        el, ric, integra, firma, dati = [], "", False, False, None
        try:
            eos = base.eos(c)
            if cosa == "ricevuta":
                i = base.testo(p, "valutazione").strip(); e = eos.valutazione(i) if i else Esito(False, codice="evaluation_required", messaggio="The evaluation ID is required.")
                if e.ok and isinstance(e.dati.get("receipt"), dict):
                    r = e.dati["receipt"]; ric = str(r.get("receipt_id") or ""); k = eos.verifica_ricevuta(r)
                    integra, firma = k.ok and k.dati.get("hash_valid") is True, k.ok and k.dati.get("signature_valid") is True; dati = {"ricevuta": e.dati, "controllo": k.dati if k.ok else {"errore": k.codice}}
                elif e.ok: e = Esito(False, e.stato, codice="eos_malformed", messaggio="no receipt in the reply")
                t = f"Receipt {ric}\nIntact: {'yes' if integra else 'no'} · valid signature: {'yes' if firma else 'no'} · status: {e.dati.get('status')}\nThe receipt proves that the record has not changed, not that it is true." if e.ok else ""
            else:
                e = eos.conoscenza(COSA.get(cosa, "conflicts"), servizio.applicazione(p.get("applicazione")) if p.get("applicazione") else base.app(c)); dati = e.dati
                el = [x for x in ((e.dati.get("reviews") if cosa == "debito" else e.dati.get("data")) or []) if isinstance(x, dict)] if e.ok else []
                def riga(x: dict) -> str:
                    a, b = (x.get(k) if isinstance(x.get(k), dict) else {} for k in ("a", "b"))
                    return f"{x.get('relation') or x.get('operation') or x.get('kind') or x.get('reason') or ''} · {x.get('status') or x.get('created_at') or ''}" + (f"\n  A: «{str(a.get('quote', ''))[:200]}»\n  B: «{str(b.get('quote', ''))[:200]}»" if a or b else "")
                t = "\n".join("- " + riga(x) for x in el[:20]) or "Nothing to show."
        except ErroreIndirizzo as x: e, t = Esito(False, codice="invalid_input", messaggio=str(x)), ""
        yield self.create_text_message(t if e.ok else f"Not available: {e.messaggio} ({e.codice})")
        yield self.create_json_message(dati if e.ok and isinstance(dati, dict) else {"errore": e.codice, "messaggio": e.messaggio})
        yield from base.variabili(self, {"numero": len(el), "elementi": el[:50], "ricevuta": ric, "integra": integra, "firma_valida": firma, "verificato": e.ok, "errore": e.codice})
