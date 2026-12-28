"""Parts shared by the tools (no Tool class here: Dify wants only one per file)."""
import json
import re
from typing import Any

from eos_core import configure, registry
from eos_core.client import EosClient
from eos_core.documents import read_documents
from eos_core.service import application


def credentials(tool: Any) -> dict: return configure.ricopia(tool.runtime.credentials, tool.session.storage)


def eos(c: dict) -> EosClient: return configure.eos(c)


def days(c: dict) -> int:
    try: return max(1, min(365, int(float(c.get("days") or 30))))
    except (TypeError, ValueError): return 30


def app(c: dict) -> str: return application(c.get("application"))


def register(c: dict, e: EosClient, docs: list[dict]) -> list[str]:
    """The graph is built in the background; first the documents of this question. Returns the warnings."""
    if not c.get("dify_key"): return ["plugin:graph_from_passages_only:dify_key_missing"]
    try: return registry.wait_for(registry.start(e, app(c), configure.dify(c)), [(d.get("source") or {}).get("id") for d in docs])
    except ValueError: return ["plugin:graph_not_updated:address"]


def documents(p: dict) -> list[dict]:
    """The two searches joined: each input is read on its own (it can be a list or text) and identical duplicates are dropped."""
    return read_documents(read_documents(p.get("documents")) + read_documents(p.get("documents_2")))


def rows(p: dict) -> list:
    """The passages as Dify gave them, one by one: they must go back to the model identical, with their sources."""
    out = []
    for k in ("documents", "documents_2"):
        x = p.get(k)
        if isinstance(x, str):
            try: x = json.loads(x)
            except ValueError: x = [x] if x.strip() else []
        if isinstance(x, dict): x = next((x[n] for n in ("result", "documents", "documents", "passages", "context") if isinstance(x.get(n), list)), [x])
        for v in x or []: out.extend(v) if isinstance(v, list) else out.append(v)
    return [{"content": v} if isinstance(v, str) else v for v in out if v]


def text(p: dict, k: str) -> str:
    v = p.get(k)
    return v if isinstance(v, str) else "" if v is None else str(v)


def is_off(p: dict) -> bool:
    """The switch of the node. Without a value EOS stays on: it is switched off only by an explicit choice."""
    v = p.get("eos_enabled")
    return v is False or str(v).strip().lower() in ("false", "off", "0", "no")


COMMAND = re.compile(r"\s*(with|without|con|senza) eos\s*:\s*(\S.*)", re.I | re.S)                     # it can be typed by hand
MARKS = "●○◉◍◈"                                                                                     # EOS on, off, + think deeper, + online check, + both
MARK = re.compile(r"(.*\S)\s*([●○◉◍◈])\s*", re.S)                                                         # the button puts it there: at the end and without words, so the Dify search finds the same passages


def choice(tool: Any, p: dict) -> tuple[bool, str]:
    """(is EOS off?, the question without the command). With `chat_switch` the button holds for the whole conversation, until the switch of the node changes."""
    q, off = text(p, "question").strip(), is_off(p)
    if str(p.get("chat_switch")).lower() != "true": return off, q
    conv = getattr(tool.session, "conversation_id", None); k, wants = f"choice/{conv}", None
    if m := MARK.fullmatch(q): wants, q = MARKS.index(m[2]), m[1]
    elif m := COMMAND.fullmatch(q): wants, q = m[1].lower() in ("without", "without"), m[2].strip()
    try:
        s = tool.session.storage
        if wants is not None and conv: s.set(k, b"%d%d" % (off, wants))
        elif wants is None and conv and s.exist(k):
            x = s.get(k)
            if x[:1] == b"%d" % off: return x[1:] == b"1", q
            s.delete(k)
    except Exception: pass                                                # without storage the choice holds only for this message
    return (off if wants is None else wants == 1), q


def options(tool: Any, p: dict, c: dict) -> tuple[bool, bool]:
    """(think deeper, online check). "Online" also follows the setting of the plugin: `never` wins over everything, `always` keeps it on."""
    r = c.get("online") or "choose"
    return _option(tool, p, "think_deeper", "◉◈"), r == "always" or r != "never" and _option(tool, p, "online_check", "◍◈")


def _option(tool: Any, p: dict, field: str, marks: str) -> bool:
    """From the node, or from the button in the chat (it holds for the conversation). To be called after `choice`, which remembers it."""
    node = str(p.get(field)).strip().lower() in ("true", "1", "on", "yes")
    if str(p.get("chat_switch")).lower() != "true": return node
    if m := MARK.fullmatch(text(p, "question").strip()): return m[2] in marks
    if COMMAND.fullmatch(text(p, "question").strip()): return node
    conv = getattr(tool.session, "conversation_id", None); k = f"choice/{conv}"
    try: x = tool.session.storage.get(k) if conv and tool.session.storage.exist(k) else b""
    except Exception: x = b""
    return x[1:] in [b"%d" % MARKS.index(k) for k in marks] if x[:1] == b"%d" % is_off(p) else node


def variables(tool: Any, d: dict):
    for k, v in d.items(): yield tool.create_variable_message(k, v)
