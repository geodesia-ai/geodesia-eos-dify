from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core.client import ErroreIndirizzo, Esito
from eos_core.documenti import DocumentiNonValidi
from tools import base


class CorreggiPrompt(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, m = tool_parameters, base.testo(tool_parameters, "modello_prompt")
        try:
            docs = base.documenti(p)
            if m.count("{{CONTEXT}}") != 1: e = Esito(False, codice="invalid_template", messaggio="The prompt must contain {{CONTEXT}} exactly once.")
            elif not docs: e = Esito(False, codice="no_documents", messaggio="No documents.")
            else: e = base.eos(base.credenziali(self)).correggi({"prompt_template": m, "context": [{k: d[k] for k in ("text", "title", "label") if k in d} for d in docs], "answer": base.testo(p, "risposta")})
        except (DocumentiNonValidi, ErroreIndirizzo) as x: e = Esito(False, codice="invalid_input", messaggio=str(x))
        if e.ok and not isinstance(e.dati.get("corrected_prompt"), str): e = Esito(False, e.stato, codice="eos_malformed", messaggio="EOS reply without a corrected prompt")
        t = e.dati["corrected_prompt"] if e.ok else ""
        yield self.create_text_message(t or f"Non verificato: {e.messaggio}")
        yield self.create_json_message(e.dati if e.ok else {"errore": e.codice, "messaggio": e.messaggio})
        yield from base.variabili(self, {"prompt_corretto": t or m, "modificato": e.ok and e.dati.get("modified") is True, "verificato": e.ok, "errore": e.codice})
