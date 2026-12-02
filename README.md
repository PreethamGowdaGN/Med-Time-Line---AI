# MedTimeline AI

**An NLP-based framework for multi-document medical event extraction, temporal reasoning and patient history reconstruction using BioBERT.**

MedTimeline AI turns unstructured medical documents (prescriptions, lab reports, discharge summaries, consultation and follow-up notes) into a structured, chronological, source-linked patient timeline that healthcare professionals review and verify.

> **Scope.** This is a document organisation and information-extraction tool. It does not diagnose, recommend treatment or replace healthcare professionals. Use synthetic data for development and demonstrations; do not load real patient data without proper authorisation and safeguards.

---

## 1. Architecture

```
 Browser
   │
   ▼
 Vercel Services
 ├─ Next.js frontend (React + Tailwind, Recharts, React Flow)
 └─ FastAPI backend (/api/*)
    ├─ Auth: server-side sessions (httpOnly cookie), Argon2id, RBAC, audit log
    ├─ Storage: Fernet-encrypted files (Supabase private bucket on Vercel; local disk otherwise)
    ├─ Background jobs: FastAPI BackgroundTasks + processing_jobs table
    └─ PostgreSQL (SQLAlchemy 2 + Alembic) ──► Supabase PostgreSQL + private object storage

 NLP pipeline (app/nlp)
   │
   ▼
 Stage 1 preprocessing.py      clean text, punctuation-based sentence split, chunk ≤1000 chars, keep page offsets
 Stage 2 entity_extraction.py  BioBERT token classification (DISEASE, MEDICATION, scored) + lexicons/regex
                               (SYMPTOM, PROCEDURE, TEST, BODY_PART, DOSAGE, unscored) + DATE/DURATION
 Stage 3 event_extraction.py   trigger rules + NegEx-style negation → typed events with source passage & offsets
 Stage 4 temporal_extraction.py exact / month / year / relative / duration expressions, dateparser normalisation
 Stage 5 temporal_reasoning.py interval algebra over partial dates + explicit cue phrases → BEFORE/AFTER/DURING/
                               OVERLAPS/EQUAL; conflict detection
 Stage 6 duplicate_detection.py Sentence-BERT similarity → duplicate *candidates* for human review
 Stage 7 timeline_generator.py chronological ordering; undated events kept separately; uncertainty flags
 Stage 8 summarizer.py         extractive, verified-only, source-referenced summary
```

**Why the browser talks to `/api` on the frontend's own origin:** Vercel Services routes `/api/*` to FastAPI on the same origin, so the session cookie stays first-party (`SameSite=Lax`) and no cross-origin credentials are needed. Local `next dev` uses the `BACKEND_URL` rewrite. All mutating requests must also carry `X-Requested-With: MedTimeline` (CSRF defence).

### Honest notes on the NLP

* `dmis-lab/biobert-base-cased-v1.2` is a **pretrained language model with no NER head**. The app loads BioBERT checkpoints **fine-tuned for token classification** (default: `alvaroalon2/biobert_diseases_ner` — BC5CDR/NCBI disease, and `alvaroalon2/biobert_chemical_ner` — BC5CDR/BC4CHEMD chemicals/drugs). The loader rejects a checkpoint without NER labels.
* Those checkpoints only recognise **diseases and chemicals/drugs**. Symptoms, procedures, tests, body parts and dosages come from curated lexicons and regular expressions, and are labelled as such. For model-based coverage of those types, fine-tune BioBERT on a dataset that has them with `backend/training/finetune_biobert_ner.py` (e.g. n2c2 2018 Track 2 for medications/dosages — requires a data-use agreement).
* **Confidence is never invented.** Entity confidence is the model's probability; rule/lexicon entities have none (`null`, shown as "No model score"). Event confidence is the mean model probability of its supporting entities, or `null`.
* Event extraction and temporal reasoning are **rule-based**. A fine-tuned BERT temporal-relation classifier (e.g. on i2b2-2012 TLINKs) is an extension, not implemented.
* If a BioBERT checkpoint cannot be loaded in `NLP_MODE=biobert`, processing **fails with a clear error**; it does not silently fall back. `NLP_MODE=lexicon` exists for offline development and tests, and every result it produces is marked `lexicon-only (development mode — no model)`.
* If Sentence-BERT cannot be loaded, duplicate detection falls back to token overlap and records the method as `lexical-jaccard`.

---

## 2. Project structure

