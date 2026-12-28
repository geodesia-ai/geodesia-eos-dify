import os, sys, json, httpx, pytest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R]
from eos_core import configure as CF, registry as RG, service, view
from eos_core.client import EosClient, Outcome
class World:
    ancient = False                                                      # an EOS that does not know `complete`
    """Fake Dify and EOS: EOS keeps what it receives, like the real one (the version only if it arrives)."""
    def __init__(s, docs, old=False, passages=1): s.docs, s.known, s.put, s.old, s.passages, s.broken, s.grabbed, s.reject = docs, {}, [], old, passages, None, [], None
    file = None
    def dify(s, r):
        p = r.url.path
        if p.startswith("/files/"): s.grabbed.append(str(r.url)); return httpx.Response(200, content=s.file)
        if r.headers["authorization"] != "Bearer k": return httpx.Response(401)
        if p.endswith("/datasets"): return httpx.Response(200, json={"data": [{"id": "b"}], "has_more": False})
        if p.endswith("/download"): return httpx.Response(200, json={"url": f"http://elsewhere.example/files/{p.split('/')[-2]}?sign=s"}) if s.file is not None else httpx.Response(404)
        n = int(r.url.params["page"])
        if p.endswith("/segments"): L = [{"content": f"Fact {i} of {p.split('/')[-2]}."} for i in range(s.passages)] + [{"content": "off", "enabled": False}]; return httpx.Response(200, json={"data": L[(n - 1) * 100:n * 100], "has_more": len(L) > n * 100})
        return httpx.Response(200, json={"data": s.docs[(n - 1) * 100:n * 100], "has_more": len(s.docs) > n * 100})
    def eos(s, r):
        if s.old: return httpx.Response(404, json={"error": {"code": "not_found"}})
        if r.method == "GET": return httpx.Response(200, json={"object": "list", "data": list(s.known.values())}) if s.known else httpx.Response(409, json={"error": {"code": "store_disabled", "message": "no memory for this application"}})
        d = json.loads(r.content)["documents"][0]
        if s.ancient and "complete" in d: return httpx.Response(400, json={"error": {"code": "unknown_field", "param": "documents[0].complete"}})
        if "original" in d and s.reject: return httpx.Response(400, json={"error": s.reject})
        s.put.append(d)
        if s.broken is not None and len(s.put) >= s.broken: return httpx.Response(503, json={"error": {"code": "graph_not_written"}})
        v = s.known.setdefault(d["id"], {"id": d["id"], "passages": []}); v.update(title=d["title"], revision=d.get("revision"), active=d.get("active", True), registered=True, names=[])
        if "passages" in d: v["passages"] = (v["passages"] if d.get("append") else []) + d["passages"]
        return httpx.Response(200, json={"registered": 1})
    def job(s, key="k"): return RG.Job(EosClient("http://eos", "x", transport=httpx.MockTransport(s.eos), attempts=1), "a", RG.DifyDocuments("http://dify/v1", key, httpx.MockTransport(s.dify)))
def doc(i, n=None, **k): return {"id": i, "name": n or i + ".pdf", "indexing_status": "completed", "enabled": True, "archived": False, "doc_metadata": [], "word_count": 10, "tokens": 5, **k}
@pytest.fixture(autouse=True)
def cleaned(): RG._jobs.clear(); yield; RG._jobs.clear()
def test_document_whole_then_only_differences():
    m = World([doc("a"), doc("b", indexing_status="indexing"), doc("c", doc_metadata=[{"name": "source", "value": "eu-1"}, {"name": "title", "value": "Law 1"}]), doc("d", enabled=False)], passages=120); w = m.job(); w.round()
    assert set(m.known) == {"a", "eu-1"} and len(m.known["a"]["passages"]) == 120 and [("revision" in p, p["append"]) for p in m.put[:3]] == [(False, False), (False, True), (True, True)] and (w.state["phase"], w.state["ready_count"], w.state["documents"]) == ("ready", 2, 2)
    n = len(m.put); w.round(); assert len(m.put) == n                                     # nothing new: nothing is written
    m.docs[1]["indexing_status"] = "completed"; m.docs[0]["word_count"] = 11; m.docs[2]["doc_metadata"][1]["value"] = "Law 2"; w.round(); assert set(m.known) == {"a", "b", "eu-1"} and m.known["a"]["revision"] == "dify:2:11:5" and m.known["eu-1"]["title"] == "Law 2"
