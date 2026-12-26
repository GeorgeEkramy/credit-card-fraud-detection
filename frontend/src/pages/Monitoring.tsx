import { RefreshCw } from "lucide-react";
import { useDrift, useModel } from "../lib/queries";
import { whole } from "../lib/format";
import { Badge, Bar, Button, Card, Empty, ErrorNote, Loading, PageHeader, Table } from "../components/ui";
import { msg, t } from "../i18n";

const TONE = { stable: "ok", watch: "warn", shifted: "danger" } as const;
const STATUS = { stable: msg("stable"), watch: msg("watch"), shifted: msg("shifted") };

export default function Monitoring() {
  const drift = useDrift();
  const model = useModel();

  return (
    <>
      <PageHeader
        title={t("Monitoring")}
        subtitle={t("Is today's traffic still like the data the model learned from?")}
        actions={
          <Button busy={drift.isFetching} onClick={() => void drift.refetch()}>
            <RefreshCw aria-hidden className="size-4" /> {t("Refresh")}
          </Button>
        }
      />
      <div className="space-y-4">
        <Card title={t("Data drift")} hint={t("Population Stability Index (PSI) per input: below 0.10 is stable, above 0.25 means the input has shifted.")}>
          {drift.isPending ? (
            <Loading />
          ) : drift.isError ? (
            <ErrorNote error={drift.error} onRetry={() => void drift.refetch()} />
          ) : drift.data.features.length === 0 ? (
            <Empty title={t("Not enough traffic yet")}>
              {t("{sample} transactions scored; drift needs at least {required}.", { sample: whole(drift.data.sample), required: whole(drift.data.required) })}
            </Empty>
          ) : (
            <>
              <p className="mb-2 text-sm text-ink-soft">{t("Based on the last {sample} transactions.", { sample: whole(drift.data.sample) })}</p>
              <Table caption={t("Drift by input")} head={[t("Input"), "PSI", "", t("Status")]}>
                {drift.data.features.map((f) => (
                  <tr key={f.feature}>
                    <td className="font-mono text-xs">{f.feature}</td>
                    <td className="font-mono">{f.psi.toFixed(3)}</td>
                    <td className="w-1/2">
                      <Bar share={f.psi / 0.5} color={f.status === "stable" ? "var(--series-legit)" : "var(--series-fraud)"} />
                    </td>
                    <td>
                      <Badge tone={TONE[f.status]}>{t(STATUS[f.status])}</Badge>
                    </td>
                  </tr>
                ))}
              </Table>
            </>
          )}
        </Card>
        <Card title={t("Model selection")} hint={t("Every family tried, ranked by cross-validation (CV) on past data. PR-AUC is the area under the precision-recall curve: higher is better. The test column did not influence the choice.")}>
          {model.isPending ? (
            <Loading />
          ) : model.isError ? (
            <ErrorNote error={model.error} onRetry={() => void model.refetch()} />
          ) : (
            <Table caption={t("Model leaderboard")} head={[t("Model"), "CV PR-AUC", t("Spread"), "Test PR-AUC", t("Deployed")]}>
              {model.data.metrics.leaderboard.map((row) => (
                <tr key={row.model}>
                  <td className="font-mono text-xs">{row.model}</td>
                  <td className="font-mono">{row.cv_pr_auc.toFixed(4)}</td>
                  <td className="font-mono text-ink-soft">±{row.cv_std.toFixed(3)}</td>
                  <td className="font-mono">{row.test_pr_auc.toFixed(4)}</td>
                  <td>
                    {model.data.members.includes(row.model) ? (
                      <Badge tone="ok">{t("In production")}</Badge>
                    ) : (
                      <Badge tone="neutral">{row.servable ? t("Candidate") : t("Benchmark")}</Badge>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>
    </>
  );
}
