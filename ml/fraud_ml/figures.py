"""Draw the figures in docs/figures from the real data and the saved models.

python -m fraud_ml.figures --data data/raw/creditcard.csv --statements data/raw/sparkov.parquet
"""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, ListedColormap
from sklearn.metrics import precision_recall_curve, roc_curve

from . import data, statement
from .drift import psi
from .features import FEATURE_NAMES, RAW_COLUMNS
from .guard_policy import Policy
from .serving import load_model

# Blue and red pass the colour-blindness checks together; grey carries everything that is context.
BLUE, RED, GREY, INK, MUTED, GRID = "#257de0", "#d93a3f", "#b9c0cc", "#161b26", "#545e70", "#e4e7ee"
DIVERGING = LinearSegmentedColormap.from_list("blue_grey_red", [BLUE, "#f1f1ef", RED])


def style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "savefig.bbox": "tight",
            "figure.facecolor": "white",
            "font.size": 10,
            "text.color": INK,
            "axes.labelcolor": MUTED,
            "axes.edgecolor": GRID,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "legend.frameon": False,
            "lines.linewidth": 2,
        }
    )


def save(figure, folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    figure.savefig(folder / f"{name}.png", metadata={"Software": None})
    plt.close(figure)


def correlation(frame: pd.DataFrame, folder: Path) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(13, 6.4), layout="constrained")
    groups = [("All transactions", frame), ("Fraud only", frame[frame["Class"] == 1])]
    for axis, (title, part) in zip(axes, groups, strict=True):
        image = axis.imshow(part[RAW_COLUMNS].corr(), cmap=DIVERGING, vmin=-1, vmax=1)
        axis.set_title(f"{title} ({len(part):,})")
        axis.set_xticks(range(len(RAW_COLUMNS)), RAW_COLUMNS, rotation=90, fontsize=6)
        axis.set_yticks(range(len(RAW_COLUMNS)), RAW_COLUMNS, fontsize=6)
    figure.colorbar(image, ax=axes, shrink=0.8, label="Pearson correlation")
    save(figure, folder, "correlation")


def label_correlation(frame: pd.DataFrame, folder: Path) -> None:
    values = frame[RAW_COLUMNS].corrwith(frame["Class"]).sort_values()
    figure, axis = plt.subplots(figsize=(8, 7))
    axis.barh(values.index, values, height=0.7, color=np.where(values > 0, RED, BLUE))
    axis.axvline(0, color=MUTED, linewidth=1)
    axis.set_title("Which inputs move with fraud")
    axis.set_xlabel("Correlation with the fraud label (red rises with fraud, blue falls)")
    axis.tick_params(axis="y", labelsize=8)
    save(figure, folder, "label-correlation")


