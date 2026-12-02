"""BioBERT integration tests.

1. Stub pipeline   — checks label mapping, chunk offsets, score filtering and that model
                     entities/scores flow into events and the database.
2. Local BERT      — builds a tiny randomly initialised BertForTokenClassification on disk and
                     loads it through the *real* loader (AutoConfig + transformers pipeline),
                     proving the inference path executes. Its predictions are meaningless.
3. Real checkpoints — only with RUN_MODEL_TESTS=1 and Hugging Face access: loads the
                     configured BioBERT NER checkpoints and checks real predictions.
"""
import json
import os

import pytest

from app.nlp.biobert_model import BioBertNER, ModelUnavailable, map_label, set_biobert_ner
from app.nlp.entity_extraction import extract_entities

TEXT = "Diagnosed with type 2 diabetes mellitus. Started on metformin 500 mg twice daily."


def stub_factory(name):
    def pipe(text):
        out = []
        for term, label, score in (("type 2 diabetes mellitus", "DISEASE", 0.97), ("metformin", "CHEMICAL", 0.93), ("Started", "DISEASE", 0.2)):
            i = text.find(term)
            if i >= 0:
                out.append({"entity_group": label, "start": i, "end": i + len(term), "score": score, "word": term})
        return out

    return pipe


def test_label_mapping():
    assert map_label("B-Disease") == "DISEASE"
    assert map_label("CHEMICAL") == "MEDICATION"
    assert map_label("Drug") == "MEDICATION"
    assert map_label("Sign_symptom") == "SYMPTOM"


def test_stub_pipeline_entities_offsets_and_scores():
    ner = BioBertNER(["stub/biobert-ner"], pipeline_factory=stub_factory)
    text = "Note.\n" + TEXT
    ents = extract_entities(text, ner=ner)
    model_ents = [e for e in ents if e.method.startswith("biobert:")]
    assert {(e.type, e.text) for e in model_ents} == {("DISEASE", "type 2 diabetes mellitus"), ("MEDICATION", "metformin")}
    for e in model_ents:
        assert text[e.start:e.end] == e.text  # offsets shifted correctly from chunk to page
        assert 0 < e.confidence <= 1
    assert not any(e.text == "Started" for e in ents)  # below NER_MIN_SCORE
    # Lexicon still adds types the checkpoints do not cover; lexicon DISEASE/MEDICATION lists are off.
    assert ("DOSAGE", "500 mg twice daily") in {(e.type, e.text) for e in ents}


def test_biobert_mode_end_to_end_with_stub(admin, patient, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "nlp_mode", "biobert")
    set_biobert_ner(BioBertNER(["stub/biobert-ner"], pipeline_factory=stub_factory))
    from app.nlp import duplicate_detection

    duplicate_detection.set_embedder(duplicate_detection.LexicalEmbedder())
    try:
        r = admin.post("/api/documents/upload", data={"patient_id": str(patient["id"])},
                       files=[("files", ("n.txt", ("Date of visit: 14/01/2024\n" + TEXT).encode(), "text/plain"))])
        doc = admin.get(f"/api/documents/{r.json()['uploaded'][0]['id']}").json()
        assert doc["nlp_extractor"].startswith("biobert[")
        scored = [e for e in doc["entities"] if e["confidence"] is not None]
        assert scored and all(e["extraction_method"].startswith("biobert:") for e in scored)
        events = admin.get(f"/api/patients/{patient['id']}/events").json()
        rx = next(e for e in events if e["event_type"] == "prescription")
        assert rx["confidence"] == pytest.approx(0.93) and rx["extraction_method"] == "rules+biobert"
    finally:
        set_biobert_ner(None)
        duplicate_detection.set_embedder(None)


def test_model_load_failure_fails_job_loudly(admin, patient, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "nlp_mode", "biobert")
    monkeypatch.setattr(get_settings(), "ner_models", "/nonexistent/checkpoint")
    set_biobert_ner(None)
    r = admin.post("/api/documents/upload", data={"patient_id": str(patient["id"])},
                   files=[("files", ("n.txt", TEXT.encode(), "text/plain"))])
    st = admin.get(f"/api/documents/{r.json()['uploaded'][0]['id']}/status").json()
    assert st["processing_status"] == "failed"
    assert "Could not load NER checkpoint" in st["error_message"]
    set_biobert_ner(None)


def _tiny_bert(path, id2label):
    from transformers import BertConfig, BertForTokenClassification, BertTokenizerFast

    words = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"] + sorted(set(TEXT.lower().replace(".", " .").split())) + ["."]
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "vocab.txt"), "w") as f:
        f.write("\n".join(words))
    tok = BertTokenizerFast(vocab_file=os.path.join(path, "vocab.txt"), do_lower_case=True)
    cfg = BertConfig(vocab_size=len(words), hidden_size=32, num_hidden_layers=1, num_attention_heads=2,
                     intermediate_size=64, id2label=id2label, label2id={v: k for k, v in id2label.items()})
    BertForTokenClassification(cfg).save_pretrained(path)
    tok.save_pretrained(path)
    return path


def test_real_transformers_pipeline_with_local_bert(tmp_path):
    path = _tiny_bert(str(tmp_path / "tiny-bert-ner"), {0: "O", 1: "B-Disease", 2: "I-Disease", 3: "B-Chemical", 4: "I-Chemical"})
    ner = BioBertNER([path])
    ner.load()
    assert ner.loaded_models == [path]
    preds = ner.predict(TEXT, offset=10)
    for p in preds:  # random weights: we only check the contract, not accuracy
        assert p.label in {"DISEASE", "MEDICATION"}
        assert TEXT[p.start - 10:p.end - 10] == p.text
        assert 0 <= p.score <= 1


def test_checkpoint_without_ner_head_is_refused(tmp_path):
    from transformers import BertConfig

    path = tmp_path / "base-like"
    path.mkdir()
    (path / "config.json").write_text(json.dumps({**BertConfig(hidden_size=32, num_hidden_layers=1, num_attention_heads=2, intermediate_size=64).to_dict(), "model_type": "bert"}))
    with pytest.raises(ModelUnavailable, match="not a fine-tuned token classifier"):
        BioBertNER([str(path)]).load()


@pytest.mark.skipif(os.environ.get("RUN_MODEL_TESTS") != "1", reason="set RUN_MODEL_TESTS=1 (needs Hugging Face access)")
def test_real_biobert_checkpoints():
    from app.config import get_settings

    ner = BioBertNER(get_settings().ner_model_list)
    ner.load()
    preds = ner.predict("The patient was diagnosed with type 2 diabetes mellitus and started on metformin.")
    labels = {(p.label, p.text.lower()) for p in preds}
    assert any(l == "DISEASE" and "diabetes" in t for l, t in labels)
    assert any(l == "MEDICATION" and "metformin" in t for l, t in labels)
