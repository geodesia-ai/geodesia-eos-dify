import os, sys, json, httpx, pytest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R]
from eos_core import configura as CF, registro as RG, servizio, vista
from eos_core.client import EosClient, Esito
class Mondo:
    antico = False                                                      # EOS che non conosce `complete`
    """Dify ed EOS finti: EOS tiene ciò che riceve, come quello vero (la versione solo se arriva)."""
    def __init__(s, docs, vecchio=False, brani=1): s.docs, s.noti, s.put, s.vecchio, s.brani, s.rotto, s.presi, s.rifiuta = docs, {}, [], vecchio, brani, None, [], None
    file = None
    def dify(s, r):
        p = r.url.path
        if p.startswith("/files/"): s.presi.append(str(r.url)); return httpx.Response(200, content=s.file)
        if r.headers["authorization"] != "Bearer k": return httpx.Response(401)
        if p.endswith("/datasets"): return httpx.Response(200, json={"data": [{"id": "b"}], "has_more": False})
        if p.endswith("/download"): return httpx.Response(200, json={"url": f"http://altrove.example/files/{p.split('/')[-2]}?sign=s"}) if s.file is not None else httpx.Response(404)
        n = int(r.url.params["page"])
        if p.endswith("/segments"): L = [{"content": f"Fact {i} of {p.split('/')[-2]}."} for i in range(s.brani)] + [{"content": "spento", "enabled": False}]; return httpx.Response(200, json={"data": L[(n - 1) * 100:n * 100], "has_more": len(L) > n * 100})
        return httpx.Response(200, json={"data": s.docs[(n - 1) * 100:n * 100], "has_more": len(s.docs) > n * 100})
    def eos(s, r):
        if s.vecchio: return httpx.Response(404, json={"error": {"code": "not_found"}})
        if r.method == "GET": return httpx.Response(200, json={"object": "list", "data": list(s.noti.values())}) if s.noti else httpx.Response(409, json={"error": {"code": "store_disabled", "message": "no memory for this application"}})
        d = json.loads(r.content)["documents"][0]
        if s.antico and "complete" in d: return httpx.Response(400, json={"error": {"code": "unknown_field", "param": "documents[0].complete"}})
        if "original" in d and s.rifiuta: return httpx.Response(400, json={"error": s.rifiuta})
        s.put.append(d)
        if s.rotto is not None and len(s.put) >= s.rotto: return httpx.Response(503, json={"error": {"code": "graph_not_written"}})
        v = s.noti.setdefault(d["id"], {"id": d["id"], "passages": []}); v.update(title=d["title"], revision=d.get("revision"), active=d.get("active", True), registered=True, names=[])
        if "passages" in d: v["passages"] = (v["passages"] if d.get("append") else []) + d["passages"]
        return httpx.Response(200, json={"registered": 1})
    def lavoro(s, chiave="k"): return RG.Lavoro(EosClient("http://eos", "x", transport=httpx.MockTransport(s.eos), tentativi=1), "a", RG.DifyDocumenti("http://dify/v1", chiave, httpx.MockTransport(s.dify)))
def doc(i, n=None, **k): return {"id": i, "name": n or i + ".pdf", "indexing_status": "completed", "enabled": True, "archived": False, "doc_metadata": [], "word_count": 10, "tokens": 5, **k}
@pytest.fixture(autouse=True)
def pulito(): RG._lavori.clear(); yield; RG._lavori.clear()
def test_documento_intero_poi_solo_differenze():
    m = Mondo([doc("a"), doc("b", indexing_status="indexing"), doc("c", doc_metadata=[{"name": "fonte", "value": "eu-1"}, {"name": "titolo", "value": "Law 1"}]), doc("d", enabled=False)], brani=120); w = m.lavoro(); w.giro()
    assert set(m.noti) == {"a", "eu-1"} and len(m.noti["a"]["passages"]) == 120 and [("revision" in p, p["append"]) for p in m.put[:3]] == [(False, False), (False, True), (True, True)] and (w.stato["fase"], w.stato["pronti"], w.stato["documenti"]) == ("pronto", 2, 2)
    n = len(m.put); w.giro(); assert len(m.put) == n                                     # nulla di nuovo: nessuna scrittura
    m.docs[1]["indexing_status"] = "completed"; m.docs[0]["word_count"] = 11; m.docs[2]["doc_metadata"][1]["value"] = "Law 2"; w.giro(); assert set(m.noti) == {"a", "b", "eu-1"} and m.noti["a"]["revision"] == "dify:2:11:5" and m.noti["eu-1"]["title"] == "Law 2"
