"""End-to-end: upload the three synthetic documents and check the reconstructed timeline."""
from tests.conftest import upload_samples


def _timeline(c, pid, **params):
    r = c.get(f"/api/patients/{pid}/timeline", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_full_pipeline_timeline(admin, patient):
    pid = patient["id"]
    up = upload_samples(admin, pid)
    assert len(up["uploaded"]) == 3
    tl = _timeline(admin, pid)
    dates = [i["event"]["event_date"] for i in tl["dated"]]
    assert dates == sorted(dates)
    assert dates[0] == "2018-01-01"  # hypertension "since 2018"
    assert tl["undated"], "events with no known date must be listed separately"
    assert all(i["event"]["event_date"] is None for i in tl["undated"])
    # Partial date flagged as uncertain.
    feb = next(i for i in tl["dated"] if i["event"]["date_text"] == "February 2024")
    assert feb["uncertain_date"] and "month" in feb["uncertainty_reasons"][0]
    # Newest-first ordering.
    newest = [i["event"]["event_date"] for i in _timeline(admin, pid, order="newest")["dated"]]
    assert newest == sorted(newest, reverse=True)


def test_timeline_filters_and_search(admin, patient):
    pid = patient["id"]
    upload_samples(admin, pid)
    procs = _timeline(admin, pid, event_type="procedure")
    assert procs["dated"] and all(i["event"]["event_type"] == "procedure" for i in procs["dated"] + procs["undated"])
    found = _timeline(admin, pid, q="metformin")
    assert all("metformin" in (i["event"]["title"] + i["event"]["description"]).lower() for i in found["dated"] + found["undated"])


def test_source_reference_accuracy_via_api(admin, patient):
    pid = patient["id"]
    upload_samples(admin, pid)
    for e in admin.get(f"/api/patients/{pid}/events").json():
        doc = admin.get(f"/api/documents/{e['document_id']}").json()
        page = next(p for p in doc["pages"] if p["page_number"] == e["source_page"])
        assert page["text"][e["source_start"]:e["source_end"]] == e["source_text"]


def test_relationship_graph(admin, patient):
    pid = patient["id"]
    upload_samples(admin, pid)
    g = admin.get(f"/api/patients/{pid}/relationships").json()
    node_ids = {n["id"] for n in g["nodes"]}
    assert g["edges"] and all(e["source"] in node_ids and e["target"] in node_ids for e in g["edges"])
    types = {e["relationship_type"] for e in g["edges"]}
    assert "BEFORE" in types
    assert any(e["method"] == "explicit_text" for e in g["edges"])  # "two weeks after discharge"/"after PCI"
    undated = {n["id"] for n in g["nodes"] if n["event_date"] is None}
    assert not any(e["method"] == "date_comparison" and ({e["source"], e["target"]} & undated) for e in g["edges"])


def test_verify_correct_and_reject(admin, patient):
    pid = patient["id"]
    upload_samples(admin, pid, {"01_consultation_note_SYN-0001.txt"})
    events = admin.get(f"/api/patients/{pid}/events").json()
    appendix = next(e for e in events if "appendectomy" in e["title"])
    # Correct an undated event with a year-precision date.
    r = admin.put(f"/api/events/{appendix['id']}", json={"event_date": "1995-06-15", "date_precision": "year"})
    body = r.json()
    assert body["verification_status"] == "corrected" and body["event_date"] == "1995-01-01" and body["event_date_end"] == "1995-12-31"
    assert body["date_source"] == "manual"
    tl = _timeline(admin, pid)
    assert appendix["id"] in [i["event"]["id"] for i in tl["dated"]]
    # Reject an event: it leaves the timeline.
    victim = events[0]["id"]
    assert admin.post(f"/api/events/{victim}/verify", json={"status": "rejected"}).json()["verification_status"] == "rejected"
    tl = _timeline(admin, pid)
    assert victim not in [i["event"]["id"] for i in tl["dated"] + tl["undated"]]
    # Invalid correction
    assert admin.put(f"/api/events/{appendix['id']}", json={"event_type": "nonsense"}).status_code == 422


def test_summary_and_exports(admin, patient):
    pid = patient["id"]
    upload_samples(admin, pid)
    s = admin.get(f"/api/patients/{pid}/summary").json()
    assert s["events_included"] == 0 and s["events_excluded_unverified"] > 0
    ev_id = admin.get(f"/api/patients/{pid}/events").json()[0]["id"]
    admin.post(f"/api/events/{ev_id}/verify", json={"status": "verified"})
    s = admin.get(f"/api/patients/{pid}/summary").json()
    assert s["events_included"] == 1
    csv_r = admin.get(f"/api/patients/{pid}/export", params={"format": "csv"})
    assert csv_r.status_code == 200 and "text/csv" in csv_r.headers["content-type"]
    lines = csv_r.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("event_id,event_type")
    pdf_r = admin.get(f"/api/patients/{pid}/export", params={"format": "pdf"})
    assert pdf_r.status_code == 200 and pdf_r.content.startswith(b"%PDF")


def test_duplicate_review_flow(admin, patient):
    pid = patient["id"]
    note = b"Date of visit: 10/02/2024\nUnderwent coronary angiography on 03/03/2024 at City General Hospital."
    for name in ("a.txt", "b.txt"):
        admin.post("/api/documents/upload", data={"patient_id": str(pid)}, files=[("files", (name, note, "text/plain"))])
    dups = admin.get(f"/api/patients/{pid}/duplicates").json()
    assert dups and dups[0]["status"] == "pending"
    # Candidates are not merged automatically.
    before = len(_timeline(admin, pid)["dated"])
    r = admin.post(f"/api/duplicates/{dups[0]['id']}/review", json={"status": "confirmed"})
    assert r.json()["status"] == "confirmed"
    assert len(_timeline(admin, pid)["dated"]) == before - 1
    # The confirmed decision survives re-analysis.
    assert admin.get(f"/api/patients/{pid}/duplicates").json()[0]["status"] == "confirmed"


def test_dashboard_counts_from_database(admin, patient):
    d0 = admin.get("/api/dashboard").json()
    assert d0["total_documents"] == 0 and d0["total_events"] == 0
    upload_samples(admin, patient["id"])
    d = admin.get("/api/dashboard").json()
    assert d["total_documents"] == 3
    assert d["total_events"] == d["events_requiring_verification"] > 0
    assert sum(d["events_by_type"].values()) == d["total_events"]
    assert d["recent_patients"][0]["internal_patient_code"] == "SYN-0001"


def test_patient_crud(admin):
    r = admin.post("/api/patients", json={"internal_patient_code": "bad code!"})
    assert r.status_code == 422
    p = admin.post("/api/patients", json={"internal_patient_code": "SYN-0009", "notes": "demo"}).json()
    assert admin.post("/api/patients", json={"internal_patient_code": "SYN-0009"}).status_code == 409
    assert admin.put(f"/api/patients/{p['id']}", json={"notes": "updated"}).json()["notes"] == "updated"
    assert admin.delete(f"/api/patients/{p['id']}").status_code == 204
    assert admin.get(f"/api/patients/{p['id']}").status_code == 404

