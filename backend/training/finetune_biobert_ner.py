"""Fine-tune BioBERT (dmis-lab/biobert-base-cased-v1.2) for medical NER.

The base checkpoint has no NER head. This script adds a token-classification head and trains it
on a labelled dataset, producing a checkpoint you can point NER_MODELS at.

Data sources (pick one):
  --hf-dataset ncbi/ncbi_disease          Hugging Face dataset with `tokens` + ClassLabel `ner_tags`
  --train data/train.conll --dev data/dev.conll
                                          CoNLL files: one "token<TAB>BIO-label" per line, blank line
                                          between sentences. Use this for your own annotated notes
                                          (e.g. SYMPTOM / PROCEDURE / TEST / DOSAGE labels) — only
                                          with properly de-identified, authorised data.

Example:
  pip install -r training/requirements-train.txt
  python training/finetune_biobert_ner.py --hf-dataset ncbi/ncbi_disease --out models/biobert-ncbi-ner
  # then in backend/.env:  NER_MODELS=./models/biobert-ncbi-ner

Reported metrics are computed by seqeval on the held-out split; nothing is hard-coded.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_conll(path: str) -> list[dict]:
    sents, toks, tags = [], [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            if toks:
                sents.append({"tokens": toks, "tags": tags})
                toks, tags = [], []
            continue
        tok, tag = line.rsplit("\t", 1) if "\t" in line else line.rsplit(" ", 1)
        toks.append(tok)
        tags.append(tag)
    if toks:
        sents.append({"tokens": toks, "tags": tags})
    return sents


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="dmis-lab/biobert-base-cased-v1.2")
    ap.add_argument("--hf-dataset")
    ap.add_argument("--train")
    ap.add_argument("--dev")
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-length", type=int, default=256)
    args = ap.parse_args()

    import numpy as np
    from datasets import Dataset, DatasetDict, load_dataset
    from seqeval.metrics import classification_report, f1_score
    from transformers import (
        AutoModelForTokenClassification,
        AutoTokenizer,
        DataCollatorForTokenClassification,
        Trainer,
        TrainingArguments,
    )

    if args.hf_dataset:
        raw = load_dataset(args.hf_dataset)
        names = raw["train"].features["ner_tags"].feature.names
        raw = raw.map(lambda ex: {"tags": [names[i] for i in ex["ner_tags"]]})
        dev_split = "validation" if "validation" in raw else "test"
        ds = DatasetDict(train=raw["train"], dev=raw[dev_split])
    elif args.train and args.dev:
        ds = DatasetDict(train=Dataset.from_list(read_conll(args.train)), dev=Dataset.from_list(read_conll(args.dev)))
    else:
        ap.error("give --hf-dataset or both --train and --dev")

    labels = sorted({t for split in ds.values() for seq in split["tags"] for t in seq}, key=lambda x: (x != "O", x))
    label2id = {l: i for i, l in enumerate(labels)}
    id2label = {i: l for l, i in label2id.items()}

    tok = AutoTokenizer.from_pretrained(args.base, use_fast=True)

    def encode(batch):
        enc = tok(batch["tokens"], is_split_into_words=True, truncation=True, max_length=args.max_length)
        all_labels = []
        for i, tags in enumerate(batch["tags"]):
            prev, row = None, []
            for wid in enc.word_ids(batch_index=i):
                row.append(-100 if wid is None or wid == prev else label2id[tags[wid]])  # label first sub-token only
                prev = wid
            all_labels.append(row)
        enc["labels"] = all_labels
        return enc

    tokenized = ds.map(encode, batched=True, remove_columns=ds["train"].column_names)
    model = AutoModelForTokenClassification.from_pretrained(args.base, num_labels=len(labels), id2label=id2label, label2id=label2id,
                                                            ignore_mismatched_sizes=True)

    def to_tags(preds, label_ids):
        out_p, out_t = [], []
        for p_row, l_row in zip(preds, label_ids):
            ps, ts = [], []
            for p, l in zip(p_row, l_row):
                if l != -100:
                    ps.append(id2label[int(p)])
                    ts.append(id2label[int(l)])
            out_p.append(ps)
            out_t.append(ts)
        return out_p, out_t

    def metrics(eval_pred):
        logits, label_ids = eval_pred
        p, t = to_tags(np.argmax(logits, axis=-1), label_ids)
        return {"f1": f1_score(t, p)}

    trainer = Trainer(
        model=model,
        args=TrainingArguments(output_dir=args.out, num_train_epochs=args.epochs, learning_rate=args.lr,
                               per_device_train_batch_size=args.batch, per_device_eval_batch_size=args.batch,
                               eval_strategy="epoch", save_strategy="no", logging_steps=50, report_to=[],
                               weight_decay=0.01),
        train_dataset=tokenized["train"],
        eval_dataset=tokenized["dev"],
        data_collator=DataCollatorForTokenClassification(tok),
        compute_metrics=metrics,
    )
    trainer.train()
    pred = trainer.predict(tokenized["dev"])
    p, t = to_tags(np.argmax(pred.predictions, axis=-1), pred.label_ids)
    report = classification_report(t, p, digits=4, zero_division=0)
    print(report)
    trainer.save_model(args.out)
    tok.save_pretrained(args.out)
    Path(args.out, "eval_report.txt").write_text(report)
    Path(args.out, "training_args.json").write_text(json.dumps(vars(args), indent=2))
    print(f"Saved fine-tuned checkpoint to {args.out}. Set NER_MODELS={args.out}")


if __name__ == "__main__":
    main()
