"""Load the three SYNTHETIC sample documents for a demo patient and process them.

    python scripts/seed_demo.py --email admin@example.org

The user must already exist (register through the UI first). The patient is marked synthetic.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import Document, Patient, User  # noqa: E402
from app.services.processing import enqueue, run_job  # noqa: E402
from app.services.storage import save_encrypted  # noqa: E402

import os  # noqa: E402

SAMPLES = Path(os.environ.get("SAMPLE_DATA_DIR", Path(__file__).resolve().parents[2] / "sample_data"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--code", default="SYN-0001")
    args = ap.parse_args()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.lower()))
        if user is None:
            sys.exit(f"No user {args.email}. Register in the app first.")
        patient = db.scalar(select(Patient).where(Patient.internal_patient_code == args.code))
        if patient is None:
            patient = Patient(internal_patient_code=args.code, is_synthetic=True, created_by=user.id,
                              notes="SYNTHETIC demonstration patient — fictional data")
            db.add(patient)
            db.commit()
        jobs = []
        for path in sorted(SAMPLES.glob("*.txt")):
            data = path.read_bytes()
            rel, digest = save_encrypted(data, patient.id)
            doc = Document(patient_id=patient.id, filename=path.name, file_type="txt", storage_path=rel,
                           size_bytes=len(data), sha256=digest, uploaded_by=user.id)
            db.add(doc)
            db.commit()
            jobs.append(enqueue(db, doc).id)
    for job_id in jobs:
        run_job(job_id)
        print(f"processed job {job_id}")
    print(f"Done. Open the timeline for patient {args.code}.")


if __name__ == "__main__":
    main()
