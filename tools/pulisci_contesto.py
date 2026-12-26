from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import servizio
from eos_core.client import ErroreIndirizzo
from tools import base


class PulisciContesto(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c = tool_parameters, base.credenziali(self)
        (spento, q), lingua, righe = base.scelta(self, p), p.get("lingua") or "en", base.righe(p)
        r = {"tieni": list(range(len(righe))), "tolti": [], "pulito": False, "errore": "eos_off" if spento else ""}
        if not spento:
            try: r = servizio.pulisci(base.eos(c), q, righe, base.testo(p, "alla_data"))
            except ErroreIndirizzo as e: r["errore"] = str(e)
        t = servizio.tolti_in_chat(r, len(righe), lingua); D = [righe[i] for i in r["tieni"]]
        fuori = [{"title": x["titolo"], "text": x["testo"], "reason": x["motivo"]} for x in r["tolti"]]
        yield self.create_text_message(t or ("Il contesto non è stato pulito: " if lingua == "it" else "The context was not cleaned: ") + r["errore"] if t or r["errore"] else "Tutti i brani restano." if lingua == "it" else "Every passage stays.")
        yield self.create_json_message({"pulito": r["pulito"], "errore": r["errore"], "tolti": fuori, "restano": len(D)})
        yield from base.variabili(self, {"documenti": D, "documenti_tolti": fuori, "tolti": len(fuori), "pulito": r["pulito"], "riepilogo": t, "errore": r["errore"]})
