from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core.client import AddressError, Outcome
from eos_core.release import newer_release, update_line
from tools import base


class EosStatus(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        try: eos = base.eos(base.credentials(self)); p, e = eos.ready(), eos.capabilities()
        except AddressError as x: p = e = Outcome(False, code="invalid_input", message=str(x))
        d = e.payload if e.ok else {}; mod = d.get("modules") if isinstance(d.get("modules"), dict) else {}
        acc = sorted(k for k, m in mod.items() if isinstance(m, dict) and m.get("present") and m.get("default") != "off")
        new = newer_release("dify")
        yield self.create_text_message(("EOS is ready.\nModules: " + ", ".join(acc) + f"\nMemory: {'on' if d.get('memory') else 'off'} · archive: {'on' if d.get('store') else 'off'}" if p.ok and e.ok else f"EOS is not available: {(e if not e.ok else p).message}") + update_line("dify", new))
        yield self.create_json_message({"ready": p.ok, "capabilities": d, "error": e.code or p.code, "update": new})
        yield from base.variables(self, {"ready": p.ok, "memory": d.get("memory") is True, "archive": d.get("store") is True, "modules": acc, "verified": p.ok and e.ok, "error": e.code or p.code})
