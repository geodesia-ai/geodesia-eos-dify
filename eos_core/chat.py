"""From the events of the Dify app (a streaming chatflow) to the few simple ones of the chat page. Only what is needed goes through: no inputs of the
nodes, no documents, no keys. The text that arrives is a DRAFT until the tool `verify_answer` gives a panel."""
from __future__ import annotations
import json, re
from typing import Any, Callable, Iterable, Iterator
from . import archive, security


def _row(d: dict) -> str: return "data: " + json.dumps(d, ensure_ascii=False) + "\n\n"


def stream(start: Callable[[], Iterable[Any]], arch: "archive.Archive") -> Iterator[str]:
    yield ": open\n\n"                                                                # the daemon sends the headers only with the first chunk
    panel, conv = "", ""
    try:
        for ev in start():
            if not isinstance(ev, dict): continue
            t, d = ev.get("event"), ev.get("data") if isinstance(ev.get("data"), dict) else {}; conv = ev.get("conversation_id") or conv
            if t in ("message", "agent_message") and isinstance(ev.get("answer"), str): yield _row({"kind": "text", "text": ev["answer"]})
            elif t == "message_replace" and isinstance(ev.get("answer"), str): yield _row({"kind": "substitute", "text": ev["answer"]})
            elif t == "node_started" and d.get("node_type") == "tool": yield _row({"kind": "waiting"})
            elif t == "node_finished" and isinstance(d.get("outputs"), dict) and isinstance(d["outputs"].get("panel_id"), str) and security.RE_ID.match(d["outputs"]["panel_id"]): panel = d["outputs"]["panel_id"]
            elif t == "error": yield _row({"kind": "error", "message": "the Dify app reported an error"}); return
            elif t == "ping": yield ": ping\n\n"
        row = next((r for r in arch.index() if r["id"] == panel), None) if panel else None
        if row: yield _row({"kind": "verify", "id": panel})
        yield _row({"kind": "end", "conversation": conv if re.fullmatch(r"[0-9a-fA-F-]{8,64}", conv or "") else ""})
    except Exception as e: yield _row({"kind": "error", "message": f"the Dify app did not reply ({type(e).__name__})"})
