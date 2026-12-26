import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useModel, useSummary } from "../lib/queries";
import { compactMoney, dateTime, money, percent, risk, whole } from "../lib/format";
import type { ModelCard } from "../lib/types";
import { Bar, Card, ErrorNote, Loading, PageHeader, Stat } from "../components/ui";
import { t } from "../i18n";

const axis = { stroke: "var(--ink-soft)", fontSize: 12, tickLine: false } as const;
const tooltip = {
  contentStyle: { background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 8, color: "var(--ink)" },
  labelStyle: { color: "var(--ink-soft)" },
};

export function ThresholdExplorer({ card }: { card: ModelCard }) {
  // The live setting joins the grid, so the slider opens on exactly the headline numbers.
  const live = card.metrics.test.at_threshold;
  const table = [...card.curves.thresholds, live].sort((a, b) => a.threshold - b.threshold);
  const [index, setIndex] = useState(() => table.indexOf(live));
  const point = table[index]!;
  const saved = card.metrics.test.cost_without_model - point.cost;

  return (
    <Card title={t("Threshold explorer")} hint={t("What would change if alerts fired earlier or later? Measured on unseen test transactions.")}>
      <label htmlFor="threshold" className="flex justify-between text-sm font-medium">
        <span>{t("Alert threshold")}</span>
        <span className="tabular font-mono">{risk(point.threshold)}</span>
      </label>
      <input
        id="threshold"
        type="range"
        min={0}
        max={table.length - 1}
        value={index}
        onChange={(event) => setIndex(Number(event.target.value))}
        aria-valuetext={t("Threshold {value}", { value: risk(point.threshold) })}
        className="mt-2 h-11 w-full accent-(--brand)"
      />
      <dl aria-live="polite" className="tabular mt-2 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          [t("Frauds caught"), t("{caught} of {total}", { caught: whole(point.tp), total: whole(point.tp + point.fn) })],
          [t("False alarms"), whole(point.fp)],
          [t("Precision"), percent(point.precision)],
          [t("Net saving"), money(saved)],
        ].map(([term, value]) => (
          <div key={term} className="rounded-lg bg-raised p-3">
            <dt className="text-xs text-ink-soft">{term}</dt>
            <dd className="font-mono text-base font-semibold wrap-anywhere sm:text-lg">{value}</dd>
          </div>
        ))}
      </dl>
      <figure className="mt-4">
        <figcaption className="mb-1 text-sm text-ink-soft">
          {t("Cost of missed fraud plus reviews at {cost} each, by threshold (log scale)", { cost: money(card.review_cost) })}
        </figcaption>
        <div className="h-56" dir="ltr">
          <ResponsiveContainer>
            <LineChart data={table} margin={{ left: 4, right: 12, top: 8 }}>
              <CartesianGrid stroke="var(--line)" vertical={false} />
              <XAxis dataKey="threshold" type="number" scale="log" domain={["dataMin", "dataMax"]} ticks={[0.001, 0.01, 0.1, 0.99]} tickFormatter={risk} {...axis} />
              <YAxis {...axis} width={56} tickFormatter={(v: number) => compactMoney(v, "EUR")} />
              <Tooltip {...tooltip} formatter={(value) => [money(Number(value)), t("Cost")]} labelFormatter={(value) => t("Threshold {value}", { value: risk(Number(value)) })} />
              <ReferenceLine x={point.threshold} stroke="var(--ink)" strokeDasharray="4 4" />
              <Line dataKey="cost" stroke="var(--series-legit)" strokeWidth={2} dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </figure>
    </Card>
  );
}

