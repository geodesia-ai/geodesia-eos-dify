"""Dagli eventi dell'app di Dify (chatflow in streaming) a quelli, pochi e semplici, della pagina di chat. Passa solo ciò che serve: niente ingressi dei
nodi, niente documenti, niente chiavi. Il testo in arrivo è una BOZZA finché lo strumento `verifica_risposta` non dà un pannello."""
from __future__ import annotations
import json, re
from typing import Any, Callable, Iterable, Iterator
from . import archivio, sicurezza


def _riga(d: dict) -> str: return "data: " + json.dumps(d, ensure_ascii=False) + "\n\n"


def flusso(avvia: Callable[[], Iterable[Any]], arch: "archivio.Archivio") -> Iterator[str]:
    yield ": aperto\n\n"                                                                # il daemon manda le intestazioni solo col primo pezzo
    pannello, conv = "", ""
    try:
        for ev in avvia():
            if not isinstance(ev, dict): continue
            t, d = ev.get("event"), ev.get("data") if isinstance(ev.get("data"), dict) else {}; conv = ev.get("conversation_id") or conv
            if t in ("message", "agent_message") and isinstance(ev.get("answer"), str): yield _riga({"tipo": "testo", "testo": ev["answer"]})
            elif t == "message_replace" and isinstance(ev.get("answer"), str): yield _riga({"tipo": "sostituisci", "testo": ev["answer"]})
            elif t == "node_started" and d.get("node_type") == "tool": yield _riga({"tipo": "attesa"})
            elif t == "node_finished" and isinstance(d.get("outputs"), dict) and isinstance(d["outputs"].get("pannello_id"), str) and sicurezza.RE_ID.match(d["outputs"]["pannello_id"]): pannello = d["outputs"]["pannello_id"]
            elif t == "error": yield _riga({"tipo": "errore", "messaggio": "the Dify app reported an error"}); return
            elif t == "ping": yield ": ping\n\n"
        riga = next((r for r in arch.indice() if r["id"] == pannello), None) if pannello else None
        if riga: yield _riga({"tipo": "verifica", "id": pannello})
        yield _riga({"tipo": "fine", "conversazione": conv if re.fullmatch(r"[0-9a-fA-F-]{8,64}", conv or "") else ""})
    except Exception as e: yield _riga({"tipo": "errore", "messaggio": f"the Dify app did not reply ({type(e).__name__})"})
