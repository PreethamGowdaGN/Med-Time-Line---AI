"""Download and verify the configured BioBERT NER checkpoints and the Sentence-BERT model.

Run once after installing requirements (needs internet access to huggingface.co):
    python scripts/download_models.py
It loads every model and runs a test sentence, so a successful run proves inference works.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.nlp.biobert_model import BioBertNER  # noqa: E402

SENTENCE = "The patient was diagnosed with type 2 diabetes mellitus and started on metformin 500 mg."


def main() -> None:
    s = get_settings()
    print(f"Base model (reference, not used for tagging): {s.base_model}")
    ner = BioBertNER(s.ner_model_list)
    ner.load()
    for p in ner.predict(SENTENCE):
        print(f"  {p.label:<11} {p.text!r:<32} score={p.score:.3f}  [{p.model}]")
    from sentence_transformers import SentenceTransformer

    SentenceTransformer(s.sbert_model).encode(["test"])
    print(f"Sentence-BERT OK: {s.sbert_model}")


if __name__ == "__main__":
    main()
