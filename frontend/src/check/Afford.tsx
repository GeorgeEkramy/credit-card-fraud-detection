/** "Can I afford this loan?", answered from the statement that is already open. Nothing leaves the browser. */
import { useState } from "react";
import { Contributions } from "../components/Contributions";
import { Badge, Card, Field, Stat, Warning } from "../components/ui";
import { affordability, BASE_RATE, LOANS, principal } from "../credit/cashflow";
import { msg, t } from "../i18n";
import { percent, risk, whole } from "../lib/format";
import { money } from "./money";
import { type Options, type Statement, toLedger } from "./parse";

const VERDICTS = {
  fits: { tone: "ok", label: msg("It fits your money") },
  tight: { tone: "warn", label: msg("It would be tight") },
  no: { tone: "danger", label: msg("It does not fit your money") },
} as const;

const REASONS: Record<string, string> = {
  payment_to_income: msg("Instalment against monthly income"),
  amount_to_income: msg("Loan size against monthly income"),
  term: msg("Length of the loan"),
  spend_to_income: msg("Share of income spent"),
  income_variation: msg("How much income changes between months"),
  short_months: msg("Months spending more than came in"),
  lowest_balance: msg("Lowest balance"),
  usual_balance: msg("Usual balance"),
  low_balance_share: msg("How often the balance ran low"),
};

export function Afford({ statement, options }: { statement: Statement; options: Options }) {
  const [form, setForm] = useState({ amount: "", months: "12", rate: "20" });
  const [amount, months, rate] = [Number(form.amount), Math.round(Number(form.months)), Number(form.rate)];
  const asked = amount > 0 && months >= 1 && months <= 360 && rate >= 0;
  const lines = toLedger(statement, options);
  const result = asked ? affordability(lines, { amount, months, rate }) : null;
  const edit = (name: keyof typeof form) => (event: { target: { value: string } }) =>
    setForm({ ...form, [name]: event.target.value });

  return (
    <Card title={t("Can you afford a loan?")} hint={t("Judged from the money in and out of this statement. No credit history is needed.")}>
      <div className="grid gap-3 sm:grid-cols-3 print:hidden">
        <Field label={t("Loan amount")} type="number" inputMode="decimal" min="0" step="any" value={form.amount} onChange={edit("amount")} />
        <Field label={t("Months to repay")} type="number" inputMode="numeric" min="1" max="360" value={form.months} onChange={edit("months")} />
        <Field label={t("Yearly interest rate (%)")} type="number" inputMode="decimal" min="0" step="any" value={form.rate} onChange={edit("rate")} />
      </div>
      <div aria-live="polite" className="mt-4 space-y-4">
        {asked && !result && (
          <Warning>
            {t("This needs at least three months that show money coming in, such as a salary or takings. Export a longer statement with deposits.")}
          </Warning>
        )}
        {result && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 [&>:last-child]:col-span-2 sm:[&>:last-child]:col-span-1">
              <Stat label={t("Usual money in, monthly")} value={money(result.income)} />
              <Stat label={t("Usually left over")} value={money(result.spare)} />
              <Stat label={t("New instalment")} value={money(result.payment)} />
            </div>
            <p>
              <Badge tone={VERDICTS[result.verdict].tone}>{t(VERDICTS[result.verdict].label)}</Badge>
            </p>
            <ul className="list-disc space-y-1 ps-5 text-sm">
              <li>{t("The instalment is {share} of your usual monthly income.", { share: percent(result.share, 0) })}</li>
              <li>{t("Left over after paying it, in a usual month: {value}", { value: money(result.left) })}</li>
              <li>{t("Left over if your income fell by a fifth: {value}", { value: money(result.stressed) })}</li>
              <li>
                {t("Largest instalment that leaves room for a bad month: {payment}, which is a loan of about {amount}.", {
                  payment: money(result.safe),
                  amount: money(principal(result.safe, months, rate)),
                })}
              </li>
              <li>{t("Many lenders and central banks limit all loan payments together to 30–50% of income. Count the ones you already pay.")}</li>
            </ul>
            <div className="border-t border-line pt-4">
              <p className="text-sm">
                {t("Estimated chance of not repaying: {risk}. Among the loans studied it was {average}.", {
                  risk: risk(result.probability),
                  average: percent(BASE_RATE),
                })}
              </p>
              <div className="mt-3">
                <Contributions
                  items={result.reasons}
                  label={(name) => t(REASONS[name] ?? name)}
                  note={t("Right of the line raises the risk, left lowers it. Longer bars matter more.")}
                />
              </div>
              <p className="mt-3 text-xs text-ink-soft">
                {t("A rough guide learned from only {count} loans made in the Czech Republic in the 1990s. It is not a lender's decision.", {
                  count: whole(LOANS),
                })}{" "}
                {result.months < 12 && t("It learned from a full year of entries, so with less, take more care.")}
              </p>
            </div>
          </>
        )}
      </div>
    </Card>
  );
}
