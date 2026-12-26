// Can this statement carry a loan? features() mirrors ml/fraud_ml/credit/cashflow.py; cashflow-parity.json keeps them equal.
import { predict, type TreeNode } from "../check/engine";
import data from "./cashflow.json";

/** One movement on an account: money in is positive. Time in seconds. */
export type Line = { time: number; amount: number; balance: number | null };
export type Loan = { amount: number; months: number; rate: number };

type Model = { features: string[]; trees: TreeNode[][]; metrics: { roc_auc: number } };
const trained = data as unknown as { loans: number; base_rate: number; models: { flow: Model; balance: Model } };
export const LOANS = trained.loans;
export const BASE_RATE = trained.base_rate;

const DAY = 86_400;
export const FEWEST_MONTHS = 3;

export function instalment({ amount, months, rate }: Loan): number {
  const monthly = rate / 1200;
  return monthly ? (amount * monthly) / (1 - (1 + monthly) ** -months) : amount / months;
}

/** The loan that a given instalment pays off: the inverse of instalment(). */
export function principal(payment: number, months: number, rate: number): number {
  const monthly = rate / 1200;
  return monthly ? (payment * (1 - (1 + monthly) ** -months)) / monthly : payment * months;
}

const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);
const mean = (values: number[]) => sum(values) / values.length;

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2;
}

/** The twelve months up to the latest entry. */
export function lastYear(lines: Line[]): Line[] {
  const latest = Math.max(...lines.map((line) => line.time));
  return lines.filter((line) => line.time > latest - 365 * DAY);
}

export function monthly(lines: Line[]) {
  const months = new Map<string, { income: number; spend: number }>();
  for (const { time, amount } of lines) {
    const key = new Date(time * 1000).toISOString().slice(0, 7);
    const month = months.get(key) ?? months.set(key, { income: 0, spend: 0 }).get(key)!;
    if (amount > 0) month.income += amount;
    else month.spend -= amount;
  }
  return [...months.values()];
}

export function features(lines: Line[], payment: number, amount: number, term: number): Record<string, number> {
  const months = monthly(lines);
  const income = months.map((m) => m.income);
  const spend = months.map((m) => m.spend);
  const typical = Math.max(median(income), 1);
  const average = mean(income);
  const row: Record<string, number> = {
    payment_to_income: payment / typical,
    amount_to_income: amount / typical,
    term,
    spend_to_income: sum(spend) / Math.max(sum(income), 1),
    income_variation: Math.sqrt(mean(income.map((x) => (x - average) ** 2))) / Math.max(average, 1),
    short_months: mean(months.map((m) => Number(m.spend > m.income))),
  };
  const balances = lines.map((line) => line.balance);
  if (balances.every((balance) => balance !== null)) {
    row.lowest_balance = Math.min(...balances) / typical;
    row.usual_balance = mean(balances) / typical;
    row.low_balance_share = mean(balances.map((balance) => Number(balance < 0.1 * typical)));
  }
  return row;
}

/** Null when the statement is too short, or money hardly ever comes in. */
export function affordability(all: Line[], loan: Loan) {
  if (!all.length) return null;
  const lines = lastYear(all);
  const months = monthly(lines);
  const income = median(months.map((m) => m.income));
  if (months.length < FEWEST_MONTHS || income <= 0) return null;

  const payment = instalment(loan);
  const spare = median(months.map((m) => m.income - m.spend));
  // room for a bad month (a fifth of income gone), and never more than 40% of income
  const safe = Math.max(0, Math.min(spare - 0.2 * income, 0.4 * income));
  const verdict = payment > spare ? "no" : payment > safe ? "tight" : "fits";

  const row = features(lines, payment, loan.amount, loan.months);
  const model = "lowest_balance" in row ? trained.models.balance : trained.models.flow;
  const { probability, shares } = predict(model, model.features.map((name) => row[name]!));
  const reasons = model.features
    .map((feature, i) => ({ feature, value: shares[i]! }))
    .filter((reason) => reason.value)
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
    .slice(0, 4);

  return {
    months: months.length,
    income,
    spare,
    payment,
    share: payment / income,
    left: spare - payment,
    stressed: spare - 0.2 * income - payment,
    safe,
    verdict,
    probability,
    reasons,
  } as const;
}
