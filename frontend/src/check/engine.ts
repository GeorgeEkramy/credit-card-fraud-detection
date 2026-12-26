// Everything "Check my statement" decides. No imports, so the training code can run this exact file with Node.
// features() mirrors statement_features() in ml/fraud_ml/statement.py.

/** time: seconds; amount: money spent, positive. */
export type Payment = { time: number; merchant: string; amount: number };
type Split = [feature: number, threshold: number, missing: number, defaultLeft: number, left: number, right: number, value: number];
export type TreeNode = [leaf: number] | Split;
export type Model = { version: string; threshold: number; urgent: number; features: string[]; trees: TreeNode[][] };
/** English text with {placeholders}, so that the page can translate it. */
export type Reason = { text: string; values?: Record<string, number | string> };
export type Result = { probability: number; rule: boolean; urgent: boolean; flagged: boolean; reasons: Reason[] };

const HOUR = 3_600;
const DAY = 86_400;

export function merchantKey(description: string): string {
  const words = description.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
  return words.filter((w) => !/\p{N}/u.test(w)).slice(0, 3).join(" ") || description.toLowerCase();
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2;
}

/** What is usual in this statement: the yardstick for every payment in it. */
function habits(payments: Payment[]) {
  const amounts = payments.map((p) => p.amount);
  const logs = amounts.map(Math.log);
  const centre = median(logs);
  const keys = payments.map((p) => merchantKey(p.merchant));
  const merchants = new Map<string, number[]>();
  keys.forEach((key, i) => (merchants.get(key) ?? merchants.set(key, []).get(key)!).push(i));
  return {
    amounts,
    logs,
    centre,
    spread: median(logs.map((l) => Math.abs(l - centre))),
    typical: median(amounts),
    sorted: [...amounts].sort((a, b) => a - b),
    keys,
    merchants,
    merchantTypical: new Map([...merchants].map(([key, rows]) => [key, median(rows.map((i) => amounts[i]!))])),
  };
}
type Habits = ReturnType<typeof habits>;

/** Number of values that are <= x. */
function rankOf(sorted: number[], x: number): number {
  let low = 0;
  let high = sorted.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (sorted[middle]! <= x) low = middle + 1;
    else high = middle;
  }
  return low;
}

/** Payments ordered by time. */
export function features(payments: Payment[], hasTime: boolean, usual: Habits = habits(payments)): number[][] {
  const { amounts, logs, centre, spread, typical, sorted, keys, merchants, merchantTypical } = usual;
  const times = payments.map((p) => p.time);
  const running = (values: number[]) => values.reduce<number[]>((sum, v) => (sum.push(sum.at(-1)! + v), sum), [0]);
  const counted = running(amounts.map(() => 1));
  const spent = running(amounts);
  const large = amounts.map((a) => Number(a > 3 * typical));
  const larges = running(large);
  const small = amounts.map((a) => Number(a < 0.2 * typical));
  const smalls = running(small);

  // Rows closer than this many hours to each payment, before or after. Both ends only move forward.
  const window = (hours: number) => {
    let low = 0;
    let high = 0;
    return times.map((time): [low: number, high: number] => {
      while (times[low]! <= time - hours * HOUR) low++;
      while (high < times.length && times[high]! < time + hours * HOUR) high++;
      return [low, high];
    });
  };
  const day = window(24);
  const twoDays = window(48);
  const threeDays = window(72);
  const week = window(168);

  return payments.map(({ time, amount }, i) => {
    const around = (total: number[], [low, high]: [number, number], own: number) => total[high]! - total[low]! - own;
    let repeat = 0;
    for (let j = threeDays[i]![0]; j < i; j++) if (keys[j] === keys[i] && Math.abs(amounts[j]! - amount) < 0.005) repeat = 1;
    const gaps = [times[i - 1], times[i + 1]].filter((t) => t !== undefined).map((t) => Math.abs(time - t) / HOUR);
    return [
      Math.log(amount / typical),
      rankOf(sorted, amount) / amounts.length,
      (logs[i]! - centre) / (1.4826 * spread + 0.1),
      Math.min(merchants.get(keys[i]!)!.length, 20),
      Math.log(amount / merchantTypical.get(keys[i]!)!),
      around(counted, day[i]!, 1),
      Math.log1p(around(spent, day[i]!, amount) / typical),
      around(larges, twoDays[i]!, large[i]!),
      around(smalls, day[i]!, small[i]!),
      gaps.length ? Math.log1p(Math.min(...gaps)) : NaN,
      hasTime ? Math.floor((time % DAY) / HOUR) : NaN,
      repeat,
      counted[i]! - counted[day[i]![0]]!,
      Math.log1p((spent[i]! - spent[day[i]![0]]!) / typical),
      larges[i]! - larges[twoDays[i]![0]]!,
      around(larges, week[i]!, large[i]!),
      (Math.floor(time / DAY) + 4) % 7,
    ];
  });
}

