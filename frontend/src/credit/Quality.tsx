/** How far to trust a model: its test scores, whether its percentages come true, and how it treats groups. */
import { Bar, Card as Panel, Stat, Table } from "../components/ui";
import { msg, t } from "../i18n";
import { percent, risk, whole } from "../lib/format";
import type { Card } from "./model";

const GROUPS: Record<string, string> = {
  sex: msg("By sex"),
  age: msg("By age"),
  education: msg("By education"),
  "business age": msg("By age of the business"),
  "legal form": msg("By legal form"),
};

export function Quality({ card }: { card: Card }) {
  const { metrics, calibration, fairness, drift } = card;
  const largest = Math.max(...calibration.flatMap((bin) => [bin.predicted, bin.observed]));
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label={t("Ranking quality (ROC AUC)")} value={metrics.roc_auc.toFixed(3)} note={t("0.5 is guessing, 1 is perfect")} />
        <Stat label={t("Precision and recall (PR AUC)")} value={metrics.pr_auc.toFixed(3)} note={t("Guessing would score {value}", { value: metrics.base_rate.toFixed(3) })} />
        <Stat label={t("Separation (KS)")} value={metrics.ks.toFixed(3)} />
        <Stat label={t("Tested on borrowers")} value={whole(metrics.rows)} />
      </div>
      <p className="text-sm text-ink-soft">{t("Data: {source}. These borrowers were kept out of training.", { source: card.source })}</p>

      <Panel title={t("Do the percentages come true?")} hint={t("Borrowers in ten groups from safest to riskiest: what was predicted against what happened.")}>
        <Table caption={t("Do the percentages come true?")} head={[t("Predicted"), "", t("What happened"), ""]}>
          {calibration.map((bin, index) => (
            <tr key={index}>
              <td className="font-mono">{risk(bin.predicted)}</td>
              <td className="w-1/3">
                <Bar share={bin.predicted / largest} color="var(--series-legit)" />
              </td>
              <td className="font-mono">{risk(bin.observed)}</td>
              <td className="w-1/3">
                <Bar share={bin.observed / largest} color="var(--series-fraud)" />
              </td>
            </tr>
          ))}
        </Table>
      </Panel>

      {Object.entries(fairness).map(([name, rows]) => (
        <Panel
          key={name}
          title={t(GROUPS[name] ?? name)}
          // Personal traits are kept out of the model; facts about a business are not.
          hint={
            card.key === "cardholder"
              ? t("Sex, age and education are not inputs to the model, yet results can differ. Approved means a risk below the average.")
              : t("These facts are inputs to the model, so compare what was predicted with what happened. Approved means a risk below the average.")
          }
        >
          <Table caption={t(GROUPS[name] ?? name)} head={[t("Group"), t("Borrowers"), t("Predicted"), t("What happened"), t("Approved"), t("Wrongly refused")]}>
            {rows.map((row) => (
              <tr key={row.group}>
                <td>{t(row.group)}</td>
                <td>{whole(row.rows)}</td>
                <td className="font-mono">{percent(row.mean_probability)}</td>
                <td className="font-mono">{percent(row.default_rate)}</td>
                <td className="font-mono">{percent(row.approval_rate)}</td>
                <td className="font-mono">{percent(row.false_decline_rate)}</td>
              </tr>
            ))}
          </Table>
        </Panel>
      ))}

      {drift.length > 0 && (
        <Panel title={t("Does it hold up over the years?")} hint={t("The model learned from the earlier years. A large shift value means borrowers changed.")}>
          <Table caption={t("Does it hold up over the years?")} head={[t("Year"), t("Borrowers"), t("Predicted"), t("What happened"), t("Shift (PSI)"), "ROC AUC"]}>
            {drift.map((year) => (
              <tr key={year.period}>
                <td>{year.period}</td>
                <td>{whole(year.rows)}</td>
                <td className="font-mono">{percent(year.mean_probability)}</td>
                <td className="font-mono">{percent(year.default_rate)}</td>
                <td className="font-mono">{year.psi.toFixed(3)}</td>
                <td className="font-mono">{year.roc_auc.toFixed(3)}</td>
              </tr>
            ))}
          </Table>
        </Panel>
      )}
    </div>
  );
}