def test_il_testo_vecchio_resta_fino_all_ultimo_pezzo():
    m = Mondo([doc("a")], brani=120); m.lavoro().giro(); assert [p.get("complete") for p in m.put] == [False, False, None]
    m = Mondo([doc("a")], brani=120); m.antico = True; w = m.lavoro(); w.giro(); assert w.stato["fase"] == "pronto" and len(m.put) == 3 and len(m.noti["a"]["passages"]) == 120
def test_file_originale():
    m = Mondo([doc("a"), doc("b", "b.docx")], brani=120); m.file = b"%PDF-1.7 x"; w = m.lavoro(); w.giro()
    a, b = [[p for p in m.put if p["id"] == i] for i in "ab"]; assert len(a) == 1 and len(a[0]["passages"]) == 120 and a[0]["original"] == {"kind": "pdf", "content": "JVBERi0xLjcgeA=="} and a[0]["revision"] and len(b) == 3 and not any("original" in p for p in b)
    assert m.presi == ["http://dify/files/a?sign=s"]                                     # sempre dall'indirizzo di Dify, mai da quello scritto nel collegamento
def test_file_che_eos_non_legge():
    for e, legge in (({"code": "unknown_field", "param": "documents[0].original"}, False), ({"code": "invalid_request", "message": "pdf_too_long"}, True)):
        m = Mondo([doc("a")], brani=120); m.file, m.rifiuta = b"%PDF-1.7 x", e; w = m.lavoro(); w.giro()
        assert w.stato["fase"] == "pronto" and w.legge == legge and [("original" in p, len(p["passages"]), p["append"], p.get("complete"), "revision" in p) for p in m.put] == [(False, 50, False, False, False), (False, 50, True, False, False), (False, 20, True, None, True)] and len(m.noti["a"]["passages"]) == 120
    m = Mondo([doc("a"), doc("b", "b.html")]); m.file = b"0" * 11_000_001; w = m.lavoro(); w.giro(); assert w.stato["fase"] == "pronto" and not any("original" in p for p in m.put)      # troppo grande, o non è il tipo che dice
def test_interrotto_a_meta_si_riprende():
    m = Mondo([doc("a")], brani=120); w = m.lavoro(); m.rotto = 2; w.giro(); assert w.stato["fase"] == "errore" and w.stato["errore"] == "graph_not_written" and m.noti["a"]["revision"] is None
    m.rotto = None; w.giro(); assert w.stato["fase"] == "pronto" and len(m.noti["a"]["passages"]) == 120 and m.noti["a"]["revision"]
def test_tolto_da_dify_non_conta_piu():
    m = Mondo([doc("a"), doc("b")]); m.noti["altro"] = {"id": "altro", "title": "Mio", "revision": "x", "active": True, "names": []}; w = m.lavoro(); w.giro(); m.docs.pop(0); w.giro(); assert not m.noti["a"]["active"] and m.noti["b"]["active"] and m.noti["altro"]["active"]
    m.docs.append(doc("a")); w.giro(); assert m.noti["a"]["active"]
def test_una_fonte_in_piu_documenti():
    f = [{"name": "fonte", "value": "x"}]; m = Mondo([doc("a", "v1.pdf", doc_metadata=f), doc("b", "v2.pdf", doc_metadata=f)]); w = m.lavoro(); w.giro(); w.giro(); assert len(m.put) == 1 and m.noti["x"]["passages"] == ["Fact 0 of a.", "Fact 0 of b."]
def test_problemi_diventano_avvisi():
    for m, k, e in ((Mondo([doc("a")]), "sbagliata", "HTTPStatusError"), (Mondo([doc("a")], True), "k", "not_found")): w = m.lavoro(k); w.giro(); assert w.stato["errore"] == e and RG.aspetta(w, ["a"], .1) == [f"plugin:grafo_non_aggiornato:{e}"]