def test_the_text_old_stays_until_to_the_last_chunk():
    m = World([doc("a")], passages=120); m.job().round(); assert [p.get("complete") for p in m.put] == [False, False, None]
    m = World([doc("a")], passages=120); m.ancient = True; w = m.job(); w.round(); assert w.state["phase"] == "ready" and len(m.put) == 3 and len(m.known["a"]["passages"]) == 120
def test_file_original():
    m = World([doc("a"), doc("b", "b.docx")], passages=120); m.file = b"%PDF-1.7 x"; w = m.job(); w.round()
    a, b = [[p for p in m.put if p["id"] == i] for i in "ab"]; assert len(a) == 1 and len(a[0]["passages"]) == 120 and a[0]["original"] == {"kind": "pdf", "content": "JVBERi0xLjcgeA=="} and a[0]["revision"] and len(b) == 3 and not any("original" in p for p in b)
    assert m.grabbed == ["http://dify/files/a?sign=s"]                                     # always from the address of Dify, never from the one written in the link
def test_file_that_eos_not_reads():
    for e, reads in (({"code": "unknown_field", "param": "documents[0].original"}, False), ({"code": "invalid_request", "message": "pdf_too_long"}, True)):
        m = World([doc("a")], passages=120); m.file, m.reject = b"%PDF-1.7 x", e; w = m.job(); w.round()
        assert w.state["phase"] == "ready" and w.reads == reads and [("original" in p, len(p["passages"]), p["append"], p.get("complete"), "revision" in p) for p in m.put] == [(False, 50, False, False, False), (False, 50, True, False, False), (False, 20, True, None, True)] and len(m.known["a"]["passages"]) == 120
    m = World([doc("a"), doc("b", "b.html")]); m.file = b"0" * 11_000_001; w = m.job(); w.round(); assert w.state["phase"] == "ready" and not any("original" in p for p in m.put)      # too large, or not of the type it claims
def test_interrupted_a_half_is_resumes():
    m = World([doc("a")], passages=120); w = m.job(); m.broken = 2; w.round(); assert w.state["phase"] == "error" and w.state["error"] == "graph_not_written" and m.known["a"]["revision"] is None
    m.broken = None; w.round(); assert w.state["phase"] == "ready" and len(m.known["a"]["passages"]) == 120 and m.known["a"]["revision"]
def test_removed_from_dify_not_counts_more():
    m = World([doc("a"), doc("b")]); m.known["other"] = {"id": "other", "title": "Mine", "revision": "x", "active": True, "names": []}; w = m.job(); w.round(); m.docs.pop(0); w.round(); assert not m.known["a"]["active"] and m.known["b"]["active"] and m.known["other"]["active"]
    m.docs.append(doc("a")); w.round(); assert m.known["a"]["active"]
def test_one_source_in_more_documents():
    f = [{"name": "source", "value": "x"}]; m = World([doc("a", "v1.pdf", doc_metadata=f), doc("b", "v2.pdf", doc_metadata=f)]); w = m.job(); w.round(); w.round(); assert len(m.put) == 1 and m.known["x"]["passages"] == ["Fact 0 of a.", "Fact 0 of b."]
def test_problems_become_warnings():
    for m, k, e in ((World([doc("a")]), "wrong", "HTTPStatusError"), (World([doc("a")], True), "k", "not_found")): w = m.job(k); w.round(); assert w.state["error"] == e and RG.wait_for(w, ["a"], .1) == [f"plugin:graph_not_updated:{e}"]
