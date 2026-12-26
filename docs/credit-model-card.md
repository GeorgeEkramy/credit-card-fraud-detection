# Model card: repayment risk

## Intended use

A second opinion for a person or lender who wants to know how risky a borrowing looks, and why. **Not** a credit
decision system: each model learned from one country and period, and none is validated by a regulator.

## Models

| | Small business | Card holder | Company | Cash flow |
|---|---|---|---|---|
| Data | US SBA 7(a), public domain | UCI 350, CC BY 4.0 | UCI 365, CC BY 4.0 | PKDD'99 bank data |
| "Bad" means | written off | misses next payment | bankrupt in 1-5 years | loan unpaid or in debt |
| Split | by year: 2010-13 / 2014 / 2015-17 | stratified | stratified, duplicates removed | repeated 5-fold CV |
| ROC-AUC | 0.68 | 0.76 | 0.79 | 0.76 / 0.88 with balances |
| PR-AUC (base rate) | 0.14 (0.08) | 0.53 (0.22) | 0.23 (0.05) | 0.23 / 0.64 (0.11) |

LightGBM with monotone limits (more debt can never mean less risk) and Platt calibration.

## Choices that matter

* **Leaks removed.** The SBA loan term is rewritten after default; the secondary-market flag is filled in unevenly.
* **No currency.** Card, company and cash-flow models use ratios only. The business model uses US dollars.
* **No protected traits as inputs** (sex, age, education, location). They are kept to audit outcomes.
* **The interest rate** offered is an input to the business model. It reflects the lender's own judgement, so the
  model is partly repeating it.

## Limits

* Only approved loans are recorded, so the models say nothing about people who were turned away.
* The business model only sees loans that have ended. Long loans still running are missing from recent years.
* Younger and less-educated card holders are declined more often at one threshold, because they missed more
  payments in the data. A lender must justify that or set the policy differently.
* The bank data is from the Czech Republic in the 1990s, with 76 unpaid loans.
