/** Repayment risk: how likely a borrower is to miss payments, why, and how good that estimate is. */
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { cx, ErrorNote, Loading, PageHeader } from "../components/ui";
import { Assess } from "../credit/Assess";
import { Many } from "../credit/Many";
import { type Card, KINDS } from "../credit/model";
import { Quality } from "../credit/Quality";
import { msg, t } from "../i18n";
import { get } from "../lib/api";

const VIEWS = [
  { key: "one", label: msg("One borrower"), View: Assess },
  { key: "many", label: msg("Many borrowers"), View: Many },
  { key: "quality", label: msg("How good is it?"), View: Quality },
] as const;

/** A row of radio buttons that look like tabs: arrows move between them, as in any radio group. */
function Choice<K extends string>({ legend, options, value, onChange }: { legend: string; options: readonly { key: K; label: string }[]; value: K; onChange: (key: K) => void }) {
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{legend}</legend>
      <div className="inline-flex flex-wrap gap-1 rounded-xl border border-line bg-surface p-1">
        {options.map((option) => (
          <label
            key={option.key}
            className={cx(
              "flex min-h-11 cursor-pointer items-center rounded-lg px-3 text-sm font-medium has-focus-visible:outline-2 has-focus-visible:outline-brand",
              value === option.key ? "bg-brand text-brand-ink" : "text-ink-soft hover:bg-raised hover:text-ink",
            )}
          >
            <input type="radio" name={legend} className="sr-only" checked={value === option.key} onChange={() => onChange(option.key)} />
            {t(option.label)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export default function Credit() {
  const models = useQuery({ queryKey: ["credit-models"], queryFn: () => get<Card[]>("/credit/models"), staleTime: Infinity });
  const [kind, setKind] = useState<(typeof KINDS)[number]["key"]>("business");
  const [view, setView] = useState<(typeof VIEWS)[number]["key"]>("one");

  const header = <PageHeader title={t("Loan risk")} subtitle={t("How likely is a borrower to miss payments, why, and what would help")} />;
  if (models.isPending) return <>{header}<Loading /></>;
  if (models.isError) return <>{header}<ErrorNote error={models.error} onRetry={() => void models.refetch()} /></>;

  const card = models.data.find((c) => c.key === kind);
  const { View } = VIEWS.find((v) => v.key === view)!;
  return (
    <>
      {header}
      <div className="mb-4 flex flex-wrap gap-4">
        <Choice legend={t("Borrower")} options={KINDS} value={kind} onChange={setKind} />
        <Choice legend={t("View")} options={VIEWS} value={view} onChange={setView} />
      </div>
      <p className="mb-4 text-sm">
        <Link to="/statement" className="underline">
          {t("No credit history? A bank statement can show what a loan would do.")}
        </Link>
      </p>
      {/* A new borrower kind has other inputs: start its view afresh. */}
      {card ? <View key={kind + view} card={card} /> : <ErrorNote error={new Error(t("The repayment-risk models are not installed on this server."))} />}
    </>
  );
}
