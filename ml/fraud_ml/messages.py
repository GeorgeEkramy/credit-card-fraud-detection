"""Train and measure "Check a message".

The model is a sparse logistic regression on runs of characters, so one small file covers Arabic and English.
It
learns whether a text is a business message sent to many people, not whether it is a fraud: neither public set
labels scams, and most spam in the Egyptian one is advertising. Scam warnings come from rules in
``frontend/src/message/scam.ts``, which this module runs through Node so that there is one copy of them.

    python -m fraud_ml.messages        # needs the two datasets (see data/README.md) and Node 24
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess  # nosec B404
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

ENGINE_DIR = Path("frontend")
STRENGTHS = [1.0, 3.0, 10.0]
THRESHOLD = 0.5  # more likely than not
VERDICTS = ["danger", "caution", "bulk", "clear"]


def load_egypt(folder: Path) -> pd.DataFrame:
    """28,429 real messages from Egypt (CC BY 4.0, zenodo.org/records/24934692), with the authors' holdout."""
    frame = pd.read_csv(folder / "ARA_SMS_Dataset_Final.csv", encoding="utf-8-sig")
    # The file also holds pickled objects, which stay unread: only the plain index arrays are loaded.
    holdout = np.load(folder / "splits.npz", allow_pickle=False)["holdout_idx"]
    test = np.zeros(len(frame), bool)
    test[holdout] = True
    junk = (frame["Label"] == "spam").astype(int)
    return pd.DataFrame({"text": frame["Message"].astype(str), "junk": junk, "test": test, "source": "egypt"})


def template(text: str) -> str:
    """Messages that differ only in their numbers and spacing are the same message."""
    return re.sub(r"\s+", " ", re.sub(r"\d+", "0", text.lower())).strip()


def load_english(folder: Path, seed: int) -> pd.DataFrame:
    """UCI SMS Spam Collection (CC BY 4.0), repeats removed before splitting so none straddles the split."""
    lines = (folder / "SMSSpamCollection").read_text(encoding="utf-8").splitlines()
    rows = [line.split("\t", 1) for line in lines if "\t" in line]
    labels = [int(label == "spam") for label, _ in rows]
    frame = pd.DataFrame({"text": [text for _, text in rows], "junk": labels})
    frame = frame[~frame["text"].map(template).duplicated()].reset_index(drop=True)
    _, held = train_test_split(frame.index, test_size=0.2, stratify=frame["junk"], random_state=seed)
    return frame.assign(test=frame.index.isin(held), source="english")


def run_browser_code(mode: str, messages: list[dict], model_path: Path | None = None):
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node 24 is needed to run the browser's code")
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "in.json", Path(folder) / "out.json"
        source.write_text(json.dumps(messages), encoding="utf-8")
        extra = [str(model_path.resolve())] if model_path else []
        # Safe: our own script, run on files written just above. No user input reaches the command.
        command = [node, "scripts/score-messages.ts", mode, str(source), str(target), *extra]
        subprocess.run(command, cwd=ENGINE_DIR, check=True)  # noqa: S603  # nosec B603
        return json.loads(target.read_text(encoding="utf-8"))


def matrix(rows: list[dict], width: int) -> sparse.csr_matrix:
    """1/sqrt(pieces in the message) wherever a known piece occurs; the browser adds up the same way."""
    values = np.concatenate([np.full(len(r["at"]), 1 / np.sqrt(max(r["total"], 1))) for r in rows])
    columns = np.concatenate([np.asarray(r["at"], np.int64) for r in rows])
    starts = np.cumsum([0, *(len(r["at"]) for r in rows)])
    return sparse.csr_matrix((values, columns, starts), shape=(len(rows), width))


def regression(strength: float) -> LogisticRegression:
    return LogisticRegression(l1_ratio=1, solver="liblinear", C=strength, max_iter=2000, random_state=0)


def choose(x, y, seed: int, folds: int = 5) -> float:
    """The regularisation strength with the best cross-validated precision-recall area."""
    best = (0.0, STRENGTHS[0])
    for strength in STRENGTHS:
        probability = np.zeros(len(y))
        for fit, held in StratifiedKFold(folds, shuffle=True, random_state=seed).split(x, y):
            probability[held] = regression(strength).fit(x[fit], y[fit]).predict_proba(x[held])[:, 1]
        score = average_precision_score(y, probability)
        print(f"C={strength:g}: cross-validated PR-AUC {score:.4f}")
        if score > best[0]:
            best = (score, strength)
    return best[1]


def save(model: dict, path: Path) -> None:
    text = json.dumps(model, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text, encoding="utf-8", newline="\n")


def train(data: pd.DataFrame, output: Path, seed: int = 42) -> dict:
    pairs = zip(data["text"], data["test"], strict=True)
    built = run_browser_code("features", [{"text": text, "fit": not test} for text, test in pairs])
    x = matrix(built["rows"], len(built["vocabulary"]))
    y, test = data["junk"].to_numpy(), data["test"].to_numpy(bool)

    strength = choose(x[~test], y[~test], seed)
    threshold = THRESHOLD
    fitted = regression(strength).fit(x[~test], y[~test])
    weights = {
        gram: round(float(weight), 3)
        for gram, weight in zip(built["vocabulary"], fitted.coef_[0], strict=True)
        if round(float(weight), 3)
    }
    model = {"threshold": threshold, "bias": round(float(fitted.intercept_[0]), 4), "grams": weights}
    model["version"] = hashlib.sha256(json.dumps(model, sort_keys=True).encode()).hexdigest()[:12]
    output.parent.mkdir(parents=True, exist_ok=True)
    save(model, output)

    # everything reported is measured on held-out messages, by the browser code and the file just written
    held = data[test].reset_index(drop=True)
    judged = run_browser_code("judge", [{"text": text} for text in held["text"]], output)
    held = held.assign(probability=[j["bulk"] for j in judged], verdict=[j["verdict"] for j in judged])
    metrics = {}
    for source, part in held.groupby("source"):
        flagged = part["probability"] >= threshold
        metrics[source] = {
            "messages": len(part),
            "junk": int(part["junk"].sum()),
            "pr_auc": float(average_precision_score(part["junk"], part["probability"])),
            "roc_auc": float(roc_auc_score(part["junk"], part["probability"])),
            "recall": float(flagged[part["junk"] == 1].mean()),
            "precision": float(part["junk"][flagged].mean()) if flagged.any() else 0.0,
            "verdicts": {
                name: {v: float((part["verdict"][part["junk"] == label] == v).mean()) for v in VERDICTS}
                for name, label in (("wanted", 0), ("junk", 1))
            },
        }
    save(model | {"metrics": metrics}, output)
    return {"strength": strength, "threshold": threshold, "pieces": len(weights), "metrics": metrics}


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the message check")
    parser.add_argument("--egypt", type=Path, default=Path("data/raw/sms-egypt"))
    parser.add_argument("--english", type=Path, default=Path("data/raw/sms-uci"))
    parser.add_argument("--output", type=Path, default=Path("frontend/src/message/model.json"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    data = pd.concat([load_egypt(args.egypt), load_english(args.english, args.seed)], ignore_index=True)
    print(json.dumps(train(data, args.output, args.seed), indent=2))


if __name__ == "__main__":
    main()