```
medtimeline-ai/
├── backend/
│   ├── app/
│   │   ├── main.py  config.py  database.py
│   │   ├── models/        users, sessions, patients, patient_access, documents, document_pages,
│   │   │                  extracted_entities, events, event_entities, temporal_relationships,
│   │   │                  duplicate_candidates, processing_jobs, audit_logs
│   │   ├── schemas/       Pydantic request/response models
│   │   ├── routers/       auth, admin, patients, documents, events, timeline, reports, dashboard
│   │   ├── services/      storage (encryption), text_extraction (PDF/OCR/DOCX/TXT), processing,
│   │   │                  analysis (relations/duplicates/conflicts), reports (PDF/CSV)
│   │   ├── nlp/           biobert_model, entity_extraction, event_extraction, temporal_extraction,
│   │   │                  temporal_reasoning, duplicate_detection, timeline_generator, summarizer, lexicons
│   │   ├── security/      passwords, sessions, deps (RBAC), crypto, audit
│   │   └── utils/
│   ├── migrations/        Alembic (0001 initial schema)
│   ├── training/          finetune_biobert_ner.py
│   ├── scripts/           generate_key.py, download_models.py, seed_demo.py
│   ├── tests/             61 tests
│   ├── requirements.txt  Dockerfile  .env.example
├── frontend/
│   ├── app/               page.tsx (landing), login, register, (app)/dashboard, patients, patients/[id],
│   │                      upload, events, documents/[id], timeline, relationships, reports, settings
│   ├── components/        layout, ui, documents, events, timeline, charts
│   ├── services/          api.ts, auth.tsx
│   ├── hooks/  types/  lib/
├── sample_data/           three SYNTHETIC documents for patient SYN-0001
├── docker-compose.yml  render.yaml
```

---

## 3. Installation

Requirements: Python 3.11+ (tested on 3.13), Node.js 20+ (tested on 22), PostgreSQL 14+ (tested on 16), Tesseract OCR.

```bash
# Tesseract
sudo apt-get install tesseract-ocr        # macOS: brew install tesseract

# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU build, much smaller
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install
```

## 4. Environment setup

```bash
cd backend
cp .env.example .env
python scripts/generate_key.py          # paste the output into FILE_ENCRYPTION_KEY
cd ../frontend
cp .env.example .env.local              # BACKEND_URL=http://localhost:8000
```

Key variables (backend): `DATABASE_URL`, `FILE_ENCRYPTION_KEY`, `NLP_MODE`, `NER_MODELS`, `COOKIE_SECURE`, `CORS_ORIGINS`, `PUBLIC_APP_URL`, `ALLOW_REGISTRATION`, `DATE_ORDER` (`DMY` for 03/04/2024 = 3 April; `MDY` for US). See `backend/.env.example`.

Secrets live only in environment variables / your host's secret manager. `.env` files are git-ignored.

## 5. Database setup

```bash
sudo -u postgres psql -c "CREATE USER medtimeline PASSWORD 'medtimeline';"
sudo -u postgres psql -c "CREATE DATABASE medtimeline OWNER medtimeline;"
cd backend
alembic upgrade head                   # creates all tables and indexes
# after changing models:  alembic revision --autogenerate -m "describe change" && alembic upgrade head
```

## 6. NLP model setup

```bash
cd backend
python scripts/download_models.py      # downloads + runs the BioBERT NER checkpoints and Sentence-BERT
```
This prints the entities found in a test sentence, which proves inference works on your machine. Models are cached in `~/.cache/huggingface` (`HF_HOME`). Expect ~1.5–2 GB RAM for both NER checkpoints plus Sentence-BERT.

**Fine-tune your own BioBERT NER model** (optional, recommended for wider entity coverage):
```bash
pip install -r training/requirements-train.txt
python training/finetune_biobert_ner.py --hf-dataset ncbi/ncbi_disease --out models/biobert-ncbi-ner
# or your own de-identified, authorised CoNLL data:
python training/finetune_biobert_ner.py --train data/train.conll --dev data/dev.conll --out models/biobert-custom
# then: NER_MODELS=./models/biobert-custom   (comma-separate several checkpoints)
```
The script writes a seqeval report (`eval_report.txt`) computed on the held-out split. A GPU is strongly recommended.

No internet? Set `NLP_MODE=lexicon` to develop the rest of the app; results are clearly labelled as non-model output.

## 7. Local execution

```bash
# terminal 1
cd backend && source .venv/bin/activate
uvicorn app.main:app --reload --port 8000     # API docs: http://localhost:8000/docs

# terminal 2
cd frontend && npm run dev                     # http://localhost:3000
```

1. Open http://localhost:3000 → **Get started** → register. The **first account becomes Administrator**; later ones are healthcare professionals.
2. Create patient `SYN-0001` (tick *Synthetic*), go to **Upload Documents**, drop the three files from `sample_data/`.
3. Review events in **Event Extraction**, then open **Timeline**, **Relationship Analysis** and **Reports**.

Or seed the demo from the command line: `python scripts/seed_demo.py --email you@example.org`.

**Everything with Docker:** `cp backend/.env.example backend/.env` (set the key), then `docker compose up --build` → http://localhost:3000.

## 8. Testing

```bash
cd backend
pytest -q                                              # SQLite, offline (lexicon mode + local BERT tests)
TEST_DATABASE_URL=postgresql+psycopg://medtimeline:medtimeline@localhost:5432/medtimeline_test pytest -q
RUN_MODEL_TESTS=1 pytest tests/test_biobert.py -q      # also runs the real BioBERT checkpoints (needs HF access)

cd ../frontend
npm run typecheck && npm run build
```

