/** One decision: how risky, why, and what the analyst concluded. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { post } from "../lib/api";
import { dateTime, money, risk } from "../lib/format";
import type { Contribution, Prediction, Verdict } from "../lib/types";
import { Badge, Button, cx, ErrorNote } from "./ui";

export function RiskMeter({ probability, threshold }: { probability: number; threshold: number }) {
  const flagged = probability >= threshold;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className={cx("tabular font-mono text-4xl font-semibold", flagged ? "text-danger" : "text-ok")}>
          {risk(probability)}
        </span>
        <Badge tone={flagged ? "danger" : "ok"}>{flagged ? "Flagged for review" : "Passed"}</Badge>
      </div>
      <div
        role="meter"
        aria-label="Fraud probability"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(probability * 100)}
        className="relative mt-3 h-3 rounded-full bg-raised"
      >
        <div
          className="h-3 rounded-full"
          style={{ width: `${Math.max(probability * 100, 1)}%`, background: `var(${flagged ? "--series-fraud" : "--series-legit"})` }}
        />
        <div className="absolute -top-1 h-5 w-0.5 bg-ink" style={{ left: `${threshold * 100}%` }} />
      </div>
      <p className="mt-2 text-xs text-ink-soft">Fraud probability. The marker is the alert threshold ({risk(threshold)}).</p>
    </div>
  );
}

export function Contributions({ items, label }: { items: Contribution[]; label?: (feature: string) => string }) {
  if (items.length === 0)
    return <p className="text-sm text-ink-soft">In a batch, reasons are worked out for flagged transactions only.</p>;
  const largest = Math.max(...items.map((item) => Math.abs(item.value)), 1e-9);
  return (
    <div>
      <h3 className="text-sm font-semibold">Why this score</h3>
      <p className="mb-3 text-xs text-ink-soft">
        Right of the line pushes towards fraud, left towards legitimate. Longer bars matter more. Values are in log-odds,
        the model's internal score.
      </p>
      <ul className="space-y-1.5">
        {items.map(({ feature, value }) => (
          <li key={feature} className={cx("grid items-center gap-2 text-sm", label ? "grid-cols-[minmax(0,1fr)_5rem_3.5rem] sm:grid-cols-[minmax(7rem,14rem)_1fr_3.5rem]" : "grid-cols-[6rem_1fr_3.5rem]")}>
            <span className={label ? "text-xs" : "truncate font-mono text-xs"}>{label ? label(feature) : feature}</span>
            <span aria-hidden className="relative block h-3">
              <span className="absolute inset-y-0 left-1/2 w-px bg-line" />
              <span
                className="absolute inset-y-0.5 rounded-sm"
                style={{
                  width: `${(Math.abs(value) / largest) * 50}%`,
                  left: value >= 0 ? "50%" : undefined,
                  right: value < 0 ? "50%" : undefined,
                  background: `var(${value >= 0 ? "--series-fraud" : "--series-legit"})`,
                }}
              />
            </span>
            <span className="tabular text-right font-mono text-xs">
              {value >= 0 ? "+" : ""}
              {value.toFixed(2)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function VerdictBadge({ verdict }: { verdict: Verdict | null }) {
  if (verdict === "confirmed_fraud") return <Badge tone="danger">Confirmed fraud</Badge>;
  if (verdict === "false_positive") return <Badge tone="ok">False positive</Badge>;
  return <Badge tone="neutral">Not reviewed</Badge>;
}

export function PredictionDetail({ prediction, onReviewed }: { prediction: Prediction; onReviewed: (p: Prediction) => void }) {
  const queries = useQueryClient();
  const review = useMutation({
    mutationFn: (verdict: Verdict) => post<Prediction>(`/predictions/${prediction.id}/review`, { verdict }, "PATCH"),
    onSuccess: (updated) => {
      onReviewed(updated);
      void queries.invalidateQueries({ queryKey: ["history"] });
      void queries.invalidateQueries({ queryKey: ["summary"] });
    },
  });

  return (
    <div className="space-y-5">
      <RiskMeter probability={prediction.probability} threshold={prediction.threshold} />
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        {[
          ["Reference", prediction.reference || "—"],
          ["Amount", money(prediction.amount)],
          ["Scored", dateTime(prediction.created_at)],
          ["By", prediction.created_by],
          ["Model", prediction.model_version],
        ].map(([term, value]) => (
          <div key={term}>
            <dt className="text-xs text-ink-soft">{term}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
        <div>
          <dt className="text-xs text-ink-soft">Verdict</dt>
          <dd>
            <VerdictBadge verdict={prediction.verdict} />
          </dd>
        </div>
      </dl>
      <Contributions items={prediction.contributions} />
      <div>
        <h3 className="mb-2 text-sm font-semibold">Your verdict</h3>
        <div className="flex flex-wrap gap-2">
          <Button variant="danger" busy={review.isPending && review.variables === "confirmed_fraud"} onClick={() => review.mutate("confirmed_fraud")}>
            Confirm fraud
          </Button>
          <Button busy={review.isPending && review.variables === "false_positive"} onClick={() => review.mutate("false_positive")}>
            Mark legitimate
          </Button>
        </div>
        {review.isError && (
          <div className="mt-2">
            <ErrorNote error={review.error} />
          </div>
        )}
      </div>
    </div>
  );
}
