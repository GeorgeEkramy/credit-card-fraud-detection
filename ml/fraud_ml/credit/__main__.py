"""Train the repayment-risk models.

python -m fraud_ml.credit --data data/raw/credit --output artifacts/credit
"""

import argparse
from pathlib import Path

from . import business, cardholder, company
from .train import train

LOADERS = {"business": business.load, "cardholder": cardholder.load, "company": company.load}


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the repayment-risk models")
    parser.add_argument("--data", type=Path, default=Path("data/raw/credit"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/credit"))
    parser.add_argument("--only", choices=sorted(LOADERS), action="append")
    args = parser.parse_args()
    for key in args.only or LOADERS:
        directory = args.data / "taiwan" if key == "cardholder" else args.data
        directory = args.data / "polish" if key == "company" else directory
        card = train(LOADERS[key](directory), args.output)
        m = card["metrics"]
        print(
            f"{key}: test ROC-AUC {m['roc_auc']:.3f}, PR-AUC {m['pr_auc']:.3f}, KS {m['ks']:.3f}, "
            f"base rate {m['base_rate']:.3f}, rows {m['rows']}"
        )


if __name__ == "__main__":
    main()
