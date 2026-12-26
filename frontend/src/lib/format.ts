const euro = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" });
const count = new Intl.NumberFormat("en-IE");
const when = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });

export const money = (value: number) => euro.format(value);
/** An amount in any currency. */
export const inCurrency = (value: number, currency: string) =>
  new Intl.NumberFormat("en-IE", { style: "currency", currency }).format(value);
export const whole = (value: number) => count.format(value);
export const percent = (value: number, digits = 1) => `${(value * 100).toFixed(digits)}%`;
export const dateTime = (iso: string) => when.format(new Date(iso));

/** Now, with this device's UTC offset: the guard judges the hour of day as the cardholder sees it. */
export function localNow(date = new Date()) {
  const offset = -date.getTimezoneOffset();
  const two = (n: number) => String(Math.floor(n)).padStart(2, "0");
  const wall = new Date(date.getTime() + offset * 60_000).toISOString().slice(0, -1);
  return `${wall}${offset < 0 ? "-" : "+"}${two(Math.abs(offset) / 60)}:${two(Math.abs(offset) % 60)}`;
}

/** Tiny probabilities should not all read "0.0%". */
export const risk = (p: number) => (p > 0 && p < 0.001 ? "<0.1%" : percent(p));
