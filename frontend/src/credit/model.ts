/** The repayment-risk models as the server describes them, and what the pages work out from that. */
import type { Statement } from "../check/parse";
import { msg } from "../i18n";
import { AppError } from "../lib/errors";
import type { Contribution } from "../lib/types";

export type Feature = {
  name: string;
  label: string;
  kind: "number" | "percent" | "choice";
  choices: string[];
  better: number;
  typical: number;
};
export type Rates = {
  group: string;
  rows: number;
  default_rate: number;
  mean_probability: number;
  approval_rate: number;
  false_decline_rate: number;
  caught_rate: number;
};
export type Card = {
  key: string;
  source: string;
  version: string;
  base_rate: number;
  features: Feature[];
  metrics: { rows: number; bad: number; base_rate: number; roc_auc: number; pr_auc: number; ks: number };
  calibration: { predicted: number; observed: number; rows: number }[];
  fairness: Record<string, Rates[]>;
  drift: { period: number; rows: number; default_rate: number; mean_probability: number; psi: number; roc_auc: number; part: string[] }[];
};
export type Values = Record<string, number | null>;
export type Assessment = {
  id: number;
  product: string;
  at: string;
  probability: number;
  reasons: Contribution[];
  suggestions: { feature: string; value: number; probability: number }[];
};

export const KINDS = [
  { key: "business", label: msg("Business loan") },
  { key: "cardholder", label: msg("Credit card holder") },
  { key: "company", label: msg("Company") },
] as const;

export const MAX_ROWS = 1000;

/** Percentages are typed as 30, not as 0.3. */
export const toText = (feature: Feature, value: number | null) =>
  value === null ? "" : String(feature.kind === "percent" ? Math.round(value * 10_000) / 100 : value);

export function toValue(feature: Feature, text: string): number | null {
  const clean = text.trim().replace(/%$/, "").replace(",", ".");
  if (!clean) return null;
  const number = Number(clean);
  return feature.kind === "percent" ? number / 100 : number;
}

/** Lend while the expected result is clearly positive; ask a person near the point where it breaks even. */
export function advise(probability: number, profit: number, loss: number) {
  const threshold = profit / (profit + loss);
  const action = probability < threshold * 0.75 ? "approve" : probability > threshold * 1.25 ? "decline" : "review";
  return { threshold, action, expected: (1 - probability) * profit - probability * loss } as const;
}

/** A file to fill in: the names the server expects, and one typical borrower. */
export const template = (card: Card) =>
  [card.features.map((f) => f.name).join(","), card.features.map((f) => toText(f, f.typical)).join(",")].join("\n");

export function rowsFromCsv(card: Card, { header, rows }: Statement): Values[] {
  const names = header.map((name) => name.toLowerCase());
  const missing = card.features.filter((f) => !names.includes(f.name)).map((f) => f.name);
  if (missing.length) {
    throw new AppError(msg("The file is missing these columns: {columns}. Download the example to see the layout."), {
      columns: missing.join(", "),
    });
  }
  if (!rows.length) throw new AppError(msg("The file has a header line but no rows."));
  if (rows.length > MAX_ROWS) throw new AppError(msg("There are too many rows. The most allowed at once is {limit}."), { limit: MAX_ROWS });
  return rows.map((row, index) =>
    Object.fromEntries(
      card.features.map((feature) => {
        const text = row[names.indexOf(feature.name)] ?? "";
        // a choice may be written as its number or as its English name
        const named = feature.choices.findIndex((choice) => choice.toLowerCase() === text.trim().toLowerCase());
        const value = feature.kind === "choice" && named >= 0 ? named : toValue(feature, text);
        const wrong =
          value === null
            ? feature.kind === "choice"
            : !Number.isFinite(value) || (feature.kind === "choice" && !(value in feature.choices));
        if (wrong) {
          throw new AppError(
            feature.kind === "choice"
              ? msg("Line {line} of the file: the {column} column must be one of these: {choices}.")
              : msg("Line {line} of the file: the value in the {column} column is not a valid number."),
            { line: index + 2, column: feature.name, choices: feature.choices.join(", ") },
          );
        }
        return [feature.name, value];
      }),
    ),
  );
}
