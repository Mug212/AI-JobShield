"""Model training plus the combined, explainable risk score."""
import argparse
import csv
import json
import sys

import joblib
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split

from .dataset import CHALLENGE, generate
from .db import DATA_DIR
from .entities import extract
from .rules import run_rules

MODEL_PATH = DATA_DIR / "model.joblib"
METRICS_PATH = DATA_DIR / "metrics.json"
HIGH, CAUTION = 60, 30
MODEL_WEIGHT = 0.5  # the model may add risk, but can never reach "high" without other evidence

_bundle: dict | None = None


def band_of(risk: int) -> str:
    return "high" if risk >= HIGH else "caution" if risk >= CAUTION else "low"


def noisy_or(weights) -> float:
    """Independent signs add up but never pass 1: 1 - (1-a)(1-b)(1-c)..."""
    left = 1.0
    for w in weights:
        left *= 1 - w
    return 1 - left


def text_score(hits: list[dict], probability: float) -> int:
    model_part = MODEL_WEIGHT * max(0.0, (probability - 0.5) * 2)
    return round(100 * noisy_or([h["weight"] for h in hits] + [model_part]))


def metrics_for(y, scores) -> dict:
    pred = [int(s >= 0.5) for s in scores]
    p, r, f, _ = precision_recall_fscore_support(y, pred, average="binary", zero_division=0)
    tn, fp, fn, tp = (int(v) for v in confusion_matrix(y, pred, labels=[0, 1]).ravel())
    return dict(precision=round(float(p), 3), recall=round(float(r), 3), f1=round(float(f), 3),
                average_precision=round(float(average_precision_score(y, scores)), 3), tn=tn, fp=fp, fn=fn, tp=tp)


def load_csv(path: str) -> tuple[list[str], list[int]]:
    """Accepts the Kaggle 'Real or Fake Job Postings' columns, or simple text,label."""
    csv.field_size_limit(10_000_000)
    texts, labels = [], []
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        for row in csv.DictReader(fh):
            text = row.get("text") or " ".join(
                row.get(c) or "" for c in ("title", "company_profile", "description", "requirements", "benefits"))
            label = row.get("fraudulent", row.get("label"))
            if text.strip() and label is not None:
                texts.append(text)
                labels.append(int(label.strip().lower() in {"1", "t", "true", "scam"}))
    if len(set(labels)) < 2:
        raise SystemExit("The CSV needs both scam and genuine rows.")
    return texts, labels


def train(csv_path: str | None = None) -> dict:
    global _bundle
    if csv_path:
        texts, labels = load_csv(csv_path)
        x_train, x_test, y_train, y_test = train_test_split(texts, labels, test_size=0.2, stratify=labels, random_state=7)
        source = "Your CSV (80/20 stratified split)"
    else:
        x_train, y_train = generate("train", 2000, seed=1)
        x_test, y_test = generate("test", 400, seed=2)
        source = "Synthetic, with test sentences the model never saw"

    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=50_000)
    # No intercept: a post full of unknown words lands on 50% ("no opinion") instead of drifting to one side
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", fit_intercept=False)
    clf.fit(vec.fit_transform(x_train), y_train)
    _bundle = dict(vec=vec, clf=clf, version=sklearn.__version__)
    joblib.dump(_bundle, MODEL_PATH)

    def compare(xs, companies, y):
        ml = predict(xs)
        hits = [run_rules(t, c) for t, c in zip(xs, companies)]
        # 0.5 on this scale is the "high" line, so all three systems share one threshold
        scale = lambda s: min(1.0, s / (2 * HIGH)) if s < HIGH else 0.5 + (s - HIGH) / (2 * (100 - HIGH))
        rules = [scale(100 * noisy_or(h["weight"] for h in hs)) for hs in hits]
        both = [scale(text_score(hs, p)) for hs, p in zip(hits, ml)]
        return dict(rules=metrics_for(y, rules), model=metrics_for(y, ml), combined=metrics_for(y, both)), ml, both

    test, ml, _ = compare(x_test, [""] * len(x_test), y_test)
    c_text, c_company, c_y = [c[2] for c in CHALLENGE], [c[1] for c in CHALLENGE], [c[0] for c in CHALLENGE]
    challenge, _, scores = compare(c_text, c_company, c_y)
    misses = [dict(expected="scam" if y else "genuine", company=c or "(not given)", text=t)
              for y, c, t, s in zip(c_y, c_company, c_text, scores) if int(s >= 0.5) != y]
    result = dict(source=source, train_size=len(x_train), test_size=len(x_test), challenge_size=len(CHALLENGE),
                  brier=round(float(brier_score_loss(y_test, ml)), 3), test=test, challenge=challenge, misses=misses)
    METRICS_PATH.write_text(json.dumps(result, indent=2))
    return result


