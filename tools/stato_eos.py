from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core.client import ErroreIndirizzo, Esito
from tools import base


class StatoEos(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try: eos = base.eos(base.credenziali(self)); p, e = eos.pronto(), eos.capacita()
        except ErroreIndirizzo as x: p = e = Esito(False, codice="invalid_input", messaggio=str(x))
        d = e.dati if e.ok else {}; mod = d.get("modules") if isinstance(d.get("modules"), dict) else {}
        acc = sorted(k for k, m in mod.items() if isinstance(m, dict) and m.get("present") and m.get("default") != "off")
        yield self.create_text_message("EOS is ready.\nModules: " + ", ".join(acc) + f"\nMemory: {'on' if d.get('memory') else 'off'} · archive: {'on' if d.get('store') else 'off'}" if p.ok and e.ok else f"EOS is not available: {(e if not e.ok else p).messaggio}")
        yield self.create_json_message({"pronto": p.ok, "capacita": d, "errore": e.codice or p.codice})
        yield from base.variabili(self, {"pronto": p.ok, "memoria": d.get("memory") is True, "archivio": d.get("store") is True, "moduli": acc, "verificato": p.ok and e.ok, "errore": e.codice or p.codice})
