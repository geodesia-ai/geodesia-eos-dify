from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import servizio, vista
from eos_core.client import ErroreIndirizzo, Esito
from eos_core.documenti import DocumentiNonValidi
from tools import base


class ControllaContesto(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c = tool_parameters, base.credenziali(self)
        (spento, q), lingua = base.scelta(self, p), p.get("lingua") or "en"
        if spento:
            m = vista.T.get(lingua, vista.T["en"])["off"]; yield self.create_text_message(m); yield self.create_json_message({"azione": vista.SPENTO, "verificato": False, "errore": "eos_off"})
            yield from base.variabili(self, {"documenti_dal_grafo": [], "basta": False, "azione": vista.SPENTO, "mancanti": [], "ricerche": [], "nuova_ricerca": q, "istruzioni_nascoste": False, "documenti_sospetti": [], "riepilogo": "", "verificato": False, "errore": "eos_off"}); return
        prima = Esito(False, codice="not_run")
        try:
            docs, eos = base.documenti(p), base.eos(c); reg = base.registra(c, eos, docs)
            if not docs: val, av = Esito(True, 200, {"object": "eos.evaluation", "recommendation": {"action": "RETRIEVE", "reason": "no_documents", "flagged": True, "status": "OK"}, "sufficiency": {"status": "insufficient"}}), ["plugin:nessun_documento"]
            else:
                corpo = servizio.corpo_valuta(q, docs, app=base.app(c), as_of=base.testo(p, "alla_data"))
                with ThreadPoolExecutor(2) as ex:                        # EOS ha 4 posti: le due letture insieme dimezzano l'attesa
                    f = ex.submit(servizio.controlla, eos, q, docs, base.testo(p, "istruzioni"), base.testo(p, "alla_data")); (val, av), prima = servizio.valuta(eos, corpo), f.result(); av = av + reg
        except (DocumentiNonValidi, ErroreIndirizzo) as e: val, av = Esito(False, codice="invalid_input", messaggio=str(e)), []
        r, L, G = servizio.esito_contesto(val, av, prima), vista.T.get(lingua, vista.T["en"]), []
        if val.ok and docs and not r["basta"]: G = servizio.dal_grafo(eos, base.app(c), r["mancanti"][:6] + r["ricerche"][:4] + [q], q, docs, base.testo(p, "alla_data"), 10)
        t = [L["ctx_ACCEPT"] if r["basta"] else L[r["azione"]] if r["azione"] != "ACCEPT" else L["REVIEW"]]
        if val.messaggio: t.append(val.messaggio)
        if r["mancanti"]: t.append(L["manca"] + ":\n" + "\n".join("- " + x for x in r["mancanti"]))
        if r["ricerche"]: t.append(L["cerca"] + ":\n" + "\n".join("- " + x for x in r["ricerche"]))
        if r["istruzioni_nascoste"]: t.append(("⚠️ Istruzioni nascoste nei documenti: " if lingua == "it" else "⚠️ Hidden instructions in documents: ") + ", ".join(str(i + 1) for i in r["sospetti"]))
        elif not r["controllo_istruzioni"]: t.append("Ricerca di istruzioni nascoste: non eseguita." if lingua == "it" else "Search for hidden instructions: not run.")
        yield self.create_text_message("\n\n".join(t))
        yield self.create_json_message({**r, "verificato": val.ok, "errore": val.codice, "valutazione": val.dati if val.ok else None, "prima_della_risposta": prima.dati if prima.ok else None})
        yield from base.variabili(self, {"documenti_dal_grafo": G, "basta": r["basta"], "azione": r["azione"], "mancanti": r["mancanti"], "ricerche": r["ricerche"], "nuova_ricerca": " ".join(r["ricerche"][:2]) or q, "istruzioni_nascoste": r["istruzioni_nascoste"],
                                         "documenti_sospetti": r["sospetti"], "riepilogo": f"---\n\n**{L['basta_t']}**\n\n" + "\n\n".join(x for x in (vista.riga_sufficienza(vista.costruisci(val, q, [], ""), lingua), L["aggiunti"].format(len(G)) if G else "", vista.bottoni_ricerca(r["ricerche"], lingua) if not r["basta"] else "") if x), "verificato": val.ok, "errore": val.codice})
