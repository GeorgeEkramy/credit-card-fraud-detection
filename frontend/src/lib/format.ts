const euro = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" });
const count = new Intl.NumberFormat("en-IE");
const when = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });

export const money = (value: number) => euro.format(value);
export const whole = (value: number) => count.format(value);
export const percent = (value: number, digits = 1) => `${(value * 100).toFixed(digits)}%`;
export const dateTime = (iso: string) => when.format(new Date(iso));

/** Tiny probabilities should not all read "0.0%". */
export const risk = (p: number) => (p > 0 && p < 0.001 ? "<0.1%" : percent(p));
