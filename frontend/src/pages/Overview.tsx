import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useModel, useSummary } from "../lib/queries";
import { dateTime, money, percent, risk, whole } from "../lib/format";
import type { ModelCard } from "../lib/types";
import { Bar, Card, ErrorNote, Loading, PageHeader, Stat } from "../components/ui";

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
    <Card title="Threshold explorer" hint="What would change if alerts fired earlier or later? Measured on unseen test transactions.">
      <label htmlFor="threshold" className="flex justify-between text-sm font-medium">
        <span>Alert threshold</span>
        <span className="tabular font-mono">{risk(point.threshold)}</span>
      </label>
      <input
        id="threshold"
        type="range"
        min={0}
        max={table.length - 1}
        value={index}
        onChange={(event) => setIndex(Number(event.target.value))}
        aria-valuetext={`Threshold ${risk(point.threshold)}`}
        className="mt-2 h-11 w-full accent-(--brand)"
      />
      <dl aria-live="polite" className="tabular mt-2 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          ["Frauds caught", `${point.tp} of ${point.tp + point.fn}`],
          ["False alarms", whole(point.fp)],
          ["Precision", percent(point.precision)],
          ["Net saving", money(saved)],
        ].map(([term, value]) => (
          <div key={term} className="rounded-lg bg-raised p-3">
            <dt className="text-xs text-ink-soft">{term}</dt>
            <dd className="font-mono text-lg font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <figure className="mt-4">
        <figcaption className="mb-1 text-sm text-ink-soft">
          Cost of missed fraud plus reviews at {money(card.review_cost)} each, by threshold (log scale)
        </figcaption>
        <div className="h-56">
          <ResponsiveContainer>
            <LineChart data={table} margin={{ left: 4, right: 12, top: 8 }}>
              <CartesianGrid stroke="var(--line)" vertical={false} />
              <XAxis dataKey="threshold" type="number" scale="log" domain={["dataMin", "dataMax"]} ticks={[0.001, 0.01, 0.1, 0.99]} tickFormatter={risk} {...axis} />
              <YAxis {...axis} width={56} tickFormatter={(v: number) => `€${Math.round(v / 100) / 10}k`} />
              <Tooltip {...tooltip} formatter={(value) => [money(Number(value)), "Cost"]} labelFormatter={(value) => `Threshold ${risk(Number(value))}`} />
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
    <Card title="Precision and recall" hint={`Area under the curve (PR-AUC): ${card.metrics.test.pr_auc.toFixed(3)}. The dot is the live setting.`}>
      <div className="h-64" role="img" aria-label={`Precision-recall curve. At the live threshold precision is ${percent(point.precision)} and recall ${percent(point.recall)}.`}>
        <ResponsiveContainer>
          <LineChart data={data} margin={{ left: 0, right: 12, top: 8 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="recall" type="number" domain={[0, 1]} tickFormatter={(v: number) => percent(v, 0)} {...axis} />
            <YAxis domain={[0, 1]} width={44} tickFormatter={(v: number) => percent(v, 0)} {...axis} />
            <Tooltip {...tooltip} formatter={(value) => [percent(Number(value)), "Precision"]} labelFormatter={(value) => `Recall ${percent(Number(value))}`} />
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

  if (model.isPending) return <Loading label="Loading model" />;
  if (model.isError) return <ErrorNote error={model.error} onRetry={() => void model.refetch()} />;

  const card = model.data;
  const test = card.metrics.test;
  const importance = Object.entries(card.importance).sort((a, b) => b[1] - a[1]).slice(0, 10);

  return (
    <>
      <PageHeader title="Overview" subtitle={`Model ${card.version} · trained ${dateTime(card.created_at)} · ${card.members.join(" + ")}`} />

      <h2 className="mb-3 text-sm font-semibold text-ink-soft uppercase">Live activity</h2>
      {summary.isError ? (
        <ErrorNote error={summary.error} onRetry={() => void summary.refetch()} />
      ) : (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Transactions scored" value={whole(summary.data?.scored ?? 0)} />
          <Stat label="Alerts raised" value={whole(summary.data?.flagged ?? 0)} />
          <Stat label="Value held for review" value={money(summary.data?.flagged_amount ?? 0)} />
          <Stat label="Confirmed frauds" value={whole(summary.data?.confirmed_fraud ?? 0)} note={`${whole(summary.data?.reviewed ?? 0)} reviewed`} />
        </div>
      )}

      <h2 className="mt-8 mb-3 text-sm font-semibold text-ink-soft uppercase">Quality on unseen, later transactions</h2>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="PR-AUC" value={test.pr_auc.toFixed(3)} note={`95% interval ${test.pr_auc_ci95[0].toFixed(2)}–${test.pr_auc_ci95[1].toFixed(2)}`} />
        <Stat label="Precision" value={percent(test.at_threshold.precision)} note="of alerts are real fraud" />
        <Stat label="Recall" value={percent(test.at_threshold.recall)} note={`of ${test.frauds} frauds caught`} />
        <Stat label="Net saving" value={money(test.cost_without_model - test.at_threshold.cost)} note={`from ${money(test.cost_without_model)} at risk`} />
      </div>

      <div className="mt-6 grid items-start gap-4 xl:grid-cols-2">
        <ThresholdExplorer card={card} />
        <div className="space-y-4">
          <PrecisionRecall card={card} />
          <Card title="What the model relies on" hint="Mean absolute contribution to the score">
            <ul className="space-y-2">
              {importance.map(([feature, value]) => (
                <li key={feature} className="grid grid-cols-[6rem_1fr_3rem] items-center gap-2">
                  <span className="truncate font-mono text-xs">{feature}</span>
                  <Bar share={value / importance[0]![1]} color="var(--series-legit)" />
                  <span className="tabular text-right font-mono text-xs">{value.toFixed(2)}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
