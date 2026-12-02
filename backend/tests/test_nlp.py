from datetime import date
from types import SimpleNamespace

from app.nlp.duplicate_detection import Embedder, LexicalEmbedder, find_duplicate_candidates
from app.nlp.entity_extraction import extract_entities
from app.nlp.event_extraction import DocumentContext, extract_events_from_page
from app.nlp.preprocessing import chunk_sentences, clean_text, split_sentences
from app.nlp.summarizer import build_summary
from app.nlp.temporal_extraction import extract_temporal_expressions, find_document_date
from app.nlp.temporal_reasoning import build_relationships, detect_conflicts, interval_relation, order_events
from tests.conftest import SAMPLES


# ------------------------------------------------------------------ preprocessing
def test_clean_text_preserves_paragraphs():
    t = clean_text("Line  one\r\n\r\n\r\n\r\nPara-\ngraph\x07 two\t\tend")
    assert t == "Line one\n\nParagraph two end"


def test_sentences_offsets_and_chunks():
    text = "Admitted on 02/03/2024.\nDate of visit: 14/01/2024\nSeen in clinic. Started metformin."
    sents = split_sentences(text)
    assert [text[s.start:s.end] for s in sents] == [s.text for s in sents]
    assert len(sents) == 4
    chunks = chunk_sentences(sents, max_chars=40)
    assert all(c.end - c.start <= 40 for c in chunks)
    assert chunks[0].start == 0 and chunks[-1].end == len(text)


def test_sentence_split_keeps_offsets_across_punctuation_and_lines():
    text = "First sentence! Second sentence?\nHeader: no period\nThird sentence."
    spans = split_sentences(text)
    assert [text[s.start:s.end] for s in spans] == [
        "First sentence!", "Second sentence?", "Header: no period", "Third sentence."
    ]


# ------------------------------------------------------------------ temporal extraction
def _one(text, ref=None):
    exprs = extract_temporal_expressions(text, ref)
    assert len(exprs) == 1, exprs
    return exprs[0]


def test_exact_dates_and_formats():
    assert _one("on 03/04/2024").value == date(2024, 4, 3)  # DMY
    assert _one("on 2024-04-03").value == date(2024, 4, 3)
    assert _one("on 3rd April 2024").value == date(2024, 4, 3)
    assert _one("on April 3, 2024").value == date(2024, 4, 3)
    assert _one("on 25/12/23").value == date(2023, 12, 25)
    assert _one("on 12/25/2023").value == date(2023, 12, 25)  # unambiguous despite DMY setting


def test_partial_dates_have_intervals():
    m = _one("in March 2024")
    assert (m.value, m.value_end, m.precision) == (date(2024, 3, 1), date(2024, 3, 31), "month")
    y = _one("since 2018")
    assert (y.value, y.value_end, y.precision) == (date(2018, 1, 1), date(2018, 12, 31), "year")


def test_numbers_that_are_not_dates():
    assert extract_temporal_expressions("LDL 162 mg/dL, BP 140/90, HbA1c 8.4%") == []
    assert extract_temporal_expressions("on 31/02/2024") == []  # impossible date


def test_relative_dates_need_an_anchor():
    t = _one("symptoms began 3 days ago")
    assert t.kind == "relative" and t.value is None  # no reference date → not invented
    t = _one("symptoms began 3 days ago", date(2024, 1, 14))
    assert t.value == date(2024, 1, 11) and t.precision == "day"
    assert _one("follow-up in 3 months", date(2024, 1, 14)).value == date(2024, 4, 14)
    a = _one("two weeks after discharge")
    assert (a.anchor, a.amount, a.unit, a.direction) == ("discharge", 2, "weeks", 1)
    assert _one("few days later").amount is None


def test_durations():
    d = _one("metformin for 5 days")
    assert d.kind == "duration" and d.amount == 5


def test_document_date():
    assert find_document_date("Clinic\nDate of visit: 14/01/2024\nText") == date(2024, 1, 14)
    # Two different header dates → no single reference date.
    assert find_document_date("Date: 02/03/2024\nDate of report: 06/03/2024") is None
    assert find_document_date("No header here, admitted 02/03/2024") is None


# ------------------------------------------------------------------ entities
def test_lexicon_entities_and_dosage():
    text = "Started on metformin 500 mg twice daily for type 2 diabetes mellitus; HbA1c 8.4%."
    ents = {(e.type, e.text) for e in extract_entities(text)}
    assert ("MEDICATION", "metformin") in ents
    assert ("DOSAGE", "500 mg twice daily") in ents
    assert ("DISEASE", "type 2 diabetes mellitus") in ents
    assert ("TEST", "HbA1c") in ents
    assert all(e.confidence is None for e in extract_entities(text))  # no fabricated scores


