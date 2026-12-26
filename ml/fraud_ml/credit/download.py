"""Fetch the public data sets behind the repayment-risk models.

    python -m fraud_ml.credit.download --output data/raw/credit

About 800 MB. Licences: SBA data is a US government work (public domain); the two UCI sets are CC BY 4.0; the
PKDD'99 bank data was released for a research challenge (official copy:
relational.fel.cvut.cz/dataset/Financial,
fetched here from a public mirror of the original files). None of it is committed to this repository.
"""

import argparse
import shutil
import urllib.request
from pathlib import Path

_SBA = "https://data.sba.gov/sites/default/files/uploaded_resources"
_UCI = "https://archive.ics.uci.edu/static/public"
_BERKA = "https://raw.githubusercontent.com/zhouxu-ds/loan-default-prediction/HEAD/data"
FILES = {
    "sba/FOIA_7a_FY2010_FY2019.csv": f"{_SBA}/FOIA_7a_FY2010_FY2019_asof_260930.csv",
    "taiwan/taiwan.zip": f"{_UCI}/350/default+of+credit+card+clients.zip",
    "polish/polish.zip": f"{_UCI}/365/polish+companies+bankruptcy+data.zip",
    **{f"berka/{name}.asc": f"{_BERKA}/{name}.asc" for name in ("loan", "trans")},
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Download the repayment-risk data")
    parser.add_argument("--output", type=Path, default=Path("data/raw/credit"))
    args = parser.parse_args()
    for name, url in FILES.items():
        target = args.output / name
        if target.exists():
            print(f"have {name}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(url, timeout=120) as response, part.open("wb") as file:  # noqa: S310  # nosec B310 (fixed https addresses above)
            shutil.copyfileobj(response, file)
        part.replace(target)  # a broken download never looks finished
        print(f"got {name}")


if __name__ == "__main__":
    main()
