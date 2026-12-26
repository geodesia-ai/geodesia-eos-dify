from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import in_rete, servizio, vista
from eos_core.client import ErroreIndirizzo, Esito
from eos_core.documenti import DocumentiNonValidi
from tools import base


class VerificaRisposta(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c = tool_parameters, base.credenziali(self)
        (spento, q), a, lingua, docs, giro = base.scelta(self, p), base.testo(p, "risposta"), p.get("lingua") or "en", [], 0
        if spento:                                               # EOS non si chiama, nulla si registra: la risposta passa com'è, detta «non controllata»
            v = vista.spento(q, a, lingua); yield self.create_text_message(v["messaggio"]); yield self.create_json_message({"azione": v["azione"], "verificato": False, "errore": v["motivo"]})
            yield from base.variabili(self, {**dict.fromkeys(("correzioni", "risposta_sicura", "pannello", "pannello_id", "riepilogo", "evidenziata", "prompt_corretto", "prompt_inviato", "sufficienza", "in_rete", "valutazione", "ricevuta"), ""), **dict.fromkeys(("smentite", "non_verificate", "sostenute"), 0),
                                             "azione": v["azione"], "consegnabile": False, "da_riscrivere": False, "documenti_dal_grafo": [], "risposta_consegna": a, "stato": vista.stato(v, lingua, str(p.get("scelta_in_chat")).lower() == "true"), "verificato": False, "errore": v["motivo"]}); return
        fondo, rete = base.opzioni(self, p, c)
        try:
            docs, eos = base.documenti(p), base.eos(c); reg = base.registra(c, eos, docs)
            try: giro = int(float(p.get("giro") or 0))
            except (TypeError, ValueError): giro = 0
            v = servizio.valuta_e_mostra(eos, servizio.corpo_valuta(q, docs, a, app=base.app(c), as_of=base.testo(p, "alla_data"), caso=base.testo(p, "caso"), giro=giro, a_fondo=fondo)) if a.strip() else vista.costruisci(Esito(False, codice="answer_required", messaggio="The answer is empty."), q, docs, a)
        except (DocumentiNonValidi, ErroreIndirizzo) as e: v, reg = vista.costruisci(Esito(False, codice="invalid_input", messaggio=str(e)), q, docs, a), []
        v["avvisi"] += reg
        n = v["conteggi"]; rifare = v["azione"] != vista.NON_VERIFICATO and (n["blocked"] > 0 or v["azione"] == "REGENERATE" or any(f.get("altra_fonte") for f in v["frasi"]))
        if rete and a.strip(): v["in_rete"] = in_rete.rimandato() if rifare and giro == 0 else in_rete.chiedi(eos, q, a)        # dopo il giudizio sui documenti, che non cambia
        try: i, u = servizio.pubblica(self.session.storage, v, c.get("pannello_url") or "", "flusso", base.giorni(c))
        except Exception as e: i, u = "", ""; v["avvisi"].append(f"plugin:pannello_non_salvato:{type(e).__name__}")       # il giudizio vale anche senza pannello
        G = servizio.dal_grafo(eos, base.app(c), [f["testo"] for f in v["frasi"] if f["stato"] == "blocked" or f.get("altra_fonte")][:10] + v["mancanti"][:5] + [q], q, docs, base.testo(p, "alla_data")) if rifare and giro == 0 else []
        k = "\n\n".join(x for x in (servizio.correzioni(v, lingua), servizio.brani_in_testo(G, lingua)) if x)
        r = vista.riepilogo(v, lingua, u); in_linea = in_rete.in_chat(v["in_rete"], lingua, vista._md, lambda s, x: f"[{s}](<{x}>)" if x and not set(x) & set("<> \n") else s) if v.get("in_rete") else ""; r += "\n\n" + in_linea if in_linea else ""; ok = v["azione"] != vista.NON_VERIFICATO
        yield self.create_text_message(r)
        yield self.create_json_message({k: v[k] for k in v if k != "documenti"} | {"pannello": u})
        yield from base.variabili(self, {"azione": v["azione"], "consegnabile": v["pulita"], "smentite": n["blocked"], "non_verificate": n["unverified"], "sostenute": n["verified"], "da_riscrivere": rifare, "documenti_dal_grafo": G,
                                         "correzioni": k, "risposta_sicura": v["risposta_sicura"], "risposta_consegna": servizio.consegna(v, lingua), "pannello": u, "pannello_id": i, "riepilogo": "---\n\n" + r, "in_rete": in_linea, "stato": vista.stato(v, lingua, str(p.get("scelta_in_chat")).lower() == "true"), "evidenziata": vista.evidenziata(v), "prompt_corretto": v["prompt_corretto"], "prompt_inviato": vista.prompt_inviato(k, v["prompt_corretto"], lingua), "sufficienza": vista.riga_sufficienza(v, lingua),
                                         "valutazione": v["valutazione"], "ricevuta": v["ricevuta"], "verificato": ok, "errore": "" if ok else v["motivo"]})