def test_priority_and_wait():
    m = World([doc(x) for x in "abc"]); w = m.job(); w.before = {"c"}; w.round(); assert m.put[0]["id"] == "c" and RG.wait_for(w, ["c"], .1) == []
    w.state.update(phase="builds", ready_count=1, ready_ids={"c"}); assert RG.wait_for(w, ["c"], .1) == [] and RG.wait_for(w, ["a"], .1) == ["plugin:graph_building:1/3"]
def test_one_only_worker():
    m = World([doc("a")]); x, y = m.job(), m.job(); w = RG.start(x.eos, "a", x.dify); assert RG.start(y.eos, "a", y.dify) is w and RG.wait_for(w, ["a"], 5) == [] and len(m.put) == 1
class Drawer(dict):
    def exist(s, k): return k in s
    def set(s, k, v): s[k] = v
def test_configuration(monkeypatch):
    s = Drawer(); c = CF.ricopia({"eos_url": "10.0.0.7:8791", "eos_key": "N", "pages_secret": "S", "dify_key": "k"}, s); assert c["pages_secret"] == "S" and CF.saved(s) == {"eos_url": "10.0.0.7:8791", "eos_key": "N", "dify_key": "k"} and CF.eos(c).url == "http://10.0.0.7:8791" and CF.saved(Drawer(config=b"broken")) == {}
    m = World([doc("a")]); real = CF.eos
    def fake(state, **g): monkeypatch.setattr(CF, "eos", lambda c, **k: EosClient(c["eos_url"], "x", attempts=1, transport=httpx.MockTransport(lambda r: httpx.Response(state, json={"error": {"code": "unauthorized"}}) if state != 200 else httpx.Response(200, json={}) if "capabilities" in r.url.path else m.eos(r))))
    monkeypatch.setattr(CF, "dify", lambda c: RG.DifyDocuments("http://dify/v1", c["dify_key"], httpx.MockTransport(m.dify)))
    assert CF.try_it({"eos_url": "ftp://x"})[0].startswith("EOS address"); fake(401); assert CF.try_it(c)[0].startswith("EOS key"); fake(200); assert CF.try_it(c) == [] and "Knowledge API key" in CF.try_it({**c, "dify_key": ""})[0] and "did not accept" in CF.try_it({**c, "dify_key": "no"})[0]
    m.old = True; assert CF.try_it(c)[0].startswith("EOS graph")
def test_request_and_old_eos():
    c = service.evaluation_body("q", [{"text": "t"}], "a"); assert c["reading"] == {"named_source": "graph", "question_scope": "on"} and "reading" not in service.evaluation_body("q", [{"text": "t"}]) and "reading" not in service.evaluation_body("q", [{"text": "t"}], "a", memory=False)
    class E:
        def evaluate(s, c): return Outcome(False, 400, code="invalid_request", param="reading.named_source") if "reading" in c else Outcome(True, 200, {})
    e, av = service.evaluate(E(), c); assert e.ok and av == ["plugin:reading_with_question_not_available", "plugin:graph_check_not_available"]
def test_outcome_of_the_graph_in_the_view():
    n = {"outcome": "not_confirmed", "named": ["X200"], "message": "Not in X200.", "graph": {"outcome": "not_confirmed", "support": .1, "facts": [{"document": "d", "title": "X200", "fact": "5 bar."}]}}
    v = {"object": "eos.evaluation", "recommendation": {"action": "VERIFY", "flagged": True, "status": "OK"}, "named_source": {"graph_checked": 2, "graph_confirmed": 1}, "sentences": [{"id": 0, "start": 0, "end": 2, "text": "Ab", "status": "unverified", "cause": "graph_not_confirmed", "named_source": n}]}
    x = view.build(Outcome(True, 200, v), "q", [{"text": "t"}], "Ab"); f = x["sentences"][0]; assert f["other_source"] == "Not in X200." and f["graph"]["facts"][0]["text"] == "5 bar." and "🟠 **Not confirmed**" in view.report(x) and "0 of 1" in view.report(x) and "5 bar." in view.report(x) and x["graph"] == {"checked": 2, "confirmed_count": 1}
