/** Reading the CSV files banks actually export: any delimiter, column names, number and date style. */
import type { Payment } from "./engine";

export type Columns = { date: number; description: number; amount: number };
export type Options = Columns & { dayFirst: boolean; decimalComma: boolean; spending: "negative" | "positive" };
/** How a country writes, used only where the file itself does not settle it. */
export type Habits = { day_first: boolean; decimal_comma: boolean };
export type Statement = { header: string[]; rows: string[][] };
export type Entry = Payment & { day: string };

export const MAX_ROWS = 20_000;

/** Arabic-Indic and Persian digits, and the Arabic decimal and thousands marks, as the usual ones. */
const westernDigits = (text: string) =>
  text
    .replace(/[\u0660-\u0669\u06F0-\u06F9]/g, (d) => String(d.charCodeAt(0) % 16))
    .replaceAll("\u066B", ".")
    .replaceAll("\u066C", "");

export function parseCsv(text: string): Statement {
  const clean = westernDigits(text.replace(/^\uFEFF/, ""));
  const firstLine = clean.slice(0, clean.indexOf("\n") + 1 || undefined);
  const delimiter = [",", ";", "\t"].sort((a, b) => firstLine.split(b).length - firstLine.split(a).length)[0]!;
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < clean.length && rows.length <= MAX_ROWS; i++) {
    const c = clean[i]!;
    if (quoted) {
      if (c !== '"') cell += c;
      else if (clean[i + 1] === '"') cell += clean[++i];
      else quoted = false;
    } else if (c === '"') quoted = true;
    else if (c === delimiter || c === "\n") {
      row.push(cell.trim());
      cell = "";
      if (c === "\n") {
        rows.push(row);
        row = [];
      }
    } else cell += c;
  }
  rows.push([...row, cell.trim()]);
  const filled = rows.filter((r) => r.some(Boolean));
  return { header: filled[0] ?? [], rows: filled.slice(1) };
}

/** "1,234.56", "1.234,56", "-45", "(45.00)", "EGP 45", "45.00 DR". Null when there is no number. */
export function parseAmount(raw: string, decimalComma = false): number | null {
  const negative = /^\s*\(.*\)\s*$/.test(raw) || /-/.test(raw) || /\bDR\b/i.test(raw);
  let digits = raw.replace(/[^\d.,]/g, "").replace(/^[.,]+|[.,]+$/g, "");
  if (!/\d/.test(digits)) return null;
  const comma = digits.lastIndexOf(",");
  const dot = digits.lastIndexOf(".");
  const commaIsDecimal = comma > dot && (dot >= 0 || (decimalComma ? /^\d+,\d+$/ : /^\d+,\d{1,2}$/).test(digits));
  if (commaIsDecimal) digits = digits.replaceAll(".", "").replace(",", ".");
  else digits = digits.replaceAll(",", "");
  // "1.234" is a thousand where the comma marks decimals, and a little over one where the dot does.
  const grouped = digits.split(".").length > 2 || (decimalComma && comma < 0 && /^\d{1,3}\.\d{3}$/.test(digits));
  if (grouped) digits = digits.replaceAll(".", "");
  const value = Number(digits);
  return Number.isFinite(value) ? (negative ? -value : value) : null;
}

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

export function parseDate(raw: string, dayFirst: boolean): { time: number; hasTime: boolean } | null {
  const clock = /(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap]m)?/i.exec(raw);
  const text = clock ? raw.replace(clock[0], " ") : raw;
  let year: number, month: number, day: number;
  let match: RegExpExecArray | null;
  if ((match = /(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})/.exec(text))) {
    [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  } else if ((match = /(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})/.exec(text))) {
    const [first, second] = [Number(match[1]), Number(match[2])];
    [day, month] = dayFirst ? [first, second] : [second, first];
    year = Number(match[3]) + (match[3]!.length === 2 ? 2000 : 0);
  } else if ((match = /(\d{1,2})[\s-]+([a-z]{3})[a-z]*[\s,-]+(\d{4})/i.exec(text))) {
    [day, month, year] = [Number(match[1]), MONTHS.indexOf(match[2]!.toLowerCase()) + 1, Number(match[3])];
  } else if ((match = /([a-z]{3})[a-z]*[\s-]+(\d{1,2})[\s,-]+(\d{4})/i.exec(text))) {
    [month, day, year] = [MONTHS.indexOf(match[1]!.toLowerCase()) + 1, Number(match[2]), Number(match[3])];
  } else return null;
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;

  let hour = Number(clock?.[1] ?? 0);
  if (clock?.[4]) hour = (hour % 12) + (clock[4].toLowerCase() === "pm" ? 12 : 0);
  const time = Date.UTC(year, month - 1, day, hour, Number(clock?.[2] ?? 0), Number(clock?.[3] ?? 0)) / 1000;
  return { time, hasTime: Boolean(clock) };
}

