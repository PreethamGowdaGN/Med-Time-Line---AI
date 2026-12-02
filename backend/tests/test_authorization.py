from tests.conftest import make_client, register, upload_samples


def _setup():
    admin = make_client()
    register(admin, "admin@example.org")
    doc_a = make_client()
    a = register(doc_a, "a@example.org")
    doc_b = make_client()
    b = register(doc_b, "b@example.org")
    pid = doc_a.post("/api/patients", json={"internal_patient_code": "SYN-A1"}).json()["id"]
    return admin, doc_a, doc_b, a, b, pid


def test_professional_cannot_see_others_patients():
    admin, doc_a, doc_b, _, _, pid = _setup()
    assert doc_b.get(f"/api/patients/{pid}").status_code == 404
    assert doc_b.get(f"/api/patients/{pid}/timeline").status_code == 404
    assert doc_b.get(f"/api/patients/{pid}/export?format=csv").status_code == 404
    assert doc_b.get("/api/patients").json() == []
    assert doc_a.get(f"/api/patients/{pid}").status_code == 200
    assert admin.get(f"/api/patients/{pid}").status_code == 200


def test_documents_and_events_are_scoped():
    admin, doc_a, doc_b, _, _, pid = _setup()
    up = upload_samples(doc_a, pid, {"01_consultation_note_SYN-0001.txt"})
    did = up["uploaded"][0]["id"]
    events = doc_a.get(f"/api/patients/{pid}/events").json()
    assert events
    eid = events[0]["id"]
    assert doc_b.get(f"/api/documents/{did}").status_code == 404
    assert doc_b.get(f"/api/documents/{did}/file").status_code == 404
    assert doc_b.get(f"/api/events/{eid}").status_code == 404
    assert doc_b.post(f"/api/events/{eid}/verify", json={"status": "verified"}).status_code == 404
    assert doc_b.delete(f"/api/documents/{did}").status_code == 404
    r = doc_b.post("/api/documents/upload", data={"patient_id": str(pid)}, files=[("files", ("x.txt", b"hello", "text/plain"))])
    assert r.status_code == 404
    assert doc_b.get("/api/dashboard").json()["total_documents"] == 0


def test_admin_can_grant_and_revoke_access():
    admin, doc_a, doc_b, _, b, pid = _setup()
    assert admin.post(f"/api/admin/patients/{pid}/access", json={"user_id": b["id"]}).status_code == 204
    assert doc_b.get(f"/api/patients/{pid}").status_code == 200
    assert admin.delete(f"/api/admin/patients/{pid}/access/{b['id']}").status_code == 204
    assert doc_b.get(f"/api/patients/{pid}").status_code == 404


def test_admin_endpoints_require_admin():
    admin, doc_a, *_ = _setup()
    assert doc_a.get("/api/admin/users").status_code == 403
    assert doc_a.get("/api/admin/audit-logs").status_code == 403
    assert admin.get("/api/admin/users").status_code == 200


def test_sensitive_access_is_audited():
    admin, doc_a, _, _, _, pid = _setup()
    doc_a.get(f"/api/patients/{pid}")
    doc_a.get(f"/api/patients/{pid}/timeline")
    actions = [r["action"] for r in admin.get("/api/admin/audit-logs").json()]
    assert "patient.view" in actions and "timeline.view" in actions


def test_last_admin_cannot_demote_self():
    admin, *_ = _setup()
    me = admin.get("/api/auth/me").json()
    assert admin.patch(f"/api/admin/users/{me['id']}", json={"role": "professional"}).status_code == 400
