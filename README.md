# MedTimeline AI

**An NLP-based framework for multi-document medical event extraction, temporal reasoning and patient history reconstruction using BioBERT.**

MedTimeline AI turns unstructured medical documents (prescriptions, lab reports, discharge summaries, consultation and follow-up notes) into a structured, chronological, source-linked patient timeline that healthcare professionals review and verify.

> **Scope.** This is a document organisation and information-extraction tool. It does not diagnose, recommend treatment or replace healthcare professionals. Use synthetic data for development and demonstrations; do not load real patient data without proper authorisation and safeguards.

---

## 1. Architecture

```
 Browser ──► Next.js (Vercel)  ── /api/* rewrite ──►  FastAPI (Render / Docker)
             React + Tailwind                          │
             shadcn-style UI, Recharts, React Flow     ├─ Auth: server-side sessions (httpOnly cookie), Argon2id, RBAC, audit log
                                                       ├─ Storage: Fernet-encrypted files on disk
                                                       ├─ Background jobs: FastAPI BackgroundTasks + processing_jobs table
                                                       ├─ NLP pipeline (app/nlp) ─────────────────────────────┐
                                                       └─ PostgreSQL (SQLAlchemy 2 + Alembic)                  │
                                                                                                               ▼
 Stage 1 preprocessing.py      clean text, sentence split (spaCy sentencizer), chunk ≤1000 chars, keep page offsets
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

**Why the browser talks to `/api` on the frontend's own origin:** Next.js rewrites `/api/*` to the backend, so the session cookie stays first-party (`SameSite=Lax`) and no cross-origin credentials are needed. All mutating requests must also carry `X-Requested-With: MedTimeline` (CSRF defence).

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

**Backend → Render** (or any Docker host)
1. Push the repo; in Render create a Blueprint from `render.yaml` (web service + managed PostgreSQL + 5 GB disk for encrypted files). Use a plan with ≥2 GB RAM.
2. Set `FILE_ENCRYPTION_KEY`, `CORS_ORIGINS` and `PUBLIC_APP_URL` (your Vercel URL) in the dashboard. `COOKIE_SECURE=true` is preset.
3. The container runs `alembic upgrade head` on start. Health checks: `/health` (liveness), `/health/ready` (database).
4. To avoid downloading models on each cold start, build with `--build-arg PRELOAD_MODELS=true`.
5. After creating your admin account, set `ALLOW_REGISTRATION=false`. To add colleagues, enable registration briefly, let them register, then manage roles, activation and patient access in **Settings**.

**Frontend → Vercel**
1. Import the repo, set **Root Directory** to `frontend`.
2. Environment variable `BACKEND_URL=https://<your-render-service>.onrender.com` (used by the `/api` rewrite; set it before building).
3. Deploy. The browser only ever talks to the Vercel origin.

If very large uploads through the Vercel rewrite are rejected by the platform's request-size limits, put the frontend and API behind one custom domain (e.g. a reverse proxy) so `/api` goes straight to the backend.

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