def overview(frame: pd.DataFrame, folder: Path) -> None:
    figure, (amounts, hours) = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    bins = np.logspace(-2, np.log10(frame["Amount"].max() + 1), 50)
    for label, name, colour in [(0, "Legitimate", BLUE), (1, "Fraud", RED)]:
        values = frame.loc[frame["Class"] == label, "Amount"].clip(lower=0.01)
        amounts.hist(values, bins=bins, weights=np.full(len(values), 100 / len(values)), histtype="step",
                     linewidth=2, color=colour, label=name)  # fmt: skip
    amounts.set_xscale("log")
    amounts.set_title("Amounts")
    amounts.set_xlabel("Amount in EUR (log scale)")
    amounts.set_ylabel("Share of that class, %")
    amounts.legend()

    hour = (frame["Time"] // 3600 % 24).astype(int)
    rate = 100 * frame.groupby(hour)["Class"].mean()
    hours.bar(rate.index, rate, width=0.75, color=RED)
    hours.set_title("Fraud rate by hour")
    hours.set_xlabel("Hour, counted from the first record")
    hours.set_ylabel("Fraud, % of transactions")
    save(figure, folder, "data-overview")


def leaderboard(card: dict, folder: Path) -> None:
    rows = sorted(card["metrics"]["leaderboard"], key=lambda r: r["cv_pr_auc"])
    deployed = {member["name"] for member in card["members"]}
    names = [r["model"] for r in rows]
    figure, axis = plt.subplots(figsize=(9, 4.6))
    axis.barh(names, [r["cv_pr_auc"] for r in rows], height=0.6,
              color=[BLUE if n in deployed else GREY for n in names],
              xerr=[r["cv_std"] for r in rows], error_kw={"ecolor": MUTED, "linewidth": 1})  # fmt: skip
    axis.scatter([r["test_pr_auc"] for r in rows], names, color=INK, marker="D", s=22, zorder=3,
                 label="Test period (not used to choose)")  # fmt: skip
    axis.set_title("Models compared")
    axis.set_xlabel("PR-AUC. Bars: cross-validation with its spread; blue: deployed together")
    axis.set_xlim(0, 1)
    axis.legend(loc="lower right")
    save(figure, folder, "leaderboard")


def test_curves(card: dict, labels: np.ndarray, probability: np.ndarray, folder: Path) -> None:
    chosen = card["metrics"]["test"]["at_threshold"]
    figure, (pr, roc, matrix) = plt.subplots(1, 3, figsize=(13, 4), layout="constrained")

    precision, recall, _ = precision_recall_curve(labels, probability)
    pr.step(recall, precision, where="post", color=BLUE)
    pr.axhline(labels.mean(), color=MUTED, linestyle=":", linewidth=1)
    pr.text(0.02, labels.mean() + 0.02, "guessing", color=MUTED)
    pr.scatter(chosen["recall"], chosen["precision"], color=INK, zorder=3)
    pr.annotate("deployed threshold", (chosen["recall"], chosen["precision"]), textcoords="offset points",
                xytext=(-8, -14), ha="right")  # fmt: skip
    pr.set(title=f"Precision and recall (AUC {card['metrics']['test']['pr_auc']:.3f})", xlabel="Recall",
           ylabel="Precision", xlim=(0, 1), ylim=(0, 1.03))  # fmt: skip

    false_positive, true_positive, _ = roc_curve(labels, probability)
    roc.plot(false_positive, true_positive, color=BLUE)
    roc.plot([0, 1], [0, 1], color=MUTED, linestyle=":", linewidth=1)
    roc.set(title=f"ROC (AUC {card['metrics']['test']['roc_auc']:.3f})", xlabel="False alarm rate",
            ylabel="Fraud found")  # fmt: skip

    counts = np.array([[chosen["tn"], chosen["fp"]], [chosen["fn"], chosen["tp"]]])
    shares = counts / counts.sum(axis=1, keepdims=True)
    matrix.imshow(shares, cmap=LinearSegmentedColormap.from_list("blue", ["#ffffff", BLUE]), vmin=0, vmax=1)
    for (row, column), count in np.ndenumerate(counts):
        matrix.text(column, row, f"{count:,}\n{shares[row, column]:.1%}", ha="center", va="center",
                    color="white" if shares[row, column] > 0.6 else INK)  # fmt: skip
    matrix.set_xticks([0, 1], ["passed", "flagged"])
    matrix.set_yticks([0, 1], ["legitimate", "fraud"])
    matrix.set_title("Confusion matrix (test)")
    save(figure, folder, "test-curves")


def threshold(card: dict, folder: Path) -> None:
    table = pd.DataFrame(card["curves"]["thresholds"]).query("flagged > 0")  # precision needs a flag
    figure, (cost, rates) = plt.subplots(2, 1, figsize=(9, 6), sharex=True, layout="constrained")
    cost.plot(table["threshold"], table["cost"], color=BLUE)
    cost.set_title("Money lost at each alert threshold")
    cost.set_ylabel("Missed fraud + reviews, EUR")
    rates.plot(table["threshold"], table["precision"], color=BLUE, label="Precision")
    rates.plot(table["threshold"], table["recall"], color=RED, label="Recall")
    rates.set_title("What the threshold trades")
    rates.set_xlabel("Alert threshold (fraud probability, log scale)")
    rates.set_xscale("log")
    rates.legend()
    for axis in (cost, rates):
        axis.axvline(card["threshold"], color=INK, linestyle="--", linewidth=1)
    cost.annotate("chosen on past data", (card["threshold"], cost.get_ylim()[1]), textcoords="offset points",
                  xytext=(5, -10))  # fmt: skip
    save(figure, folder, "threshold-cost")


def calibration(labels: np.ndarray, probability: np.ndarray, folder: Path) -> None:
    edges = [0, 0.001, 0.01, 0.1, 0.5, 0.9, 1.0]
    band = np.clip(np.digitize(probability, edges) - 1, 0, len(edges) - 2)
    used = [i for i in range(len(edges) - 1) if (band == i).any()]
    said = [probability[band == i].mean() for i in used]
    seen = [labels[band == i].mean() for i in used]
    x = np.arange(len(used))
    figure, axis = plt.subplots(figsize=(9, 4.2))
    axis.bar(x - 0.2, said, width=0.38, color=GREY, label="Model's average probability")
    axis.bar(x + 0.2, seen, width=0.38, color=RED, label="Share that was fraud")
    names = [f"{edges[i]:g} to {edges[i + 1]:g}\n{int((band == i).sum()):,} rows" for i in used]
    axis.set_xticks(x, names, fontsize=8)
    axis.set_title("Does a probability mean what it says? (test period)")
    axis.set_xlabel("Band of predicted probability")
    axis.legend()
    save(figure, folder, "calibration")


def importance(card: dict, folder: Path) -> None:
    top = pd.Series(card["importance"]).sort_values().tail(15)
    figure, axis = plt.subplots(figsize=(8, 5))
    axis.barh(top.index, top, height=0.65, color=BLUE)
    axis.set_title("What the model relies on")
    axis.set_xlabel("Average size of the push on the score (SHAP, log-odds)")
    save(figure, folder, "importance")


def drift(card: dict, features: np.ndarray, folder: Path) -> None:
    values = pd.Series(
        {
            name: psi(card["drift_reference"][name], column)
            for name, column in zip(FEATURE_NAMES, features.T, strict=True)
            if name != "HourOfDay"  # the test period is shorter than a day, so hours always differ
        }
    ).sort_values().tail(15)  # fmt: skip
    figure, axis = plt.subplots(figsize=(8, 5))
    axis.barh(values.index, values, height=0.65, color=np.where(values >= 0.1, RED, BLUE))
    for level, name in [(0.1, "watch"), (0.25, "shifted")]:
        axis.axvline(level, color=MUTED, linestyle=":", linewidth=1)
        axis.text(level, -0.9, f" {name}", color=MUTED)
    axis.set_title("How far inputs moved between training and test")
    axis.set_xlabel("Population Stability Index (top 15)")
    axis.set_xlim(0, max(0.3, values.max() * 1.1))
    save(figure, folder, "drift")


def statement_curves(path: Path, model_path: Path, folder: Path) -> None:
    frame = pd.read_parquet(path, columns=["ts", "account", "counterparty", "amount", "label", "split"])
    _, labels, windows = statement.build(frame[(frame["split"] == "test") & (frame["amount"] > 0)], seed=42)
    probability = np.concatenate([r["probability"] for r in statement.run_engine(model_path, windows)])
    model = json.loads(model_path.read_text(encoding="utf-8"))

    figure, (pr, volume) = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    precision, recall, _ = precision_recall_curve(labels, probability)
    pr.step(recall, precision, where="post", color=BLUE)
    for name, level in [("Worth a look", model["threshold"]), ("Check first", model["urgent"])]:
        flagged = probability >= level
        point = (labels[flagged].sum() / labels.sum(), labels[flagged].mean())
        pr.scatter(*point, color=INK, zorder=3)
        pr.annotate(name, point, textcoords="offset points", xytext=(-10, -6), ha="right")
    pr.set_title("Statement checker: precision and recall")
    pr.set(xlabel="Fraud found", ylabel="Flags that were fraud", xlim=(0, 1), ylim=(0, 1.03))

    levels = np.linspace(0.02, 0.9, 60)
    volume.plot(levels, [1000 * np.mean(probability >= level) for level in levels], color=BLUE)
    volume.axhline(1000 * labels.mean(), color=MUTED, linestyle=":", linewidth=1)
    volume.text(0.55, 1000 * labels.mean() + 0.1, "actual fraud", color=MUTED)
    volume.axvline(model["threshold"], color=INK, linestyle="--", linewidth=1)
    volume.set(title="How often you are asked to look", xlabel="Probability needed to flag",
               ylabel="Flags per 1,000 payments", ylim=(0, None))  # fmt: skip
    save(figure, folder, "statement-curves")


def guard_decisions(folder: Path) -> None:
    """Which choice is cheapest for each risk and amount under the default costs. Needs no data."""
    low, high = 0.0005, 0.999
    amounts = np.logspace(0, np.log10(5000), 500)
    risks = 1 / (1 + np.exp(-np.linspace(np.log(low / (1 - low)), np.log(high / (1 - high)), 500)))
    actions = Policy().decide(risks[:, None], amounts[None, :])
    figure, axis = plt.subplots(figsize=(8, 4.8), layout="constrained")
    axis.pcolormesh(amounts, risks, actions, cmap=ListedColormap([GRID, "#9cc4f2", RED]), vmin=0, vmax=2)
    axis.set(xscale="log", yscale="logit", ylim=(low, high), xlabel="Amount of the payment")
    axis.set_ylabel("Probability of fraud (stretched at both ends)")
    axis.xaxis.set_major_formatter("{x:,.0f}")
    ticks = [0.001, 0.01, 0.1, 0.5, 0.9, 0.99]
    axis.set_yticks(ticks, [f"{100 * t:g}%" for t in ticks])
    axis.yaxis.set_minor_formatter("")
    axis.set_title("The cheapest choice with the default costs")
    words = [(8, 0.004, "Approve", INK), (60, 0.4, "Review", INK), (5, 0.99, "Block", "white")]
    for x, y, word, colour in words:
        axis.text(x, y, word, color=colour, fontweight="bold", ha="center", va="center")
    save(figure, folder, "guard-decisions")


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw the documentation figures")
    parser.add_argument("--data", type=Path, default=Path("data/raw/creditcard.csv"))
    parser.add_argument("--statements", type=Path, default=Path("data/raw/sparkov.parquet"))
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--output", type=Path, default=Path("docs/figures"))
    args = parser.parse_args()
    style()

    frame = data.load(args.data)
    _, test = data.temporal_split(frame, test_fraction=0.2)
    ensemble, card = load_model(args.artifacts)
    probability = ensemble.predict_proba(test.features)

    correlation(frame, args.output)
    label_correlation(frame, args.output)
    overview(frame, args.output)
    leaderboard(card, args.output)
    test_curves(card, test.labels, probability, args.output)
    threshold(card, args.output)
    calibration(test.labels, probability, args.output)
    importance(card, args.output)
    drift(card, test.features, args.output)
    statement_curves(args.statements, statement.ENGINE_DIR / "src" / "check" / "model.json", args.output)
    guard_decisions(args.output)
    print("\n".join(sorted(p.name for p in args.output.glob("*.png"))))


if __name__ == "__main__":
    main()
