from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import service, view
from eos_core.client import AddressError, Outcome
from eos_core.documents import InvalidDocuments
from tools import base


class CheckContext(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c = tool_parameters, base.credentials(self)
        is_off, q = base.choice(self, p)
        if is_off:
            m = view.T["off"]; yield self.create_text_message(m); yield self.create_json_message({"action": view.OFF, "verified": False, "error": "eos_off"})
            yield from base.variables(self, {"graph_passages": [], "enough": False, "action": view.OFF, "missing": [], "searches": [], "new_search": q, "hidden_instructions": False, "suspect_documents": [], "report": "", "verified": False, "error": "eos_off"}); return
        before = Outcome(False, code="not_run")
        try:
            docs, eos = base.documents(p), base.eos(c); reg = base.register(c, eos, docs)
            if not docs: val, av = Outcome(True, 200, {"object": "eos.evaluation", "recommendation": {"action": "RETRIEVE", "reason": "no_documents", "flagged": True, "status": "OK"}, "sufficiency": {"status": "insufficient"}}), ["plugin:no_documents"]
            else:
                body = service.evaluation_body(q, docs, app=base.app(c), as_of=base.text(p, "as_of"))
                with ThreadPoolExecutor(2) as ex:                        # EOS has 4 places: the two readings together halve the wait
                    f = ex.submit(service.check, eos, q, docs, base.text(p, "instructions"), base.text(p, "as_of")); (val, av), before = service.evaluate(eos, body), f.result(); av = av + reg
        except (InvalidDocuments, AddressError) as e: val, av = Outcome(False, code="invalid_input", message=str(e)), []
        r, L, G = service.context_outcome(val, av, before), view.T, []
        if val.ok and docs and not r["enough"]: G = service.from_graph(eos, base.app(c), r["missing"][:6] + r["searches"][:4] + [q], q, docs, base.text(p, "as_of"), 10)
        t = [L["ctx_ACCEPT"] if r["enough"] else L[r["action"]] if r["action"] != "ACCEPT" else L["REVIEW"]]
        if val.message: t.append(val.message)
        if r["missing"]: t.append(L["lacks"] + ":\n" + "\n".join("- " + x for x in r["missing"]))
        if r["searches"]: t.append(L["search"] + ":\n" + "\n".join("- " + x for x in r["searches"]))
        if r["hidden_instructions"]: t.append("⚠️ Hidden instructions in documents: " + ", ".join(str(i + 1) for i in r["suspects"]))
        elif not r["instructions_checked"]: t.append("Search for hidden instructions: not run.")
        yield self.create_text_message("\n\n".join(t))
        yield self.create_json_message({**r, "verified": val.ok, "error": val.code, "evaluation_id": val.payload if val.ok else None, "before_answer": before.payload if before.ok else None})
        yield from base.variables(self, {"graph_passages": G, "enough": r["enough"], "action": r["action"], "missing": r["missing"], "searches": r["searches"], "new_search": " ".join(r["searches"][:2]) or q, "hidden_instructions": r["hidden_instructions"],
                                         "suspect_documents": r["suspects"], "report": f"---\n\n**{L['enough_t']}**\n\n" + "\n\n".join(x for x in (view.sufficiency_line(view.build(val, q, [], "")), L["added"].format(len(G)) if G else "", view.search_buttons(r["searches"]) if not r["enough"] else "") if x), "verified": val.ok, "error": val.code})
