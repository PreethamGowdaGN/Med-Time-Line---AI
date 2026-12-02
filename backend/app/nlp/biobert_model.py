"""BioBERT model loading.

IMPORTANT: dmis-lab/biobert-base-cased-v1.2 is a *pretrained language model*. It has no
token-classification head, so on its own it cannot tag entities. Entity recognition uses
BioBERT checkpoints that have been **fine-tuned for NER** (configured with NER_MODELS):

  * alvaroalon2/biobert_diseases_ner  — BioBERT fine-tuned on BC5CDR-disease + NCBI-disease
  * alvaroalon2/biobert_chemical_ner  — BioBERT fine-tuned on BC5CDR-chemical + BC4CHEMD

or a checkpoint you produce yourself from the base model with
backend/training/finetune_biobert_ner.py. At start-up each configured checkpoint is loaded
and its config is checked to confirm it is a BERT token classifier; the loader refuses a
checkpoint that has no classification labels instead of pretending it works.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from app.config import get_settings

logger = logging.getLogger("medtimeline.nlp")


class ModelUnavailable(RuntimeError):
    """Raised when NLP_MODE=biobert and a model cannot be loaded."""


@dataclass
class RawEntity:
    text: str
    label: str
    start: int
    end: int
    score: float
    model: str


def map_label(label: str) -> str:
    """Map checkpoint-specific labels to MedTimeline entity types."""
    l = label.upper().removeprefix("B-").removeprefix("I-")
    if any(k in l for k in ("DISEASE", "DISORDER", "PROBLEM", "DIAGNOS")):
        return "DISEASE"
    if any(k in l for k in ("CHEM", "DRUG", "MEDIC")):
        return "MEDICATION"
    if "SYMPTOM" in l or "SIGN" in l:
        return "SYMPTOM"
    if "PROCED" in l or "TREATMENT" in l:
        return "PROCEDURE"
    if "TEST" in l or "LAB" in l:
        return "TEST"
    if "DOS" in l:
        return "DOSAGE"
    if "ANAT" in l or "BODY" in l:
        return "BODY_PART"
    if "GENE" in l or "PROTEIN" in l:
        return "GENE"
    return l


class BioBertNER:
    """Wraps one or more Hugging Face token-classification pipelines."""

    def __init__(self, model_names: list[str], pipeline_factory=None):
        self.model_names = model_names
        self._pipelines: dict[str, object] = {}
        self._factory = pipeline_factory

    def load(self) -> None:
        if self._pipelines:
            return
        factory = self._factory
        if factory is None:
            try:
                from transformers import AutoConfig, pipeline
            except ImportError as exc:  # pragma: no cover - environment issue
                raise ModelUnavailable("transformers/torch are not installed") from exc

            def factory(name: str):
                cfg = AutoConfig.from_pretrained(name)
                labels = set((cfg.id2label or {}).values())
                if not labels or labels <= {"LABEL_0", "LABEL_1"}:
                    raise ModelUnavailable(
                        f"{name} has no NER labels — it is not a fine-tuned token classifier. "
                        "Use a fine-tuned BioBERT NER checkpoint (see training/)."
                    )
                if cfg.model_type != "bert":
                    logger.warning("%s is model_type=%s, not a BERT/BioBERT model", name, cfg.model_type)
                return pipeline("token-classification", model=name, aggregation_strategy="simple")

        for name in self.model_names:
            try:
                self._pipelines[name] = factory(name)
                logger.info("Loaded NER checkpoint %s", name)
            except ModelUnavailable:
                raise
            except Exception as exc:
                raise ModelUnavailable(f"Could not load NER checkpoint {name}: {exc}") from exc

    @property
    def loaded_models(self) -> list[str]:
        return list(self._pipelines)

    def predict(self, text: str, offset: int = 0) -> list[RawEntity]:
        """Run every checkpoint over one chunk. Offsets are shifted by `offset`."""
        self.load()
        out: list[RawEntity] = []
        for name, pipe in self._pipelines.items():
            for ent in pipe(text):
                word = text[ent["start"] : ent["end"]]
                if not word.strip():
                    continue
                out.append(
                    RawEntity(
                        text=word,
                        label=map_label(ent.get("entity_group") or ent.get("entity", "")),
                        start=ent["start"] + offset,
                        end=ent["end"] + offset,
                        score=float(ent["score"]),
                        model=name,
                    )
                )
        return out


_ner_singleton: BioBertNER | None = None
_lock = threading.Lock()


def get_biobert_ner() -> BioBertNER:
    global _ner_singleton
    with _lock:
        if _ner_singleton is None:
            ner = BioBertNER(get_settings().ner_model_list)
            ner.load()
            _ner_singleton = ner
        return _ner_singleton


def set_biobert_ner(ner: BioBertNER | None) -> None:
    """Inject a model (used by tests to exercise the BioBERT code path with a stub pipeline)."""
    global _ner_singleton
    _ner_singleton = ner


def model_status() -> dict:
    s = get_settings()
    return {
        "nlp_mode": s.nlp_mode,
        "base_model": s.base_model,
        "ner_models": s.ner_model_list,
        "ner_loaded": _ner_singleton.loaded_models if _ner_singleton else [],
        "sbert_model": s.sbert_model,
    }
