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

## Text messages (scam check)

Two public sets of real messages, both CC BY 4.0:

- [Arabic SMS Spam Dataset](https://zenodo.org/records/24934692) (Saad, Aborizka, Kamel and Dahroug, 2026): 28,429
  messages given by volunteers in Egypt, 2020 to 2023, anonymised. Its spam is mostly advertising.
- [SMS Spam Collection](https://archive.ics.uci.edu/dataset/228) (Almeida and Hidalgo, UCI): 5,574 English messages.

Neither labels scams as such, so the model learns "business message or personal one" and the scam warnings are rules.

```bash
mkdir -p data/raw/sms-egypt data/raw/sms-uci
curl -L -o data/raw/sms-egypt/ARA_SMS_Dataset_Final.csv "https://zenodo.org/records/24934692/files/ARA_SMS_Dataset_Final.csv?download=1"
curl -L -o data/raw/sms-egypt/splits.npz "https://zenodo.org/records/24934692/files/splits_holdout10_cv5_seed42.npz?download=1"
curl -L -o data/raw/sms-uci/sms.zip https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip
python -m zipfile -e data/raw/sms-uci/sms.zip data/raw/sms-uci
md5sum data/raw/sms-egypt/*            # b02fc7dd83cf5314d59831b31a3abee6 (csv), b75aed25aa5d73a6bb2b9586a5c7ea9d (npz)
sha256sum data/raw/sms-uci/sms.zip     # 1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3

python -m fraud_ml.messages            # under a minute; needs Node 24
```