/** Gradient-boosted trees, with each feature's share of the result (the change at every split it decided). */
export function predict(model: Pick<Model, "trees">, row: number[]): { probability: number; shares: number[] } {
  const shares = row.map(() => 0);
  let sum = 0;
  for (const tree of model.trees) {
    let node = tree[0]!;
    while (node.length > 1) {
      const [feature, threshold, missing, defaultLeft, left, right, value] = node as Split;
      let x = row[feature]!;
      if (Number.isNaN(x) && missing !== 1) x = 0;
      const unknown = (missing === 1 && Number.isNaN(x)) || (missing === 2 && Math.abs(x) <= 1e-35);
      const next = tree[(unknown ? defaultLeft === 1 : x <= threshold) ? left : right]!;
      shares[feature]! += (next.length > 1 ? (next as Split)[6] : next[0]) - value;
      node = next;
    }
    sum += node[0];
  }
  return { probability: 1 / (1 + Math.exp(-sum)), shares };
}

const times = (x: number) => (x >= 10 ? Math.round(x) : Math.round(x * 10) / 10);

/** Billing mistakes that are facts, not guesses, so they need no model. Payments ordered by time. */
function rules(payments: Payment[], usual: Habits): Reason[][] {
  const { amounts, merchants } = usual;
  const reasons: Reason[][] = payments.map(() => []);

  for (const rows of merchants.values()) {
    // Charged twice within a day, but not a habit such as a daily ticket.
    for (const i of rows) {
      const same = rows.filter((j) => Math.abs(amounts[j]! - amounts[i]!) < 0.005);
      if (same.length === 2 && same[1] === i && payments[i]!.time - payments[same[0]!]!.time < DAY)
        reasons[i]!.push({ text: "Possibly charged twice: the same amount to the same merchant within a day" });
    }

    // A monthly payment of a steady amount that just went up.
    if (rows.length < 3) continue;
    const monthly = rows.slice(1).every((row, n) => {
      const gap = (payments[row]!.time - payments[rows[n]!]!.time) / DAY;
      return gap >= 25 && gap <= 35;
    });
    const latest = rows.at(-1)!;
    const before = rows.slice(0, -1).map((i) => amounts[i]!);
    if (monthly && Math.max(...before) <= 1.01 * Math.min(...before) && amounts[latest]! > 1.05 * before.at(-1)!)
      reasons[latest]!.push({
        text: "This monthly payment went up from {before} to {after}",
        values: { before: before.at(-1)!, after: amounts[latest]! },
      });
  }
  return reasons;
}

/** Why the model is worried, in words, strongest first. Only says what the numbers actually show. */
function explain(row: number[], shares: number[], payment: Payment, usual: Habits): Reason[] {
  const [merchantCount, nearby, weekLarge, hour, repeat] = [row[3]!, row[5]!, row[15]!, row[10]!, row[11]!];
  const ratio = payment.amount / usual.typical;
  const groups: [columns: number[], reason: Reason | false][] = [
    [[0, 1, 2, 4], ratio >= 1.5 && { text: "{times}× your typical payment", values: { times: times(ratio) } }],
    [[10], (hour >= 22 || hour <= 5) && { text: "Made at night ({hour}:00)", values: { hour: String(hour).padStart(2, "0") } }],
    [[3], merchantCount === 1 && { text: "The only payment to this merchant in the statement" }],
    [[5, 6, 9, 12, 13], nearby >= 3 && { text: "{count} other payments within a day of it", values: { count: nearby } }],
    [[7, 8, 14, 15], weekLarge >= 1 && { text: "Other large payments the same week: {count}", values: { count: weekLarge } }],
    [[11], repeat === 1 && { text: "Same amount to the same merchant again" }],
  ];
  const found = groups
    .map(([columns, reason]) => ({ reason, weight: columns.reduce((sum, c) => sum + shares[c]!, 0) }))
    .filter((g): g is { reason: Reason; weight: number } => Boolean(g.reason) && g.weight > 0)
    .sort((a, b) => b.weight - a.weight)
    .slice(0, 3)
    .map((g) => g.reason);
  return found.length ? found : [{ text: "An unusual mix of amount, timing and merchant for you" }];
}

/** Results come back in the order the payments were given. */
export function analyse(payments: Payment[], hasTime: boolean, model: Model): Result[] {
  const order = payments.map((_, i) => i).sort((a, b) => payments[a]!.time - payments[b]!.time);
  const sorted = order.map((i) => payments[i]!);
  const usual = habits(sorted);
  const checks = rules(sorted, usual);
  const results = new Array<Result>(payments.length);
  features(sorted, hasTime, usual).forEach((row, i) => {
    const { probability, shares } = predict(model, row);
    const risky = probability >= model.threshold;
    const rule = checks[i]!.length > 0;
    const reasons = [...checks[i]!, ...(risky ? explain(row, shares, sorted[i]!, usual) : [])];
    results[order[i]!] = { probability, rule, urgent: probability >= model.urgent, flagged: risky || rule, reasons };
  });
  return results;
}
