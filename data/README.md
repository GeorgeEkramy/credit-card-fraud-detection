# Data

The dataset is not committed (150 MB, and it has its own licence).

**Source:** [Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud),
Machine Learning Group, Université Libre de Bruxelles. Licensed under the Open Database License.

1. Download `creditcard.csv` from the link above.
2. Put it at `data/raw/creditcard.csv`.
3. Check it:

```bash
sha256sum data/raw/creditcard.csv
# 76274b691b16a6c49d3f159c883398e03ccd6d1ee12d9d8ee38f4b4b98551a89
```

| Column | Meaning |
|---|---|
| `Time` | Seconds since the first transaction in the file (two days in total) |
| `V1`-`V28` | Anonymised principal components |
| `Amount` | Transaction amount in EUR |
| `Class` | 1 = fraud |

**Citation:** A. Dal Pozzolo, O. Caelen, R. A. Johnson and G. Bontempi, *Calibrating probability with
undersampling for unbalanced classification*, IEEE CIDM, 2015.

**Why no extra datasets?** `V1`-`V28` are a private PCA of this bank's raw fields. Other public fraud
datasets have different columns, so their rows cannot be added to this training set.
