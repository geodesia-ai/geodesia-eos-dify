from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core.client import AddressError, Outcome
from eos_core.documents import InvalidDocuments
from tools import base


class CorrectPrompt(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, m = tool_parameters, base.text(tool_parameters, "prompt_template")
        try:
            docs = base.documents(p)
            if m.count("{{CONTEXT}}") != 1: e = Outcome(False, code="invalid_template", message="The prompt must contain {{CONTEXT}} exactly once.")
            elif not docs: e = Outcome(False, code="no_documents", message="No documents.")
            else: e = base.eos(base.credentials(self)).correct({"prompt_template": m, "context": [{k: d[k] for k in ("text", "title", "label") if k in d} for d in docs], "answer": base.text(p, "answer")})
        except (InvalidDocuments, AddressError) as x: e = Outcome(False, code="invalid_input", message=str(x))
        if e.ok and not isinstance(e.payload.get("corrected_prompt"), str): e = Outcome(False, e.state, code="eos_malformed", message="EOS reply without a corrected prompt")
        t = e.payload["corrected_prompt"] if e.ok else ""
        yield self.create_text_message(t or f"Not verified: {e.message}")
        yield self.create_json_message(e.payload if e.ok else {"error": e.code, "message": e.message})
        yield from base.variables(self, {"corrected_prompt": t or m, "modified": e.ok and e.payload.get("modified") is True, "verified": e.ok, "error": e.code})
