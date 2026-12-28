from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import service
from eos_core.client import AddressError
from tools import base


class CleanContext(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c = tool_parameters, base.credentials(self)
        (is_off, q), rows = base.choice(self, p), base.rows(p)
        r = {"keep": list(range(len(rows))), "removed": [], "cleaned": False, "error": "eos_off" if is_off else ""}
        if not is_off:
            try: r = service.clean_up(base.eos(c), q, rows, base.text(p, "as_of"))
            except AddressError as e: r["error"] = str(e)
        t = service.removed_in_chat(r, len(rows)); D = [rows[i] for i in r["keep"]]
        outside = [{"title": x["title"], "text": x["text"], "reason": x["reason"]} for x in r["removed"]]
        yield self.create_text_message(t or "The context was not cleaned: " + r["error"] if t or r["error"] else "Every passage stays.")
        yield self.create_json_message({"cleaned": r["cleaned"], "error": r["error"], "removed": outside, "remaining": len(D)})
        yield from base.variables(self, {"documents": D, "removed_documents": outside, "removed": len(outside), "cleaned": r["cleaned"], "report": t, "error": r["error"]})
