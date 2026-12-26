# Model card

Version `28c1558de0d1`. The same facts are served by `GET /api/v1/model` and stored in
[`artifacts/model_card.json`](../artifacts/model_card.json).

## Purpose

Rank card transactions by the probability of fraud so that analysts review the riskiest first. It supports a human
decision; it is not meant to block a cardholder on its own.

## Data

[ULB credit card transactions](../data/README.md): two days, September 2013, European cardholders.

| | Rows | Frauds |
|---|---:|---:|
| Original | 284,807 | 492 |
| After removing 1,081 exact duplicates | 283,726 | 473 |
| Training and validation (first 80% by time) | 226,980 | 399 |
| Test (last 20%) | 56,746 | 74 |

**Inputs:** `V1`-`V28` (anonymised principal components), the logarithm of the amount, and the hour of day derived
from `Time`.

## Selection

1. Each family was tuned with Optuna on four expanding time windows inside the training period.
2. The champion (a single model or an average of the best ones), its calibration and its threshold were chosen from
   those out-of-fold predictions.
3. The test period was scored once.

| Model | Cross-validation PR-AUC | Spread | Test PR-AUC | |
|---|---:|---:|---:|---|
| LightGBM | 0.783 | 0.056 | 0.800 | in the ensemble |
| CatBoost | 0.782 | 0.051 | 0.800 | in the ensemble |
| XGBoost | 0.781 | 0.047 | 0.794 | in the ensemble |
| LightGBM with SMOTE | 0.773 | 0.054 | 0.803 | |
| Random forest | 0.761 | 0.050 | 0.778 | benchmark only |
| Neural network | 0.761 | 0.072 | 0.820 | |
| Logistic regression | 0.724 | 0.110 | 0.768 | |
| Autoencoder (unsupervised) | 0.294 | 0.271 | 0.335 | benchmark only |

The neural network has the best test score and was **not** chosen: picking it for that would be tuning on the test
set.

## Performance on the test period

| Metric | Value |
|---|---|
| PR-AUC | 0.803 (95% bootstrap interval 0.714 to 0.882) |
| ROC-AUC | 0.991 |
| Threshold | 0.0254 (probability) |
| Precision / recall / F1 | 0.536 / 0.797 / 0.641 |
| Confusion | 59 caught, 15 missed, 51 false alarms, 56,621 correctly passed |
| Cost at €5 a review | €2,948, against €7,728 with no model |

The threshold minimises money lost on the validation predictions: missed fraud amounts plus review costs. With a
different review cost, retrain with another `review_cost` in [`train.yaml`](../ml/configs/train.yaml), or explore
the trade-off with the slider on the Overview page.

## Explanations

Each decision lists the features that pushed the score up or down (SHAP values in log-odds, averaged over the
three models). Because `V1`-`V28` are anonymised, the reasons identify *which* signals mattered, not what they mean
in business terms.

## Monitoring

The Monitoring page compares recent inputs with the training data using the Population Stability Index (below 0.10
stable, above 0.25 shifted). Hour of day is left out: a window of a few hours always differs from whole days.
Some inputs already drift between the first and second day, so expect to retrain regularly.

Drift in inputs is not a drop in accuracy. That needs confirmed labels, which arrive late; the analyst verdicts
stored by the service are the starting point.

## Limitations

- Only 74 frauds to test on, so differences of a few hundredths in PR-AUC are noise.
- Two days of data cannot show weekly or seasonal behaviour, and the hour of day counts from the first record, not
  from a known clock time.
- One bank, one region, 2013. Fraud patterns change.
- No cardholder history (velocity, location, merchant), usually the strongest signals in production.
- **Fairness could not be assessed:** the data has no information about cardholders. Do this before real use.
