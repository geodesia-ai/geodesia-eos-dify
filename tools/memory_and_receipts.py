from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import service
from eos_core.client import AddressError, Outcome
from tools import base

WHAT = {"conflicts": "conflicts", "proposals": "proposals", "history": "commits", "debt": "debt"}


class MemoryAndReceipts(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c, what = tool_parameters, base.credentials(self), tool_parameters.get("what") or "conflicts"
        el, ric, intact, signature, payload = [], "", False, False, None
        try:
            eos = base.eos(c)
            if what == "receipt_id":
                i = base.text(p, "evaluation_id").strip(); e = eos.evaluation_id(i) if i else Outcome(False, code="evaluation_required", message="The evaluation ID is required.")
                if e.ok and isinstance(e.payload.get("receipt"), dict):
                    r = e.payload["receipt"]; ric = str(r.get("receipt_id") or ""); k = eos.verify_receipt(r)
                    intact, signature = k.ok and k.payload.get("hash_valid") is True, k.ok and k.payload.get("signature_valid") is True; payload = {"receipt_id": e.payload, "control": k.payload if k.ok else {"error": k.code}}
                elif e.ok: e = Outcome(False, e.state, code="eos_malformed", message="no receipt in the reply")
                t = f"Receipt {ric}\nIntact: {'yes' if intact else 'no'} · valid signature: {'yes' if signature else 'no'} · status: {e.payload.get('status')}\nThe receipt proves that the record has not changed, not that it is true." if e.ok else ""
            else:
                e = eos.knowledge_section(WHAT.get(what, "conflicts"), service.application(p.get("application")) if p.get("application") else base.app(c)); payload = e.payload
                el = [x for x in ((e.payload.get("reviews") if what == "debt" else e.payload.get("data")) or []) if isinstance(x, dict)] if e.ok else []
                def row(x: dict) -> str:
                    a, b = (x.get(k) if isinstance(x.get(k), dict) else {} for k in ("a", "b"))
                    return f"{x.get('relation') or x.get('operation') or x.get('kind') or x.get('reason') or ''} · {x.get('status') or x.get('created_at') or ''}" + (f"\n  A: «{str(a.get('quote', ''))[:200]}»\n  B: «{str(b.get('quote', ''))[:200]}»" if a or b else "")
                t = "\n".join("- " + row(x) for x in el[:20]) or "Nothing to show."
        except AddressError as x: e, t = Outcome(False, code="invalid_input", message=str(x)), ""
        yield self.create_text_message(t if e.ok else f"Not available: {e.message} ({e.code})")
        yield self.create_json_message(payload if e.ok and isinstance(payload, dict) else {"error": e.code, "message": e.message})
        yield from base.variables(self, {"count": len(el), "items": el[:50], "receipt_id": ric, "intact": intact, "valid_signature": signature, "verified": e.ok, "error": e.code})
