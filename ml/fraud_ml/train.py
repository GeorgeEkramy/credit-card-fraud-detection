"""Command line entry point: ``python -m fraud_ml.train --config ml/configs/train.yaml``."""

import argparse
import json

from .pipeline import Config, run


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the fraud detection model")
    parser.add_argument("--config", default="ml/configs/train.yaml")
    parser.add_argument("--models", nargs="*", help="subset of model families to train")
    args = parser.parse_args()
    card = run(Config.from_yaml(args.config), args.models)
    print(json.dumps(card["metrics"]["test"], indent=2))


if __name__ == "__main__":
    main()