/** 13/02 can only be day first; 02/13 only month first. Undecided files are read the country's way. */
export function looksDayFirst(values: string[], otherwise = true): boolean {
  for (const value of values) {
    const match = /^\s*(\d{1,2})[-/.](\d{1,2})[-/.]\d{2,4}/.exec(value);
    if (match && Number(match[1]) > 12) return true;
    if (match && Number(match[2]) > 12) return false;
  }
  return otherwise;
}

export function guessOptions({ header, rows }: Statement, habits?: Habits): Options {
  const sample = rows.slice(0, 50);
  const column = (i: number) => sample.map((r) => r[i] ?? "").filter(Boolean);
  const share = (i: number, test: (v: string) => boolean) => column(i).filter(test).length / (column(i).length || 1);
  const named = (...patterns: RegExp[]) => {
    for (const pattern of patterns) {
      const found = header.findIndex((name) => pattern.test(name));
      if (found >= 0) return found;
    }
    return -1;
  };
  const best = (score: (i: number) => number) => header.map((_, i) => i).sort((a, b) => score(b) - score(a))[0] ?? 0;

  let date = named(/date|تاريخ/i, /posted|time/i);
  if (date < 0) date = best((i) => share(i, (v) => parseDate(v, true) !== null));
  let amount = named(/debit|paid out|withdraw|مدين/i, /amount|value|مبلغ/i);
  if (amount < 0) amount = best((i) => (i === date || /balance/i.test(header[i]!) ? -1 : share(i, (v) => /^[^a-z]*\d[\d.,]*[^a-z]*$/i.test(v))));
  let description = named(/desc|merchant|payee|narrat|details|البيان|الوصف/i, /name|memo|reference/i);
  if (description < 0) description = best((i) => (i === date || i === amount ? -1 : column(i).join("").replace(/[\d\W]/g, "").length));

  const amounts = rows.map((r) => parseAmount(r[amount] ?? "") ?? 0);
  const below = amounts.filter((a) => a < 0).length;
  return {
    date,
    description,
    amount,
    dayFirst: looksDayFirst(rows.map((r) => r[date] ?? ""), habits?.day_first),
    decimalComma: habits?.decimal_comma ?? false,
    spending: below > amounts.filter((a) => a > 0).length ? "negative" : "positive",
  };
}

const CREDIT = /credit|paid in|money in|deposit|دائن|إيداع/i;
const DEBIT = /debit|paid out|money out|withdraw|مدين|سحب/i;
const BALANCE = /balance|solde|saldo|رصيد/i;

/** Every movement, money in positive, with the balance where there is one: what affordability needs. */
export function toLedger({ header, rows }: Statement, options: Options) {
  const credit = header.findIndex((name) => CREDIT.test(name) && !DEBIT.test(name));
  const debit = header.findIndex((name) => DEBIT.test(name) && !CREDIT.test(name));
  const balance = header.findIndex((name) => BALANCE.test(name));
  const split = credit >= 0 && debit >= 0;
  const read = (row: string[], column: number) => (column < 0 ? null : parseAmount(row[column] ?? "", options.decimalComma));

  return rows.slice(0, MAX_ROWS).flatMap((row) => {
    const when = parseDate(row[options.date] ?? "", options.dayFirst);
    let amount: number | null;
    if (split) {
      const [paidIn, paidOut] = [read(row, credit), read(row, debit)];
      amount = paidIn === null && paidOut === null ? null : Math.abs(paidIn ?? 0) - Math.abs(paidOut ?? 0);
    } else {
      amount = read(row, options.amount);
      if (amount !== null && options.spending === "positive") amount = -amount;
    }
    return when && amount !== null ? [{ time: when.time, amount, balance: read(row, balance) }] : [];
  });
}

/** Money out only. Rows that are income, refunds or unreadable are counted, not guessed. */
export function toPayments({ rows }: Statement, options: Options) {
  const payments: Entry[] = [];
  let skipped = 0;
  let timed = 0;
  for (const row of rows.slice(0, MAX_ROWS)) {
    const when = parseDate(row[options.date] ?? "", options.dayFirst);
    const signed = parseAmount(row[options.amount] ?? "", options.decimalComma);
    const spent = signed === null ? 0 : options.spending === "negative" ? -signed : signed;
    if (!when || spent <= 0) {
      skipped++;
      continue;
    }
    if (when.hasTime) timed++;
    payments.push({
      time: when.time,
      amount: spent,
      merchant: row[options.description] ?? "",
      day: new Date(when.time * 1000).toISOString().slice(0, 10),
    });
  }
  return { payments, skipped, hasTime: payments.length > 0 && timed === payments.length };
}