Coverage: authentication, sessions, CSRF, login throttling, authorisation (cross-user isolation, admin grants, audit), upload validation (type, signature, size, empty), encryption at rest, PDF/DOCX/TXT extraction, OCR of a scanned PDF, BioBERT integration (stub pipeline, a locally built BERT token classifier run through the real `transformers` loader, refusal of a checkpoint without an NER head, load failure → failed job), entity extraction, event extraction, negation, temporal expressions (exact, partial, relative with and without anchor, impossible dates, durations), interval relations, chronological ordering with partial and unknown dates, explicit-cue relations, conflict detection (text vs dates, admission after discharge, duplicate date mismatch), duplicate candidates (thresholds, same-document and cross-type exclusion, no auto-merge, review persistence), timeline API, source-reference accuracy (stored offsets reproduce the passage exactly), verification/correction, summary, CSV/PDF export, dashboard counts.

## 9. Deployment

**Vercel + Supabase (free-tier deployment)**
1. Create a Supabase project on the Free plan. In Storage, create a **private** bucket named `medtimeline-private`; do not make it public.
2. In Vercel, import this repository and set **Root Directory** to the repository root. The root `vercel.json` deploys the Next.js frontend and FastAPI backend as Vercel Services and routes `/api/*` to FastAPI.
3. Add these environment variables in the Vercel project settings. Copy the database URL, project URL, and service-role/secret key directly from Supabase into Vercel; never commit them or post them in chat.
   * `ENVIRONMENT=production`
   * `DATABASE_URL=<Supabase transaction-pooler URI, using the postgresql+psycopg:// scheme>`
   * `STORAGE_BACKEND=supabase` (the backend also defaults to Supabase on Vercel)
   * `SUPABASE_URL=<Supabase project URL>`
   * `SUPABASE_SERVICE_ROLE_KEY=<Supabase server-side key>`
   * `SUPABASE_STORAGE_BUCKET=medtimeline-private`
   * `FILE_ENCRYPTION_KEY=<generate locally with backend/scripts/generate_key.py>`
   * `NLP_MODE=lexicon`, `COOKIE_SECURE=true`, `ALLOW_REGISTRATION=false`
   * `PUBLIC_APP_URL=https://<your-vercel-domain>`, `CORS_ORIGINS=https://<your-vercel-domain>`
4. Deploy. The backend build runs Alembic migrations against Supabase. Register the first account; it becomes the administrator even when open registration is disabled.

The Free plans are for demos and have quotas: Supabase can pause an inactive free project and includes limited database/storage space. This Vercel deployment uses lexicon-only NLP (not BioBERT/Sentence-BERT), standard-library sentence splitting, and PyMuPDF 1.x to fit Vercel's serverless function limit; serverless background processing may time out for large documents. Do not upload real patient data; the deployment is not HIPAA-compliant or a substitute for a reviewed production environment. Use synthetic data only.

**Alternative self-hosted deployment:** `render.yaml` describes a FastAPI service, managed PostgreSQL, and persistent disk for Render; check the provider's current pricing before using it. Docker can also run the backend locally or on a host you manage. In either case, configure `FILE_ENCRYPTION_KEY`, `COOKIE_SECURE=true`, and `PUBLIC_APP_URL`, run `alembic upgrade head`, and set `ALLOW_REGISTRATION=false` after creating the first administrator.

**Production checklist:** HTTPS everywhere; `COOKIE_SECURE=true`; strong DB password; encrypted volume/disk for storage and database (provider-level encryption at rest); back up `FILE_ENCRYPTION_KEY` separately from data; restrict registration; review audit logs; run the processing worker on a single instance (BackgroundTasks run in-process — use a queue such as Celery/RQ to scale out); a shared store such as Redis for login throttling across instances.

---

## API overview

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/register` `POST /api/auth/login` `POST /api/auth/logout` `GET /api/auth/me` |
| Patients | `POST/GET /api/patients` `GET/PUT/DELETE /api/patients/{id}` |
| Documents | `POST /api/documents/upload` `GET /api/documents` `GET/DELETE /api/documents/{id}` `GET /api/documents/{id}/file` |
| Processing | `POST /api/documents/{id}/process` `GET /api/documents/{id}/status` |
| Events | `GET /api/patients/{id}/events` `GET /api/events` (queue) `GET/PUT /api/events/{id}` `POST /api/events/{id}/verify` |
| Duplicates | `GET /api/patients/{id}/duplicates` `POST /api/duplicates/{id}/review` |
| Timeline | `GET /api/patients/{id}/timeline` `GET /api/patients/{id}/relationships` |
| Reports | `GET /api/patients/{id}/summary` `GET /api/patients/{id}/export?format=pdf\|csv` |
| Admin | `GET /api/admin/users` `PATCH /api/admin/users/{id}` `GET/POST/DELETE /api/admin/patients/{id}/access` `GET /api/admin/audit-logs` |
| Health | `GET /health` `GET /health/ready` · interactive docs at `/docs` |

## Known limitations

* Rule-based event triggers and temporal reasoning favour precision on common clinical phrasing; unusual phrasing will be missed — the verification queue exists for this.
* "In childhood", "recently" and similar vague expressions are deliberately not converted to dates.
* DOCX files have no fixed pagination, so all DOCX content is page 1.
* OCR quality depends on scan quality; OCR pages are flagged in the UI.