def test_precedenza_e_attesa():
    m = Mondo([doc(x) for x in "abc"]); w = m.lavoro(); w.prima = {"c"}; w.giro(); assert m.put[0]["id"] == "c" and RG.aspetta(w, ["c"], .1) == []
    w.stato.update(fase="costruisce", pronti=1, pronti_id={"c"}); assert RG.aspetta(w, ["c"], .1) == [] and RG.aspetta(w, ["a"], .1) == ["plugin:grafo_in_costruzione:1/3"]
def test_un_solo_lavoratore():
    m = Mondo([doc("a")]); x, y = m.lavoro(), m.lavoro(); w = RG.avvia(x.eos, "a", x.dify); assert RG.avvia(y.eos, "a", y.dify) is w and RG.aspetta(w, ["a"], 5) == [] and len(m.put) == 1
class Cassetto(dict):
    def exist(s, k): return k in s
    def set(s, k, v): s[k] = v
def test_configurazione(monkeypatch):
    s = Cassetto(); c = CF.ricopia({"eos_url": "10.0.0.7:8791", "eos_key": "N", "segreto_pagine": "S", "dify_chiave": "k"}, s); assert c["segreto_pagine"] == "S" and CF.salvata(s) == {"eos_url": "10.0.0.7:8791", "eos_key": "N", "dify_chiave": "k"} and CF.eos(c).url == "http://10.0.0.7:8791" and CF.salvata(Cassetto(config=b"rotto")) == {}
    m = Mondo([doc("a")]); vero = CF.eos
    def finto(stato, **g): monkeypatch.setattr(CF, "eos", lambda c, **k: EosClient(c["eos_url"], "x", tentativi=1, transport=httpx.MockTransport(lambda r: httpx.Response(stato, json={"error": {"code": "unauthorized"}}) if stato != 200 else httpx.Response(200, json={}) if "capabilities" in r.url.path else m.eos(r))))
    monkeypatch.setattr(CF, "dify", lambda c: RG.DifyDocumenti("http://dify/v1", c["dify_chiave"], httpx.MockTransport(m.dify)))
    assert CF.prova({"eos_url": "ftp://x"})[0].startswith("EOS address"); finto(401); assert CF.prova(c)[0].startswith("EOS key"); finto(200); assert CF.prova(c) == [] and "Knowledge API key" in CF.prova({**c, "dify_chiave": ""})[0] and "did not accept" in CF.prova({**c, "dify_chiave": "no"})[0]
    m.vecchio = True; assert CF.prova(c)[0].startswith("EOS graph")
def test_richiesta_e_vecchio_eos():
    c = servizio.corpo_valuta("q", [{"text": "t"}], "a"); assert c["reading"] == {"named_source": "graph", "question_scope": "on"} and "reading" not in servizio.corpo_valuta("q", [{"text": "t"}]) and "reading" not in servizio.corpo_valuta("q", [{"text": "t"}], "a", memoria=False)
    class E:
        def valuta(s, c): return Esito(False, 400, codice="invalid_request", param="reading.named_source") if "reading" in c else Esito(True, 200, {})
    e, av = servizio.valuta(E(), c); assert e.ok and av == ["plugin:lettura_con_la_domanda_non_disponibile", "plugin:controllo_sul_grafo_non_disponibile"]
def test_esito_del_grafo_nella_vista():
    n = {"outcome": "not_confirmed", "named": ["X200"], "message": "Not in X200.", "graph": {"outcome": "not_confirmed", "support": .1, "facts": [{"document": "d", "title": "X200", "fact": "5 bar."}]}}
    v = {"object": "eos.evaluation", "recommendation": {"action": "VERIFY", "flagged": True, "status": "OK"}, "named_source": {"graph_checked": 2, "graph_confirmed": 1}, "sentences": [{"id": 0, "start": 0, "end": 2, "text": "Ab", "status": "unverified", "cause": "graph_not_confirmed", "named_source": n}]}
    x = vista.costruisci(Esito(True, 200, v), "q", [{"text": "t"}], "Ab"); f = x["frasi"][0]; assert f["altra_fonte"] == "Not in X200." and f["grafo"]["fatti"][0]["testo"] == "5 bar." and "🟠 **Not confirmed**" in vista.riepilogo(x) and "0 of 1" in vista.riepilogo(x) and "5 bar." in vista.riepilogo(x) and x["grafo"] == {"controllate": 2, "confermate": 1}
