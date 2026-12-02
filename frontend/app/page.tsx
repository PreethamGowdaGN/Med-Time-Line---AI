import Link from "next/link";
import {
  ArrowRight, Brain, CalendarClock, FileStack, FileText, GitBranch, Link2, Lock, ScanSearch,
  ShieldCheck, Stethoscope, UserCheck,
} from "lucide-react";
import { Logo } from "@/components/layout/logo";
import { Button } from "@/components/ui/button";

const STEPS = [
  { icon: FileStack, title: "Upload documents", text: "Add prescriptions, lab reports, discharge summaries and notes as PDF, DOCX or TXT. Scanned PDFs are read with OCR." },
  { icon: Brain, title: "Extract with BioBERT", text: "A BioBERT token classifier tags diseases and medicines; rules add tests, procedures, dosages and dates." },
  { icon: CalendarClock, title: "Reason about time", text: "Dates are normalised to the precision the text supports, relative phrases are resolved, and events are ordered." },
  { icon: UserCheck, title: "Review and export", text: "Professionals verify or correct each event, then export a source-linked timeline as PDF or CSV." },
];

const FEATURES = [
  { icon: GitBranch, title: "Temporal relationships", text: "BEFORE, AFTER, DURING, OVERLAPS and EQUAL links, each with the evidence behind it — and none where the documents are silent." },
  { icon: Link2, title: "Every event is source-linked", text: "Open the exact passage, page and document an event came from, highlighted in the extracted text." },
  { icon: ScanSearch, title: "Duplicates and conflicts", text: "Sentence-BERT proposes possible duplicates across documents; nothing is merged until a person confirms it." },
  { icon: CalendarClock, title: "Honest about dates", text: "Partial dates stay partial. Events with no stated date are listed separately instead of being given an invented one." },
  { icon: FileText, title: "Grounded summaries", text: "The history summary only lists verified, extracted events with their sources — no generated text." },
  { icon: Stethoscope, title: "Built for review", text: "A verification queue, inline corrections and an audit trail of who changed what." },
];

