# Data

Datasets are not committed: they are large and have their own licences.

## Card transactions (main model)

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

## Simulated card histories (statement checker)

The statement checker needs card histories with merchants and card identifiers, which the data above does not
have. It uses [ledgerfm-demo-sparkov](https://huggingface.co/datasets/tripathyShaswata/ledgerfm-demo-sparkov)
(CC0): 1,852,394 transactions by 999 simulated cards over 2019 and 2020, 9,651 of them fraud. It is a copy of
[Kaggle kartik2112/fraud-detection](https://www.kaggle.com/datasets/kartik2112/fraud-detection), generated with
Brandon Harris's Sparkov simulator. **No real person's transactions are in it.**

```bash
curl -L -o data/raw/sparkov.parquet \
  https://huggingface.co/datasets/tripathyShaswata/ledgerfm-demo-sparkov/resolve/838dddd67103b809fd8a9a8ceec3a1fd1efa09d9/sparkov.parquet
sha256sum data/raw/sparkov.parquet
# 120de98a93b626db442a74f0d5b5e2fac27d01c8691217ad3abd09d8fb7fa140

python -m fraud_ml.statement   # about 3 minutes; needs Node 24
```
