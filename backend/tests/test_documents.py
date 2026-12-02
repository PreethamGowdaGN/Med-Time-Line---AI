import io

import pymupdf as fitz
import pytest
from docx import Document as Docx
from PIL import Image, ImageDraw, ImageFont

from app.services.text_extraction import ExtractionError, detect_type, extract_text


def _pdf(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    return doc.tobytes()


def _scanned_pdf(text: str) -> bytes:
    img = Image.new("RGB", (1700, 400), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 48)
    except OSError:
        font = ImageFont.load_default(size=48)
    draw.text((40, 150), text, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    doc = fitz.open()
    page = doc.new_page(width=850, height=200)
    page.insert_image(page.rect, stream=buf.getvalue())
    return doc.tobytes()


def test_pdf_text_extraction_keeps_pages():
    pages = extract_text("pdf", _pdf(["Admitted on 02/03/2024 with chest pain.", "Discharged on 06/03/2024."]))
    assert [p.page_number for p in pages] == [1, 2]
    assert "02/03/2024" in pages[0].text and "Discharged" in pages[1].text
    assert not any(p.ocr_used for p in pages)


def test_scanned_pdf_uses_ocr():
    pages = extract_text("pdf", _scanned_pdf("Metformin started 14 January 2024"))
    assert pages[0].ocr_used
    assert "metformin" in pages[0].text.lower()


def test_docx_extraction():
    d = Docx()
    d.add_paragraph("Date of visit: 14/01/2024")
    d.add_paragraph("Started on metformin 500 mg twice daily.")
    buf = io.BytesIO()
    d.save(buf)
    pages = extract_text("docx", buf.getvalue())
    assert "metformin 500 mg" in pages[0].text


def test_file_validation():
    assert detect_type("a.pdf", b"%PDF-1.7 ...") == "pdf"
    with pytest.raises(ExtractionError):
        detect_type("a.exe", b"MZ")
    with pytest.raises(ExtractionError):
        detect_type("fake.pdf", b"not a pdf")
    with pytest.raises(ExtractionError):
        detect_type("bin.txt", b"\x00\x01\x02")


def test_upload_multiple_formats_and_process(admin, patient):
    d = Docx()
    d.add_paragraph("Date of visit: 10/02/2024")
    d.add_paragraph("Diagnosed with asthma. Started on salbutamol 100 mcg sos.")
    buf = io.BytesIO()
    d.save(buf)
    files = [
        ("files", ("note.txt", b"Date of visit: 05/01/2024\nSeen in clinic with fever.", "text/plain")),
        ("files", ("report.pdf", _pdf(["Lipid profile on 12/02/2024 showed LDL 140 mg/dL."]), "application/pdf")),
        ("files", ("letter.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
        ("files", ("virus.exe", b"MZ....", "application/octet-stream")),
        ("files", ("empty.txt", b"", "text/plain")),
    ]
    r = admin.post("/api/documents/upload", data={"patient_id": str(patient["id"])}, files=files)
    body = r.json()
    assert r.status_code == 201
    assert len(body["uploaded"]) == 3
    assert {x["filename"] for x in body["rejected"]} == {"virus.exe", "empty.txt"}
    for doc in body["uploaded"]:
        st = admin.get(f"/api/documents/{doc['id']}/status").json()
        assert st["processing_status"] == "completed", st
    detail = admin.get(f"/api/documents/{body['uploaded'][1]['id']}").json()
    assert detail["file_type"] == "pdf" and detail["pages"][0]["text"]
    assert any(e["entity_type"] == "TEST" for e in detail["entities"])


def test_file_size_limit(admin, patient, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    big = b"a" * (1024 * 1024 + 10)
    r = admin.post("/api/documents/upload", data={"patient_id": str(patient["id"])}, files=[("files", ("big.txt", big, "text/plain"))])
    assert r.json()["rejected"][0]["reason"].startswith("File exceeds")


def test_files_are_encrypted_at_rest_and_download_is_restricted(admin, patient):
    from pathlib import Path

    from app.config import get_settings
    from app.database import SessionLocal
    from app.models import Document

    plaintext = b"Date of visit: 05/01/2024\nSeen in clinic with fever."
    r = admin.post("/api/documents/upload", data={"patient_id": str(patient["id"])}, files=[("files", ("n.txt", plaintext, "text/plain"))])
    did = r.json()["uploaded"][0]["id"]
    with SessionLocal() as db:
        path = Path(get_settings().storage_dir) / db.get(Document, did).storage_path
    stored = path.read_bytes()
    assert b"fever" not in stored and stored != plaintext
    dl = admin.get(f"/api/documents/{did}/file")
    assert dl.status_code == 200 and dl.content == plaintext
    admin.post("/api/auth/logout")
    assert admin.get(f"/api/documents/{did}/file").status_code == 401


def test_delete_document_removes_file_and_events(admin, patient):
    from pathlib import Path

    from app.config import get_settings

    r = admin.post("/api/documents/upload", data={"patient_id": str(patient["id"])},
                   files=[("files", ("n.txt", b"Date of visit: 05/01/2024\nSeen in clinic with fever.", "text/plain"))])
    did = r.json()["uploaded"][0]["id"]
    assert admin.get(f"/api/patients/{patient['id']}/events").json()
    files_before = list(Path(get_settings().storage_dir).rglob("*.bin"))
    assert admin.delete(f"/api/documents/{did}").status_code == 204
    assert admin.get(f"/api/patients/{patient['id']}/events").json() == []
    assert len(list(Path(get_settings().storage_dir).rglob("*.bin"))) == len(files_before) - 1


def test_reprocess_and_status(admin, patient):
    r = admin.post("/api/documents/upload", data={"patient_id": str(patient["id"]), "auto_process": "false"},
                   files=[("files", ("n.txt", b"Admitted on 02/03/2024 with chest pain.", "text/plain"))])
    did = r.json()["uploaded"][0]["id"]
    assert admin.get(f"/api/documents/{did}/status").json()["processing_status"] == "uploaded"
    assert admin.post(f"/api/documents/{did}/process").status_code == 202
    assert admin.get(f"/api/documents/{did}/status").json()["processing_status"] == "completed"
    n = len(admin.get(f"/api/patients/{patient['id']}/events").json())
    admin.post(f"/api/documents/{did}/process")
    assert len(admin.get(f"/api/patients/{patient['id']}/events").json()) == n  # no duplication on reprocess
