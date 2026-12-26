/** One decision: how risky, why, and what the analyst concluded. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { post } from "../lib/api";
import { dateTime, money, risk } from "../lib/format";
import type { Prediction, Verdict } from "../lib/types";
import { Contributions } from "./Contributions";
import { Badge, Button, cx, ErrorNote } from "./ui";
import { msg, t } from "../i18n";
import { notify } from "../lib/notify";

export function RiskMeter({ probability, threshold }: { probability: number; threshold: number }) {
  const flagged = probability >= threshold;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className={cx("tabular font-mono text-4xl font-semibold", flagged ? "text-danger" : "text-ok")}>
          {risk(probability)}
        </span>
        <Badge tone={flagged ? "danger" : "ok"}>{flagged ? t("Flagged for review") : t("Passed")}</Badge>
      </div>
      <div
        role="meter"
        dir="ltr" // the fill and the marker are both measured from the left
        aria-label={t("Fraud probability")}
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
      <p className="mt-2 text-xs text-ink-soft">{t("Fraud probability. The marker is the alert threshold ({threshold}).", { threshold: risk(threshold) })}</p>
    </div>
  );
}

export function VerdictBadge({ verdict }: { verdict: Verdict | null }) {
  if (verdict === "confirmed_fraud") return <Badge tone="danger">{t("Confirmed fraud")}</Badge>;
  if (verdict === "false_positive") return <Badge tone="ok">{t("False positive")}</Badge>;
  return <Badge tone="neutral">{t("Not reviewed")}</Badge>;
}

export function PredictionDetail({ prediction, onReviewed }: { prediction: Prediction; onReviewed: (p: Prediction) => void }) {
  const queries = useQueryClient();
  const review = useMutation({
    mutationFn: (verdict: Verdict) => post<Prediction>(`/predictions/${prediction.id}/review`, { verdict }, "PATCH"),
    onSuccess: (updated) => {
      notify({ message: msg("Your verdict was saved.") });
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
          [t("Reference"), prediction.reference || "—"],
          [t("Amount"), money(prediction.amount)],
          [t("Scored"), dateTime(prediction.created_at)],
          [t("By"), prediction.created_by],
          [t("Model"), prediction.model_version],
        ].map(([term, value]) => (
          <div key={term}>
            <dt className="text-xs text-ink-soft">{term}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
        <div>
          <dt className="text-xs text-ink-soft">{t("Verdict")}</dt>
          <dd>
            <VerdictBadge verdict={prediction.verdict} />
          </dd>
        </div>
      </dl>
      <Contributions items={prediction.contributions} />
      <div>
        <h3 className="mb-2 text-sm font-semibold">{t("Your verdict")}</h3>
        <div className="flex flex-wrap gap-2">
          <Button variant="danger" busy={review.isPending && review.variables === "confirmed_fraud"} onClick={() => review.mutate("confirmed_fraud")}>
            {t("Confirm fraud")}
          </Button>
          <Button busy={review.isPending && review.variables === "false_positive"} onClick={() => review.mutate("false_positive")}>
            {t("Mark legitimate")}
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