function PrecisionRecall({ card }: { card: ModelCard }) {
  const data = card.curves.pr.map(([recall, precision]) => ({ recall, precision })).sort((a, b) => a.recall - b.recall);
  const point = card.metrics.test.at_threshold;
  return (
    <Card title={t("Precision and recall")} hint={t("Area under the curve (PR-AUC): {value}. The dot is the live setting.", { value: card.metrics.test.pr_auc.toFixed(3) })}>
      <div className="h-64" dir="ltr" role="img" aria-label={t("Precision-recall curve. At the live threshold precision is {precision} and recall {recall}.", { precision: percent(point.precision), recall: percent(point.recall) })}>
        <ResponsiveContainer>
          <LineChart data={data} margin={{ left: 0, right: 12, top: 8 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="recall" type="number" domain={[0, 1]} tickFormatter={(v: number) => percent(v, 0)} {...axis} />
            <YAxis domain={[0, 1]} width={44} tickFormatter={(v: number) => percent(v, 0)} {...axis} />
            <Tooltip {...tooltip} formatter={(value) => [percent(Number(value)), t("Precision")]} labelFormatter={(value) => t("Recall {value}", { value: percent(Number(value)) })} />
            <Line dataKey="precision" type="stepBefore" stroke="var(--series-fraud)" strokeWidth={2} dot={false} isAnimationActive={false} />
            <ReferenceDot x={point.recall} y={point.precision} r={5} fill="var(--ink)" stroke="var(--surface)" strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

export default function Overview() {
  const model = useModel();
  const summary = useSummary();

  if (model.isPending) return <Loading label={t("Loading model")} />;
  if (model.isError) return <ErrorNote error={model.error} onRetry={() => void model.refetch()} />;

  const card = model.data;
  const test = card.metrics.test;
  const importance = Object.entries(card.importance).sort((a, b) => b[1] - a[1]).slice(0, 10);

  return (
    <>
      <PageHeader title={t("Overview")} subtitle={t("Model {version} · trained {date} · {members}", { version: card.version, date: dateTime(card.created_at), members: card.members.join(" + ") })} />

      <h2 className="mb-3 text-sm font-semibold text-ink-soft uppercase">{t("Live activity")}</h2>
      {summary.isError ? (
        <ErrorNote error={summary.error} onRetry={() => void summary.refetch()} />
      ) : (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label={t("Transactions scored")} value={whole(summary.data?.scored ?? 0)} />
          <Stat label={t("Alerts raised")} value={whole(summary.data?.flagged ?? 0)} />
          <Stat label={t("Value held for review")} value={money(summary.data?.flagged_amount ?? 0)} />
          <Stat label={t("Confirmed frauds")} value={whole(summary.data?.confirmed_fraud ?? 0)} note={t("{count} reviewed", { count: whole(summary.data?.reviewed ?? 0) })} />
        </div>
      )}

      <h2 className="mt-8 mb-3 text-sm font-semibold text-ink-soft uppercase">{t("Quality on unseen, later transactions")}</h2>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="PR-AUC" value={test.pr_auc.toFixed(3)} note={t("95% interval {low}–{high}", { low: `\u2066${test.pr_auc_ci95[0].toFixed(2)}\u2060`, high: `\u2060${test.pr_auc_ci95[1].toFixed(2)}\u2069` })} />
        <Stat label={t("Precision")} value={percent(test.at_threshold.precision)} note={t("of alerts are real fraud")} />
        <Stat label={t("Recall")} value={percent(test.at_threshold.recall)} note={t("of {count} frauds caught", { count: test.frauds })} />
        <Stat label={t("Net saving")} value={money(test.cost_without_model - test.at_threshold.cost)} note={t("from {amount} at risk", { amount: money(test.cost_without_model) })} />
      </div>

      <div className="mt-6 grid items-start gap-4 xl:grid-cols-2">
        <ThresholdExplorer card={card} />
        <div className="space-y-4">
          <PrecisionRecall card={card} />
          <Card title={t("What the model relies on")} hint={t("Mean absolute contribution to the score")}>
            <ul className="space-y-2">
              {importance.map(([feature, value]) => (
                <li key={feature} className="grid grid-cols-[6rem_1fr_3rem] items-center gap-2">
                  <span className="truncate font-mono text-xs">{feature}</span>
                  <Bar share={value / importance[0]![1]} color="var(--series-legit)" />
                  <span className="tabular text-end font-mono text-xs">{value.toFixed(2)}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
