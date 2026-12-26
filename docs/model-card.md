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

A later round tried to do better: five-seed averaging of the boosted models and every combination of five models.
The best cross-validation score was unchanged (0.785, the same three models), so nothing was replaced. One averaged
combination scored 0.814 on the test period against 0.803, but it did not win cross-validation, and the test period
had already been looked at, so it does not count. The limit here is the data: two days, anonymised inputs and no
card history.

## Performance on the test period

| Metric | Value |
|---|---|
| PR-AUC | 0.803 (95% bootstrap interval 0.714 to 0.882) |
| ROC-AUC | 0.990 |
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

# Statement checker model

A second model, behind the "Check my statement" page. The model above cannot score a personal statement, because
its inputs are one bank's private components.

- **Purpose:** point a person to the payments in their own statement that are worth a look. It does not decide
  anything and cannot know that a payment is fraud.
- **Data:** [simulated card histories](../data/README.md) split by time (60/20/20). Each history is cut into
  statements of 30 to 90 days; a third keep only the date, as many bank exports do.
- **Inputs:** 17 comparisons with the rest of the same statement: amount against the usual, how familiar the
  merchant is, how many and how large the payments around it are, time of day, weekday and repeats. No currency,
  identity, location, age or gender.
- **Model:** LightGBM exported as JSON and run in the browser by
  [`engine.ts`](../frontend/src/check/engine.ts). Training fails if the browser's scores differ from LightGBM's by
  more than 0.0001.

## Performance on the later period

370,243 payments, 1,325 of them fraud, in 2,398 statements. PR-AUC 0.922, ROC-AUC 0.997.

| Label shown | Probability at least | Fraud found | Flags that were fraud | Flags per 1,000 payments |
|---|---|---|---|---|
| Worth a look (everything flagged) | 0.21 | 89% | 82% | 3.9 |
| Check this first | 0.54 | 85% | 91% | 3.3 |

Both cut-offs were chosen on the validation period: the first counts missing a fraud as worse than a false alarm,
the second weighs them equally.

| What was tried (validation PR-AUC) | |
|---|---|
| Only the payments before each one | 0.80 |
| Payments before and after | 0.90 |
| Both, plus past-only counts, week-wide large payments and weekday | 0.93 |

Hand-written fraud rules (a tiny test charge, a very large payment, a burst) were right only 0.1% to 6% of the
time on the test period and were removed. Two billing checks remain because they state facts: the same amount
charged twice within a day, and a monthly payment that went up.

## Limitations

- **Simulated data.** The fraud patterns are the simulator's. Do not expect these numbers on real statements.
- Short bursts score lower: in the example statement, three stolen-card charges score 24% to 34%, so they show as
  "Worth a look" and not "Check this first".
- It does not recognise card testing: a very small verification charge is not flagged.
- The same simulated cards appear in the training and test periods.
- It reads payments made after the one it judges, so it suits reviewing a statement, not approving a payment as it
  happens.

# Real-time guard

A third model, which answers while a payment is being made.

- **Purpose:** approve, review or block one payment, using what the same card did before it.
- **Data:** [simulated card histories](../data/README.md), split by time (60/20/20).
- **Inputs:** 17 values from the payment and the card's last 60 days: the amount against what is usual for the card,
  payments in the last hour, day and week, time since the last one, whether the merchant is new, hour and weekday.
  Only earlier payments are read, and training and the API call the same function.
- **Model:** LightGBM with Platt calibration fitted on the validation period.

## Performance on the later period

370,479 payments, 1,349 of them fraud. PR-AUC 0.969, ROC-AUC 0.999.

## From a probability to a decision

A score alone does not say what to do. The guard picks the choice with the lowest expected cost:

| Cost of a mistake | Default |
|---|---|
| Missed fraud | amount x (1 - gross margin) + dispute fee 30 + staff 50 (the whole amount for a card issuer) |
| Good payment blocked | amount x gross margin 40% + lost goodwill 15 |
| Manual review | 4 |

![Which choice is cheapest for each amount and probability](figures/guard-decisions.png)

The larger the payment, the sooner it goes to review and the more certain the model must be before blocking it.

With these defaults on the later period, expected cost falls from 548,267 (approving everything) to 10,989. The guard
stops 97.7% of fraud, 55% of the payments it reviews or blocks are fraud, 0.37% go to review and 0.27% are blocked.
This assumes a reviewer always decides correctly, so real savings will be smaller. Anyone can try their own costs in
the console; an administrator saves them.

## What was tried

| Validation PR-AUC | |
|---|---|
| Four LightGBM settings | 0.972 to 0.973 (all within 0.0012; the faster one was kept) |
| Isolation Forest on its own | 0.34 |
| Isolation Forest score added as an input | 0.973, no gain, so it is not used |

## Limitations

- **Simulated data.** Real fraud is harder; expect a much lower score, and retrain on your own labelled payments.
- The model learned US dollar amounts. Other currencies are converted by purchasing power, which says how large a
  purchase is, not how people in that country spend. Retrain on local data before relying on it.
- Simulated cards are busy. For new or rarely used cards there is little history, and large online payments go to
  review more readily.
- Send the time with the cardholder's UTC offset. Without it the hour of day is judged in UTC.
- Card history holds only payments sent to this service, so it starts empty.
- Fairness could not be assessed, and it does not use names, age or gender.
