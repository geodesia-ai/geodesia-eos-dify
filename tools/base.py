"""Pezzi comuni agli strumenti (nessuna classe Tool qui: Dify ne vuole una sola per file)."""
import json
import re
from typing import Any

from eos_core import configura, registro
from eos_core.client import EosClient
from eos_core.documenti import leggi_documenti
from eos_core.servizio import applicazione


def credenziali(tool: Any) -> dict: return configura.ricopia(tool.runtime.credentials, tool.session.storage)


def eos(c: dict) -> EosClient: return configura.eos(c)


def giorni(c: dict) -> int:
    try: return max(1, min(365, int(float(c.get("giorni") or 30))))
    except (TypeError, ValueError): return 30


def app(c: dict) -> str: return applicazione(c.get("applicazione"))


def registra(c: dict, e: EosClient, docs: list[dict]) -> list[str]:
    """Il grafo si costruisce in sottofondo; prima i documenti di questa domanda. Torna gli avvisi."""
    if not c.get("dify_chiave"): return ["plugin:grafo_solo_dai_brani:manca_la_chiave_di_dify"]
    try: return registro.aspetta(registro.avvia(e, app(c), configura.dify(c)), [(d.get("source") or {}).get("id") for d in docs])
    except ValueError: return ["plugin:grafo_non_aggiornato:indirizzo"]


def documenti(p: dict) -> list[dict]:
    """Le due ricerche unite: ogni ingresso si legge da solo (può essere lista o testo) e i doppioni identici cadono."""
    return leggi_documenti(leggi_documenti(p.get("documenti")) + leggi_documenti(p.get("documenti_2")))


def righe(p: dict) -> list:
    """I brani come li ha dati Dify, uno per uno: al modello devono tornare identici, con le loro fonti."""
    out = []
    for k in ("documenti", "documenti_2"):
        x = p.get(k)
        if isinstance(x, str):
            try: x = json.loads(x)
            except ValueError: x = [x] if x.strip() else []
        if isinstance(x, dict): x = next((x[n] for n in ("result", "documents", "documenti", "passages", "context") if isinstance(x.get(n), list)), [x])
        for v in x or []: out.extend(v) if isinstance(v, list) else out.append(v)
    return [{"content": v} if isinstance(v, str) else v for v in out if v]


def testo(p: dict, k: str) -> str:
    v = p.get(k)
    return v if isinstance(v, str) else "" if v is None else str(v)


def spento(p: dict) -> bool:
    """L'interruttore del nodo. Senza valore EOS resta acceso: si spegne solo con una scelta esplicita."""
    v = p.get("eos_attivo")
    return v is False or str(v).strip().lower() in ("false", "off", "0", "no")


COMANDO = re.compile(r"\s*(with|without|con|senza) eos\s*:\s*(\S.*)", re.I | re.S)                     # si può scrivere a mano
SEGNI = "●○◉◍◈"                                                                                     # EOS acceso, spento, + think deeper, + online check, + tutti e due
SEGNO = re.compile(r"(.*\S)\s*([●○◉◍◈])\s*", re.S)                                                         # lo mette il pulsante: in coda e senza parole, così la ricerca di Dify trova gli stessi brani


def scelta(tool: Any, p: dict) -> tuple[bool, str]:
    """(EOS è spento?, la domanda senza il comando). Con `scelta_in_chat` il pulsante vale per tutta la conversazione, finché non cambia l'interruttore del nodo."""
    q, off = testo(p, "domanda").strip(), spento(p)
    if str(p.get("scelta_in_chat")).lower() != "true": return off, q
    conv = getattr(tool.session, "conversation_id", None); k, vuole = f"scelta/{conv}", None
    if m := SEGNO.fullmatch(q): vuole, q = SEGNI.index(m[2]), m[1]
    elif m := COMANDO.fullmatch(q): vuole, q = m[1].lower() in ("without", "senza"), m[2].strip()
    try:
        s = tool.session.storage
        if vuole is not None and conv: s.set(k, b"%d%d" % (off, vuole))
        elif vuole is None and conv and s.exist(k):
            x = s.get(k)
            if x[:1] == b"%d" % off: return x[1:] == b"1", q
            s.delete(k)
    except Exception: pass                                                # senza memoria la scelta vale solo per questo messaggio
    return (off if vuole is None else vuole == 1), q


def opzioni(tool: Any, p: dict, c: dict) -> tuple[bool, bool]:
    """(think deeper, online check). «Online» segue anche l'impostazione del plugin: `never` vince su tutto, `always` lo accende sempre."""
    r = c.get("online") or "choose"
    return _opzione(tool, p, "think_deeper", "◉◈"), r == "always" or r != "never" and _opzione(tool, p, "online_check", "◍◈")


def _opzione(tool: Any, p: dict, campo: str, segni: str) -> bool:
    """Dal nodo, o dal pulsante in chat (vale per la conversazione). Si chiama dopo `scelta`, che lo ricorda."""
    nodo = str(p.get(campo)).strip().lower() in ("true", "1", "on", "yes")
    if str(p.get("scelta_in_chat")).lower() != "true": return nodo
    if m := SEGNO.fullmatch(testo(p, "domanda").strip()): return m[2] in segni
    if COMANDO.fullmatch(testo(p, "domanda").strip()): return nodo
    conv = getattr(tool.session, "conversation_id", None); k = f"scelta/{conv}"
    try: x = tool.session.storage.get(k) if conv and tool.session.storage.exist(k) else b""
    except Exception: x = b""
    return x[1:] in [b"%d" % SEGNI.index(k) for k in segni] if x[:1] == b"%d" % spento(p) else nodo


def variabili(tool: Any, d: dict):
    for k, v in d.items(): yield tool.create_variable_message(k, v)