# ------------------------------------------------------------------ events
def _events(name):
    text = clean_text((SAMPLES / name).read_text())
    ref = find_document_date(text)
    temporal = extract_temporal_expressions(text, ref)
    ents = extract_entities(text, temporal)
    return text, extract_events_from_page(text, 1, ents, temporal, DocumentContext(ref))


def test_event_extraction_consultation_note():
    text, evs = _events("01_consultation_note_SYN-0001.txt")
    types = [e.event_type for e in evs]
    assert {"consultation", "diagnosis", "prescription", "lab_test", "follow_up", "procedure"} <= set(types)
    met = next(e for e in evs if "metformin" in e.title)
    assert met.event_type == "prescription" and met.date_source == "document_header"
    fu = next(e for e in evs if e.event_type == "follow_up")
    assert fu.event_date == date(2024, 4, 14) and fu.date_source == "relative"
    # Source reference accuracy: offsets point at the exact passage.
    for e in evs:
        assert text[e.source_start:e.source_end] == e.source_text


def test_negated_and_undated_events():
    text, evs = _events("01_consultation_note_SYN-0001.txt")
    assert not any("heart" in e.source_text for e in evs)  # "No history of surgery on the heart."
    appendix = next(e for e in evs if "appendectomy" in e.title)
    assert appendix.event_date is None and appendix.date_precision == "unknown"  # "in childhood" is not a date


def test_relative_anchor_resolution_discharge_summary():
    _, evs = _events("02_discharge_summary_SYN-0001.txt")
    fu = next(e for e in evs if e.event_type == "follow_up")
    assert fu.event_date == date(2024, 3, 20)  # 06/03/2024 + 2 weeks
    meds = next(e for e in evs if e.event_type == "prescription")
    assert meds.event_date == date(2024, 3, 6)
    procs = [e for e in evs if e.event_type == "procedure"]
    assert len(procs) == 2  # "two days after the procedure" is not itself a procedure


def test_each_date_goes_to_its_own_event():
    text = "Date of visit: 21/03/2024\nSeen in the clinic today after PCI performed on 04/03/2024."
    temporal = extract_temporal_expressions(text, date(2024, 3, 21))
    evs = extract_events_from_page(text, 1, extract_entities(text, temporal), temporal, DocumentContext(date(2024, 3, 21)))
    by = {e.event_type: e for e in evs if "Seen" in e.source_text}
    assert by["consultation"].event_date == date(2024, 3, 21)
    assert by["procedure"].event_date == date(2024, 3, 4)


# ------------------------------------------------------------------ temporal reasoning
def ev(i, d=None, end=None, precision="day", doc=1, etype="consultation", text="", start=0, desc="", title=None):
    return SimpleNamespace(id=i, document_id=doc, event_type=etype, event_date=d, event_date_end=end or d,
                           date_precision=precision if d else "unknown", source_page=1, source_start=start,
                           source_text=text, description=desc or text, title=title or etype,
                           date_source="explicit", date_text=None, verification_status="verified",
                           duplicate_of_id=None, document=SimpleNamespace(filename=f"doc{doc}.txt"))


def test_interval_relations():
    a = ev(1, date(2024, 3, 2))
    b = ev(2, date(2024, 3, 6))
    month = ev(3, date(2024, 3, 1), date(2024, 3, 31), "month")
    year = ev(4, date(2024, 1, 1), date(2024, 12, 31), "year")
    feb_mar = ev(5, date(2024, 2, 20), date(2024, 3, 10))
    assert interval_relation(a, b) == ("BEFORE", False)
    assert interval_relation(b, a) == ("AFTER", False)
    assert interval_relation(a, ev(6, date(2024, 3, 2))) == ("EQUAL", False)
    assert interval_relation(a, month) == ("DURING", False)
    assert interval_relation(year, month) == ("DURING", True)
    assert interval_relation(feb_mar, month) == ("OVERLAPS", False)
    assert interval_relation(a, ev(7)) == ("UNKNOWN", False)


def test_chronological_ordering_with_partial_and_unknown_dates():
    events = [ev(1, date(2024, 3, 6)), ev(2), ev(3, date(2024, 3, 1), date(2024, 3, 31), "month"),
              ev(4, date(2018, 1, 1), date(2018, 12, 31), "year"), ev(5, date(2024, 3, 1))]
    dated, undated = order_events(events)
    assert [e.id for e in dated] == [4, 5, 3, 1]  # same start: exact day before month interval
    assert [e.id for e in undated] == [2]
    newest, _ = order_events(events, newest_first=True)
    assert [e.id for e in newest] == [1, 3, 5, 4]


