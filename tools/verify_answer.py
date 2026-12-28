from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from eos_core import online, service, view
from eos_core.client import AddressError, Outcome
from eos_core.documents import InvalidDocuments
from tools import base


class VerifyAnswer(Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        p, c = tool_parameters, base.credentials(self)
        (is_off, q), a, docs, round = base.choice(self, p), base.text(p, "answer"), [], 0
        if is_off:                                               # EOS is not called, nothing is recorded: the answer goes through as it is, marked "not checked"
            v = view.is_off(q, a); yield self.create_text_message(v["message"]); yield self.create_json_message({"action": v["action"], "verified": False, "error": v["reason"]})
            yield from base.variables(self, {**dict.fromkeys(("corrections", "safe_answer", "panel", "panel_id", "report", "highlighted", "corrected_prompt", "sent_prompt", "sufficiency", "online_result", "evaluation_id", "receipt_id"), ""), **dict.fromkeys(("contradicted", "not_verified", "supported"), 0),
                                             "action": v["action"], "deliverable": False, "rewrite": False, "graph_passages": [], "answer_to_deliver": a, "state": view.state(v, str(p.get("chat_switch")).lower() == "true"), "verified": False, "error": v["reason"]}); return
        ground, network = base.options(self, p, c)
        try:
            docs, eos = base.documents(p), base.eos(c); reg = base.register(c, eos, docs)
            try: round = int(float(p.get("round") or 0))
            except (TypeError, ValueError): round = 0
            v = service.evaluate_and_show(eos, service.evaluation_body(q, docs, a, app=base.app(c), as_of=base.text(p, "as_of"), case_id=base.text(p, "case_id"), round=round, deep_read=ground)) if a.strip() else view.build(Outcome(False, code="answer_required", message="The answer is empty."), q, docs, a)
        except (InvalidDocuments, AddressError) as e: v, reg = view.build(Outcome(False, code="invalid_input", message=str(e)), q, docs, a), []
        v["warnings"] += reg
        n = v["counts"]; redo = v["action"] != view.NOT_VERIFIED and (n["blocked"] > 0 or v["action"] == "REGENERATE" or any(f.get("other_source") for f in v["sentences"]))
        if network and a.strip(): v["online_result"] = online.postponed() if redo and round == 0 else online.ask(eos, q, a)        # after the judgement on the documents, which does not change
        try: i, u = service.publish(self.session.storage, v, c.get("panel_url") or "", "stream", base.days(c))
        except Exception as e: i, u = "", ""; v["warnings"].append(f"plugin:panel_not_saved:{type(e).__name__}")       # the judgement holds even without a panel
        G = service.from_graph(eos, base.app(c), [f["text"] for f in v["sentences"] if f["state"] == "blocked" or f.get("other_source")][:10] + v["missing"][:5] + [q], q, docs, base.text(p, "as_of")) if redo and round == 0 else []
        k = "\n\n".join(x for x in (service.corrections(v), service.passages_as_text(G)) if x)
        r = view.report(v, u); in_line = online.in_chat(v["online_result"], view._md, lambda s, x: f"[{s}](<{x}>)" if x and not set(x) & set("<> \n") else s) if v.get("online_result") else ""; r += "\n\n" + in_line if in_line else ""; ok = v["action"] != view.NOT_VERIFIED
        yield self.create_text_message(r)
        yield self.create_json_message({k: v[k] for k in v if k != "documents"} | {"panel": u})
        yield from base.variables(self, {"action": v["action"], "deliverable": v["clean"], "contradicted": n["blocked"], "not_verified": n["unverified"], "supported": n["verified"], "rewrite": redo, "graph_passages": G,
                                         "corrections": k, "safe_answer": v["safe_answer"], "answer_to_deliver": service.deliver(v), "panel": u, "panel_id": i, "report": "---\n\n" + r, "online_result": in_line, "state": view.state(v, str(p.get("chat_switch")).lower() == "true"), "highlighted": view.highlighted(v), "corrected_prompt": v["corrected_prompt"], "sent_prompt": view.sent_prompt(k, v["corrected_prompt"]), "sufficiency": view.sufficiency_line(v),
                                         "evaluation_id": v["evaluation_id"], "receipt_id": v["receipt_id"], "verified": ok, "error": "" if ok else v["reason"]})