def bundle() -> dict:
    global _bundle
    if _bundle is None:
        if MODEL_PATH.exists():
            _bundle = joblib.load(MODEL_PATH)
        # A model saved by another scikit-learn version is rebuilt instead of trusted
        if _bundle is None or _bundle.get("version") != sklearn.__version__ or not METRICS_PATH.exists():
            train()
    return _bundle


def predict(texts: list[str]) -> list[float]:
    b = bundle()
    return [float(p) for p in b["clf"].predict_proba(b["vec"].transform(texts))[:, 1]]


def top_terms(text: str, k: int = 5) -> list[str]:
    b = bundle()
    row = b["vec"].transform([text])
    names = b["vec"].get_feature_names_out()
    parts = sorted(((v * b["clf"].coef_[0][i], names[i]) for i, v in zip(row.indices, row.data)), reverse=True)
    return [name for value, name in parts[:k] if value > 0]


ACTIONS = {
    "upfront_payment": "Do not pay. If you already paid in India, call 1930 or report at cybercrime.gov.in quickly.",
    "sensitive_documents": "Do not share ID, bank details or OTPs until you have verified the offer independently.",
    "task_scam": "Do not deposit money to unlock tasks or withdraw earnings.",
    "cheque_or_crypto": "Do not move money for anyone through your account.",
    "brand_mismatch": "Find the job on the company's official careers page before you reply.",
    "shared_identifiers": "Open the linked postings in Fraud network and compare the evidence.",
}


def assess(title: str, company: str, text: str, neighbours: dict | None = None, probability: float | None = None) -> dict:
    """neighbours: {'total', 'risky', 'shared': [values]} for earlier postings that share an identifier."""
    if probability is None:
        probability = predict([text])[0]
    evidence = run_rules(text, company)
    text_risk = text_score(evidence, probability)
    if probability >= 0.6:
        terms = top_terms(text)
        evidence.append(dict(source="model", code="wording", title="Wording resembles known scam posts",
                             detail=f"Model estimate {probability:.0%}. Words that raised it most: {', '.join(terms)}.",
                             weight=round(MODEL_WEIGHT * (probability - 0.5) * 2, 3), start=None, end=None, status="estimate"))

    risk = text_risk
    # Uses text_risk of the neighbours, never their final risk, so suspicion cannot feed on itself
    if neighbours and neighbours["risky"] >= 2 and neighbours["risky"] / neighbours["total"] >= 0.4:
        weight = min(0.75, 0.55 + 0.04 * neighbours["risky"])
        risk = round(100 * noisy_or([text_risk / 100, weight]))
        evidence.append(dict(source="network", code="shared_identifiers",
                             title=f"Same contact details as {neighbours['risky']} high-risk postings",
                             detail=f"Shared: {', '.join(neighbours['shared'][:4])}. This is a lead to investigate, not proof.",
                             weight=weight, start=None, end=None, status="lead"))

    ents = extract(f"{text}")
    kinds = {k for k, _ in ents}
    unknowns = []
    if not company:
        unknowns.append("No company name was given")
    if "domain" not in kinds:
        unknowns.append("No company website or official email in the post")
    if not kinds:
        unknowns.append("No contact details, so the fraud network could not be checked")
    if len(text.split()) < 40:
        unknowns.append("The post is short, so there is little text to judge")

    agree = (probability >= 0.5) == (text_score([e for e in evidence if e["source"] == "rule"], 0) >= CAUTION)
    confidence = max(20, min(95, 90 - 14 * len(unknowns) - (0 if agree else 15)))
    actions = [ACTIONS[e["code"]] for e in evidence if e["code"] in ACTIONS]
    if risk < CAUTION:
        actions.append("No strong warning signs. Still confirm the job on the company's own website before sharing documents.")
    elif not actions:
        actions.append("Ask for a video interview and an email from the company's own domain before going further.")
    return dict(text_risk=text_risk, risk=risk, band=band_of(risk), confidence=confidence, model_probability=round(probability, 4),
                evidence=evidence, unknowns=unknowns, actions=actions, entities=ents)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Train the text model and write metrics.json")
    ap.add_argument("--csv", help="e.g. fake_job_postings.csv from Kaggle")
    json.dump(train(ap.parse_args().csv), sys.stdout, indent=2)