def test_relationships_explicit_and_date_based():
    surgery = ev(1, date(2024, 3, 3), etype="procedure", text="Surgery performed.", start=0)
    mob = ev(2, date(2024, 3, 5), etype="consultation", text="Reviewed after the surgery.", start=50)
    undated = ev(3, etype="diagnosis", text="History of asthma.", start=90)
    rels = build_relationships([surgery, mob, undated])
    assert any(r.method == "explicit_text" and (r.source_id, r.target_id, r.relation) == (2, 1, "AFTER") for r in rels)
    assert any(r.method == "date_comparison" and r.relation == "BEFORE" for r in rels)
    assert not any(3 in (r.source_id, r.target_id) for r in rels)  # no evidence → no relation


def test_no_relation_without_anchor_event():
    lone = ev(1, date(2024, 3, 5), text="Reviewed after the surgery.")
    assert build_relationships([lone]) == []


def test_conflict_text_vs_dates_and_admission_after_discharge():
    surgery = ev(1, date(2024, 3, 10), etype="procedure", text="Surgery performed.")
    review = ev(2, date(2024, 3, 5), text="Reviewed after the surgery.", start=40)
    rels = build_relationships([surgery, review])
    kinds = {c.kind for c in detect_conflicts([surgery, review], rels)}
    assert "text_vs_date" in kinds
    adm = ev(3, date(2024, 3, 9), etype="admission", doc=2)
    dis = ev(4, date(2024, 3, 6), etype="discharge", doc=2)
    assert any(c.kind == "admission_after_discharge" for c in detect_conflicts([adm, dis], []))


# ------------------------------------------------------------------ duplicates
class FixedEmbedder(Embedder):
    method = "fixed-test"

    def __init__(self, sim):
        self.sim = sim

    def similarity_matrix(self, texts):
        import numpy as np

        m = np.full((len(texts), len(texts)), self.sim)
        np.fill_diagonal(m, 1.0)
        return m


def test_duplicate_candidates_rules():
    a = ev(1, date(2024, 3, 3), etype="procedure", doc=1, text="PCI with stent placement performed.")
    b = ev(2, date(2024, 3, 3), etype="procedure", doc=2, text="PCI with stent placement performed.")
    c = ev(3, date(2024, 3, 4), etype="procedure", doc=3, text="PCI with stent placement performed.")
    same_doc = ev(4, date(2024, 3, 3), etype="procedure", doc=1, text="PCI with stent placement performed.")
    other_type = ev(5, date(2024, 3, 3), etype="lab_test", doc=2, text="PCI with stent placement performed.")
    cands = find_duplicate_candidates([a, b, c, same_doc, other_type], FixedEmbedder(0.95))
    pairs = {(x.event_a_id, x.event_b_id): x.date_conflict for x in cands}
    assert pairs[(1, 2)] is False
    assert pairs[(1, 3)] is True  # near-identical, different exact dates → conflict candidate
    assert (1, 4) not in pairs and (1, 5) not in pairs
    # Below threshold → nothing, even with the same date.
    assert find_duplicate_candidates([a, b], FixedEmbedder(0.5)) == []
    # Moderately similar with incompatible dates is NOT proposed.
    assert find_duplicate_candidates([a, c], FixedEmbedder(0.85)) == []


def test_lexical_fallback_is_labelled():
    a = ev(1, date(2024, 3, 3), etype="procedure", doc=1, text="PCI with stent placement performed on 03/03/2024.")
    b = ev(2, date(2024, 3, 3), etype="procedure", doc=2, text="PCI with stent placement performed on 03/03/2024.")
    cands = find_duplicate_candidates([a, b], LexicalEmbedder())
    assert cands and cands[0].method == "lexical-jaccard"


# ------------------------------------------------------------------ summary
def test_summary_is_extractive_and_verified_only():
    verified = ev(1, date(2024, 3, 3), etype="procedure", text="PCI performed on 03/03/2024.")
    pending = ev(2, date(2024, 3, 4), etype="diagnosis", text="Diagnosed with NSTEMI.")
    pending.verification_status = "pending"
    s = build_summary([verified, pending])
    items = [i for sec in s["sections"] for i in sec["items"]]
    assert [i.event_id for i in items] == [1]
    assert items[0].passage == verified.source_text
    assert s["events_excluded_unverified"] == 1
    assert "not a clinical assessment" in s["disclaimer"]
