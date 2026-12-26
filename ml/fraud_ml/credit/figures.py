"""Figures for the repayment-risk notebook and README. Each returns a matplotlib figure."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ..figures import BLUE, GREY, GRID, INK, MUTED, RED

NAMES = {"business": "Small-business loans", "cardholder": "Card holders", "company": "Companies"}


def term_leak(leak: pd.DataFrame):
    figure, axis = plt.subplots(figsize=(8, 3.2), layout="constrained")
    shares = 100 * leak["written_off"]
    axis.barh(leak.index.astype(str), shares, height=0.55, color=[RED, BLUE])
    for row, share in enumerate(shares):
        axis.text(share + 1, row, f"{share:.0f}%", va="center", color=INK)
    axis.set(title="Loan term as recorded: a leak", xlabel="Loans written off, %", xlim=(0, 70))
    return figure


def scores(cards: dict, flows: dict):
    values = {NAMES[key]: (card["metrics"]["roc_auc"], 0.0) for key, card in cards.items()}
    for name, metrics in flows.items():
        values[f"Bank transactions, {name}"] = (metrics["roc_auc"], metrics["roc_auc_spread"])
    names = list(values)[::-1]
    figure, axis = plt.subplots(figsize=(9, 3.8), layout="constrained")
    # dots, not bars: the axis does not start at zero, so a length would mislead
    axis.errorbar(
        [values[n][0] for n in names],
        names,
        xerr=[values[n][1] for n in names],
        fmt="o",
        markersize=9,
        color=BLUE,
        ecolor=MUTED,
        elinewidth=1,
    )
    axis.grid(axis="y", color=GRID)
    for row, name in enumerate(names):
        value, spread = values[name]
        axis.text(value + spread + 0.015, row, f"{value:.2f}", va="center", color=INK)
    axis.axvline(0.5, color=MUTED, linestyle=":", linewidth=1)
    axis.set(
        title="Ranking borrowers by risk, on data not used to train",
        xlim=(0.4, 1.0),
        xlabel="ROC-AUC (0.5 is guessing, 1.0 is perfect)",
    )
    return figure


def calibration(cards: dict):
    figure, axes = plt.subplots(1, len(cards), figsize=(4 * len(cards), 3.8), layout="constrained")
    for axis, (key, card) in zip(np.atleast_1d(axes), cards.items(), strict=True):
        said = [100 * row["predicted"] for row in card["calibration"]]
        seen = [100 * row["observed"] for row in card["calibration"]]
        top = max(said + seen) * 1.08
        axis.plot([0, top], [0, top], color=GREY, linestyle=":", linewidth=1)
        axis.plot(said, seen, marker="o", color=BLUE)
        axis.set(title=NAMES[key], xlabel="Predicted risk, %", ylabel="Observed, %")
        axis.set(xlim=(0, top), ylim=(0, top))
    figure.suptitle("Does a risk of 20% mean 1 in 5? (dots on the dotted line are exact)", x=0.01, ha="left")
    return figure


def fairness(card: dict):
    groups = card["fairness"]
    size = (4 * len(groups), 3.6)
    figure, axes = plt.subplots(1, len(groups), figsize=size, sharey=True, layout="constrained")
    for axis, (name, rows) in zip(np.atleast_1d(axes), groups.items(), strict=True):
        x = np.arange(len(rows))
        axis.bar(
            x - 0.2, [100 * r["default_rate"] for r in rows], width=0.38, color=GREY, label="Really missed"
        )
        axis.bar(
            x + 0.2,
            [100 * r["false_decline_rate"] for r in rows],
            width=0.38,
            color=RED,
            label="Good payers declined",
        )
        axis.set_xticks(x, [r["group"] for r in rows], rotation=20, ha="right", fontsize=8)
        axis.set_title(f"By {name}")
    np.atleast_1d(axes)[0].set_ylabel("% of the group")
    handles = np.atleast_1d(axes)[0].get_legend_handles_labels()
    figure.legend(*handles, loc="outside upper right", ncols=2)
    return figure