def test_elenco_sicuro_per_dify():
    cattivo = "{b} ``` <img src=x> | \" fine } {"; x = vista.costruisci(Esito(True, 200, {"object": "eos.evaluation", "recommendation": {"action": "REGENERATE", "flagged": True, "status": "OK"}, "sufficiency": {"status": "insufficient", "score": .9, "threshold": .5},
        "sentences": [{"id": 0, "start": 0, "end": 5, "text": cattivo, "status": "blocked", "evidence": [{"document": 0, "start": 0, "end": 3, "quote": "abc"}], "named_source": {"outcome": "not_confirmed", "graph": {"outcome": "not_confirmed", "support": .1, "facts": [{"document": "d", "title": cattivo, "fact": cattivo}]}}}]}), "q", [{"text": "abc", "title": cattivo}], "Ab <c")
    r = vista.riepilogo(x); assert "<img" not in r and "```" not in r and "🔴 **Stopped**" in r and "The document says" in r
def test_documento_dal_grafo():
    v = {"object": "eos.evaluation", "recommendation": {"action": "ACCEPT", "flagged": False, "status": "OK"}, "sentences": [{"id": 0, "start": 0, "end": 2, "text": "Ab", "status": "verified", "named_source": {"outcome": "confirmed", "graph": {"outcome": "confirmed", "support": .9, "facts": [{"document": "d", "title": "X200", "fact": "5 bar."}]}}}]}
    assert "Found in: X200" in vista.riepilogo(vista.costruisci(Esito(True, 200, v), "q", [{"text": "t"}], "Ab"))
def test_yaml_leggibili():
    import glob, os, yaml
    F = glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../**/*.yaml"), recursive=True); assert len(F) > 5
    for f in F: yaml.safe_load(open(f))
def test_si_vede_in_chat():
    v = {"object": "eos.evaluation", "recommendation": {"action": "VERIFY", "flagged": True, "status": "OK"}, "sentences": [{"id": 0, "start": 0, "end": 5, "text": "Ab <c", "status": "unverified", "cause": "named_source_not_confirmed", "named_source": {"outcome": "not_confirmed", "message": "The sentence names X, but <no>."}}]}
    x = vista.costruisci(Esito(True, 200, v), "q", [{"text": "t"}], "Ab <c"); r = vista.riepilogo(x); assert "names X" in r and "<no>" not in r and "<mark>❓" in vista.evidenziata(x)
    k = servizio.correzioni(x, "en"); assert "names X" in k; p = vista.prompt_inviato(k, "", "en"); assert "What EOS told the model" in p and "<no>" not in p and vista.prompt_inviato("", "", "en") == ""
def test_vera_ma_per_un_altro_caso():
    m = "The sources say this, but about «Knee replacement», not about what was asked."
    v = {"object": "eos.evaluation", "recommendation": {"action": "VERIFY", "flagged": True, "status": "OK"}, "sentences": [{"id": 0, "start": 0, "end": 5, "text": "Ab cd", "status": "unverified", "cause": "question_scope_not_confirmed", "question_scope": {"outcome": "not_confirmed", "message": m}}]}
    x = vista.costruisci(Esito(True, 200, v), "q", [{"text": "t"}], "Ab cd"); assert x["frasi"][0]["altra_fonte"] == m and "Knee replacement" in vista.riepilogo(x) and "<mark>❓" in vista.evidenziata(x) and "Knee replacement" in servizio.correzioni(x, "en")
    v["sentences"][0].update(status="verified", cause="", question_scope={"outcome": "confirmed"}); assert vista.costruisci(Esito(True, 200, v), "q", [{"text": "t"}], "Ab cd")["frasi"][0]["altra_fonte"] == ""
def test_risposta_fermata_intera_e_data_sbagliata():
    v = {"object": "eos.evaluation", "recommendation": {"action": "REGENERATE", "flagged": True, "status": "OK", "reason": "not_localized"}, "sentences": [{"id": 0, "start": 0, "end": 2, "text": "Ab", "status": "unverified", "cause": "not_localized"}]}
    assert "does not hold as a whole" in vista.riepilogo(vista.costruisci(Esito(True, 200, v), "q", [{"text": "t"}], "Ab"))
    assert servizio.corpo_valuta("q", [], "a", as_of="31/02/2026")["as_of"] == "31/02/2026" and servizio.corpo_valuta("q", [], "a", as_of="31/12/2025")["as_of"] == "2025-12-31"      # EOS rifiuta la prima: mai «oggi» in silenzio
