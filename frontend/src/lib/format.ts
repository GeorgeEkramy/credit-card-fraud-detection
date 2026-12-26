/** Numbers and dates in the reader's language. */
import { locale } from "../i18n";

const number = (value: number, options?: Intl.NumberFormatOptions) => new Intl.NumberFormat(locale(), options).format(value);

export const money = (value: number) => number(value, { style: "currency", currency: "EUR" });
/** Right-to-left text would turn "US$" into "$US", so such marks are kept together. */
const upright = (text: string) => (locale().startsWith("ar") ? text.replace(/[A-Z]{1,3}\$/g, "\u2066$&\u2069") : text);
/** An amount in any currency. */
export const inCurrency = (value: number, currency: string) => upright(number(value, { style: "currency", currency }));
export const compactMoney = (value: number, currency: string) =>
  upright(number(value, { style: "currency", currency, notation: "compact" }));
export const whole = (value: number) => number(value);
export const percent = (value: number, digits = 1) =>
  number(value, { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits });
export const dateTime = (iso: string) =>
  new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));

/** Now, with this device's UTC offset: the guard judges the hour of day as the cardholder sees it. */
export function localNow(date = new Date()) {
  const offset = -date.getTimezoneOffset();
  const two = (n: number) => String(Math.floor(n)).padStart(2, "0");
  const wall = new Date(date.getTime() + offset * 60_000).toISOString().slice(0, -1);
  return `${wall}${offset < 0 ? "-" : "+"}${two(Math.abs(offset) / 60)}:${two(Math.abs(offset) % 60)}`;
}

/** Tiny probabilities should not all read "0.0%". The mark keeps "<" on the left in right-to-left text. */
export const risk = (p: number) => (p > 0 && p < 0.001 ? `\u200e<${percent(0.001)}` : percent(p));
