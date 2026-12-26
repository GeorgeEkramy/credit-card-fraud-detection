/** Currency and writing conventions of every country, from the World Bank and Unicode (see countries.py). */
import data from "../data/countries.json";

export interface Country {
  currencies: string[];
  day_first: boolean;
  decimal_comma: boolean;
  ppp: number | null;
}

export const COUNTRIES = data.countries as Record<string, Country>;
export const RATES = data.rates as Record<string, number>;

/** How much of `currency` buys, in `country`, what one US dollar buys in the United States. */
export function perDollar(country: string, currency = COUNTRIES[country]!.currencies[0]!) {
  const local = COUNTRIES[country]!.currencies[0]!;
  const inLocal = COUNTRIES[country]!.ppp ?? RATES[local]!;
  return currency === local ? inLocal : (inLocal / RATES[local]!) * RATES[currency]!;
}

/** A US dollar figure as a round, comparable figure in another country and currency. */
export const typical = (dollars: number, country: string, currency?: string) =>
  Number((dollars * perDollar(country, currency)).toPrecision(2));

const names = (type: "region" | "currency", language: string) => new Intl.DisplayNames(language, { type });

export const countryOptions = (language = "en") =>
  Object.keys(COUNTRIES)
    .map((code) => ({ code, name: names("region", language).of(code) ?? code }))
    .sort((a, b) => a.name.localeCompare(b.name, language));

/** The country's own currencies first, then every other one. */
export function currencyOptions(country: string, language = "en") {
  const own = COUNTRIES[country]!.currencies;
  const others = Object.keys(RATES).filter((code) => !own.includes(code));
  return [...own, ...others].map((code) => ({ code, name: `${code} · ${names("currency", language).of(code) ?? code}` }));
}

/** Where the visitor most likely is; only a starting point, and always changeable. */
export function guessCountry(): string {
  if (Intl.DateTimeFormat().resolvedOptions().timeZone === "Africa/Cairo") return "EG";
  const region = new Intl.Locale(navigator.language).maximize().region;
  return region && region in COUNTRIES ? region : "EG";
}
