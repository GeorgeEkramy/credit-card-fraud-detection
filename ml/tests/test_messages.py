import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from fraud_ml import messages

ROOT = Path(__file__).parents[2]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node runs the browser's code")
def test_training_goes_through_the_browser_code(tmp_path, monkeypatch):
    """A tiny made-up set, trained on the browser's own features and judged by the browser's rules."""
    monkeypatch.setattr(messages, "ENGINE_DIR", ROOT / "frontend")
    adverts = [f"SALE {i}0% off everything today, visit our store shop{i}.com" for i in range(40)]
    personal = [f"are you coming home for dinner tonight, aunt number {i} is here" for i in range(40)]
    data = pd.DataFrame(
        {
            "text": adverts + personal,
            "junk": [1] * 40 + [0] * 40,
            "test": [i % 4 == 0 for i in range(80)],
            "source": "made-up",
        }
    )

    report = messages.train(data, tmp_path / "model.json")

    card = json.loads((tmp_path / "model.json").read_text(encoding="utf-8"))
    assert card["grams"] and card["threshold"] == messages.THRESHOLD
    assert report["metrics"]["made-up"]["recall"] == 1.0
    assert report["metrics"]["made-up"]["verdicts"]["wanted"]["bulk"] == 0.0


def test_messages_that_differ_only_in_numbers_are_one():
    assert messages.template("You owe  12 pounds") == messages.template("you owe 99 pounds")