export default function Landing() {
  return (
    <div className="bg-white">
      <header className="sticky top-0 z-30 border-b border-line bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Logo />
          <nav className="hidden items-center gap-8 text-sm text-muted md:flex" aria-label="Sections">
            <a href="#how" className="hover:text-ink">How it works</a>
            <a href="#features" className="hover:text-ink">Features</a>
            <a href="#nlp" className="hover:text-ink">NLP technology</a>
            <a href="#security" className="hover:text-ink">Privacy</a>
          </nav>
          <div className="flex items-center gap-2">
            <Button asChild variant="ghost" size="sm"><Link href="/login">Sign in</Link></Button>
            <Button asChild size="sm"><Link href="/register">Get started</Link></Button>
          </div>
        </div>
      </header>

      <section className="border-b border-line bg-gradient-to-b from-brand-50/70 to-white">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-6 py-20 lg:grid-cols-2">
          <div>
            <p className="mb-4 inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-xs font-medium text-brand-700 ring-1 ring-brand-100">
              <Brain className="size-3.5" /> BioBERT-powered document intelligence
            </p>
            <h1 className="text-4xl font-semibold leading-tight tracking-tight text-ink sm:text-5xl">
              Turn Medical Documents Into Meaningful Timelines.
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-muted">
              A patient&apos;s history is often spread across prescriptions, lab reports, discharge summaries and notes.
              MedTimeline AI extracts the medical events in them and arranges them into one chronological,
              evidence-backed timeline that a professional can review.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild size="lg"><Link href="/register">Get Started <ArrowRight /></Link></Button>
              <Button asChild size="lg" variant="outline"><a href="#how">See how it works</a></Button>
            </div>
            <p className="mt-6 text-xs text-muted">
              A document organisation and information-extraction tool. It does not diagnose, recommend treatment or replace healthcare professionals.
            </p>
          </div>

          <figure className="rounded-2xl border border-line bg-white p-6 shadow-[0_10px_40px_-12px_rgba(36,86,207,0.25)]">
            <figcaption className="mb-4 flex items-center justify-between text-xs text-muted">
              <span className="font-medium text-ink">Example timeline</span>
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-amber-800">Illustration · fictional data</span>
            </figcaption>
            <ol className="relative space-y-5 border-l-2 border-brand-100 pl-6">
              {[
                ["14 Jan", "Consultation", "Polyuria and fatigue reported", "consult-note.pdf · p.1"],
                ["02 Mar", "Admission", "Presented with chest pain", "discharge.pdf · p.1"],
                ["03 Mar", "Procedure", "Coronary angiography", "discharge.pdf · p.1"],
                ["20 Mar", "Follow-up", "“two weeks after discharge”", "computed from relative date"],
              ].map(([d, t, s, src]) => (
                <li key={d} className="relative">
                  <span className="absolute -left-[31px] top-1 size-3 rounded-full border-2 border-white bg-brand-500 ring-2 ring-brand-100" />
                  <p className="text-xs font-medium text-brand-700">{d}</p>
                  <p className="text-sm font-semibold">{t}</p>
                  <p className="text-sm text-muted">{s}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">{src}</p>
                </li>
              ))}
            </ol>
          </figure>
        </div>
      </section>

      <section id="how" className="mx-auto max-w-6xl px-6 py-20">
        <h2 className="text-2xl font-semibold tracking-tight">How it works</h2>
        <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(({ icon: Icon, title, text }, i) => (
            <div key={title} className="rounded-2xl border border-line p-6">
              <div className="mb-4 flex items-center gap-3">
                <span className="flex size-9 items-center justify-center rounded-xl bg-brand-50 text-brand-600"><Icon className="size-4" /></span>
                <span className="text-xs font-medium text-muted">Step {i + 1}</span>
              </div>
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted">{text}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="features" className="border-y border-line bg-canvas">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-2xl font-semibold tracking-tight">Features</h2>
          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <div key={title} className="rounded-2xl border border-line bg-white p-6">
                <Icon className="mb-4 size-5 text-brand-600" />
                <h3 className="font-semibold">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="nlp" className="mx-auto max-w-6xl px-6 py-20">
        <div className="grid gap-12 lg:grid-cols-2">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">NLP technology</h2>
            <p className="mt-4 leading-relaxed text-muted">
              BioBERT (<code className="text-sm">dmis-lab/biobert-base-cased-v1.2</code>) is a language model pretrained on PubMed and PMC text.
              On its own it does not tag entities, so MedTimeline AI runs BioBERT checkpoints that have been fine-tuned for
              named-entity recognition, and ships a script to fine-tune your own on labelled data.
            </p>
          </div>
          <ol className="space-y-3 text-sm">
            {[
              ["Preprocessing", "Cleaning, sentence splitting and chunking with page offsets preserved"],
              ["Entity recognition", "BioBERT token classification for diseases and medicines, plus curated lexicons for tests, procedures, symptoms and dosages"],
              ["Event extraction", "Trigger rules with negation handling turn sentences into typed events"],
              ["Temporal expressions", "Exact, partial, relative and duration expressions, normalised with dateparser"],
              ["Temporal reasoning", "Interval comparison plus explicit cue phrases; conflicts are flagged, not hidden"],
              ["Duplicate detection", "Sentence-BERT similarity proposes candidates for human review"],
            ].map(([t, d], i) => (
              <li key={t} className="flex gap-4 rounded-xl border border-line p-4">
                <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-xs font-semibold text-white">{i + 1}</span>
                <div><p className="font-medium">{t}</p><p className="text-muted">{d}</p></div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="security" className="border-t border-line bg-brand-900 text-white">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <h2 className="text-2xl font-semibold tracking-tight">Privacy and security</h2>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {[
              [Lock, "Encrypted storage", "Uploaded files are encrypted at rest and only decrypted for authorised, audited downloads. Use HTTPS for transit."],
              [ShieldCheck, "Role-based access", "Administrators and authorised professionals only see the patient records they are permitted to access."],
              [UserCheck, "Audit trail", "Viewing, exporting, correcting and deleting records is logged with user and time."],
            ].map(([Icon, t, d]) => {
              const I = Icon as typeof Lock;
              return (
                <div key={t as string} className="rounded-2xl bg-white/5 p-6 ring-1 ring-white/10">
                  <I className="mb-4 size-5 text-brand-200" />
                  <h3 className="font-semibold">{t as string}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-brand-100">{d as string}</p>
                </div>
              );
            })}
          </div>
          <p className="mt-8 text-sm text-brand-200">Patients are identified by internal codes only. Use synthetic data for development and demonstrations.</p>
        </div>
      </section>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-8 text-xs text-muted">
          <Logo />
          <p>Information extraction for document review — not a medical device and not a source of clinical advice.</p>
        </div>
      </footer>
    </div>
  );
}