def test_list_safe_for_dify():
    bad = "{b} ``` <img src=x> | \" fine } {"; x = view.build(Outcome(True, 200, {"object": "eos.evaluation", "recommendation": {"action": "REGENERATE", "flagged": True, "status": "OK"}, "sufficiency": {"status": "insufficient", "score": .9, "threshold": .5},
        "sentences": [{"id": 0, "start": 0, "end": 5, "text": bad, "status": "blocked", "evidence": [{"document": 0, "start": 0, "end": 3, "quote": "abc"}], "named_source": {"outcome": "not_confirmed", "graph": {"outcome": "not_confirmed", "support": .1, "facts": [{"document": "d", "title": bad, "fact": bad}]}}}]}), "q", [{"text": "abc", "title": bad}], "Ab <c")
    r = view.report(x); assert "<img" not in r and "```" not in r and "🔴 **Stopped**" in r and "The document says" in r
def test_document_from_graph():
    v = {"object": "eos.evaluation", "recommendation": {"action": "ACCEPT", "flagged": False, "status": "OK"}, "sentences": [{"id": 0, "start": 0, "end": 2, "text": "Ab", "status": "verified", "named_source": {"outcome": "confirmed", "graph": {"outcome": "confirmed", "support": .9, "facts": [{"document": "d", "title": "X200", "fact": "5 bar."}]}}}]}
    assert "Found in: X200" in view.report(view.build(Outcome(True, 200, v), "q", [{"text": "t"}], "Ab"))
def test_readable_yaml():
    import glob, os, yaml
    F = glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../**/*.yaml"), recursive=True); assert len(F) > 5
    for f in F: yaml.safe_load(open(f))
def test_is_shown_in_chat():
    v = {"object": "eos.evaluation", "recommendation": {"action": "VERIFY", "flagged": True, "status": "OK"}, "sentences": [{"id": 0, "start": 0, "end": 5, "text": "Ab <c", "status": "unverified", "cause": "named_source_not_confirmed", "named_source": {"outcome": "not_confirmed", "message": "The sentence names X, but <no>."}}]}
    x = view.build(Outcome(True, 200, v), "q", [{"text": "t"}], "Ab <c"); r = view.report(x); assert "names X" in r and "<no>" not in r and "<mark>❓" in view.highlighted(x)
    k = service.corrections(x); assert "names X" in k; p = view.sent_prompt(k, ""); assert "What EOS told the model" in p and "<no>" not in p and view.sent_prompt("", "") == ""
def test_true_but_for_one_other_random():
    m = "The sources say this, but about «Knee replacement», not about what was asked."
    v = {"object": "eos.evaluation", "recommendation": {"action": "VERIFY", "flagged": True, "status": "OK"}, "sentences": [{"id": 0, "start": 0, "end": 5, "text": "Ab cd", "status": "unverified", "cause": "question_scope_not_confirmed", "question_scope": {"outcome": "not_confirmed", "message": m}}]}
    x = view.build(Outcome(True, 200, v), "q", [{"text": "t"}], "Ab cd"); assert x["sentences"][0]["other_source"] == m and "Knee replacement" in view.report(x) and "<mark>❓" in view.highlighted(x) and "Knee replacement" in service.corrections(x)
    v["sentences"][0].update(status="verified", cause="", question_scope={"outcome": "confirmed"}); assert view.build(Outcome(True, 200, v), "q", [{"text": "t"}], "Ab cd")["sentences"][0]["other_source"] == ""
def test_answer_stopped_whole_and_date_wrong():
    v = {"object": "eos.evaluation", "recommendation": {"action": "REGENERATE", "flagged": True, "status": "OK", "reason": "not_localized"}, "sentences": [{"id": 0, "start": 0, "end": 2, "text": "Ab", "status": "unverified", "cause": "not_localized"}]}
    assert "does not hold as a whole" in view.report(view.build(Outcome(True, 200, v), "q", [{"text": "t"}], "Ab"))
    assert service.evaluation_body("q", [], "a", as_of="31/02/2026")["as_of"] == "31/02/2026" and service.evaluation_body("q", [], "a", as_of="31/12/2025")["as_of"] == "2025-12-31"      # EOS rejects the first: never "today" in silence
