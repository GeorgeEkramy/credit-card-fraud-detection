/** What a statement says beyond fraud: what repeats, and where the money went. */
import { merchantKey } from "./engine";
import type { Entry } from "./parse";

const DAY = 86_400;
// name, the gaps that count as that rhythm (days), payments needed to call it one, times a year
const RHYTHMS = [
  ["week", 6, 8, 4, 52],
  ["month", 26, 35, 3, 12],
  ["year", 350, 380, 2, 1],
] as const;

export type Rhythm = (typeof RHYTHMS)[number][0];
export type Recurring = { merchant: string; every: Rhythm; amount: number; yearly: number; count: number; last: string };
export type Total = { label: string; amount: number; count: number };

function byKey(payments: Entry[]) {
  const groups = new Map<string, Entry[]>();
  for (const payment of [...payments].sort((a, b) => a.time - b.time)) {
    const key = merchantKey(payment.merchant);
    (groups.get(key) ?? groups.set(key, []).get(key)!).push(payment);
  }
  return [...groups.values()];
}

/** Subscriptions, rent and other payments that come back on a beat, dearest per year first. */
export function recurring(payments: Entry[]): Recurring[] {
  return byKey(payments)
    .flatMap((rows) => {
      const gaps = rows.slice(1).map((row, i) => (row.time - rows[i]!.time) / DAY);
      const rhythm = RHYTHMS.find(([, low, high, needed]) => rows.length >= needed && gaps.every((g) => g >= low && g <= high));
      const amounts = rows.map((r) => r.amount);
      // A price rise is still the same subscription; wildly different sums are just a shop visited often.
      if (!rhythm || Math.max(...amounts) > 1.6 * Math.min(...amounts)) return [];
      const [every, , , , perYear] = rhythm;
      const latest = rows.at(-1)!;
      return [{ merchant: latest.merchant, every, amount: latest.amount, yearly: latest.amount * perYear, count: rows.length, last: latest.day }];
    })
    .sort((a, b) => b.yearly - a.yearly);
}

/** The biggest single payments, with their day: one huge charge must be easy to see. */
export function largest(payments: Entry[], shown = 3): Total[] {
  return [...payments]
    .sort((a, b) => b.amount - a.amount)
    .slice(0, shown)
    .map(({ merchant, day, amount }) => ({ label: `${merchant} (${day})`, amount, count: 1 }));
}

/** The biggest places the money went; the rest are added together under an empty label. */
export function byMerchant(payments: Entry[], shown = 6): Total[] {
  const totals = byKey(payments)
    .map((rows) => ({ label: rows.at(-1)!.merchant, amount: rows.reduce((sum, r) => sum + r.amount, 0), count: rows.length }))
    .sort((a, b) => b.amount - a.amount);
  const rest = totals.slice(shown);
  if (rest.length < 2) return totals;
  const others = { label: "", amount: rest.reduce((sum, r) => sum + r.amount, 0), count: rest.reduce((sum, r) => sum + r.count, 0) };
  return [...totals.slice(0, shown), others];
}

/** Spent in each month, oldest first. `label` is YYYY-MM. */
export function byMonth(payments: Entry[]): Total[] {
  const months = new Map<string, Total>();
  for (const { day, amount } of payments) {
    const label = day.slice(0, 7);
    const total = months.get(label) ?? months.set(label, { label, amount: 0, count: 0 }).get(label)!;
    total.amount += amount;
    total.count++;
  }
  return [...months.values()].sort((a, b) => a.label.localeCompare(b.label));
}
