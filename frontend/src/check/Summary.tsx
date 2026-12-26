import { Bar, Card, Table } from "../components/ui";
import { locale, msg, t } from "../i18n";
import { money } from "./money";
import type { Entry } from "./parse";
import { byMerchant, byMonth, largest, recurring, type Rhythm, type Total } from "./totals";

const EVERY: Record<Rhythm, string> = { week: msg("Every week"), month: msg("Every month"), year: msg("Every year") };

function Bars({ title, totals, name }: { title: string; totals: Total[]; name: (total: Total) => string }) {
  const most = Math.max(...totals.map((x) => x.amount));
  return (
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      <ul className="mt-2 space-y-2">
        {totals.map((total, i) => (
          <li key={i} className="text-sm">
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 break-words">{name(total)}</span>
              <span className="tabular font-mono whitespace-nowrap">{money(total.amount)}</span>
            </div>
            <Bar share={total.amount / most} color="var(--color-brand)" />
          </li>
        ))}
      </ul>
    </div>
  );
}

const month = ({ label }: Total) => new Date(`${label}-01T00:00:00Z`).toLocaleDateString(locale(), { month: "long", year: "numeric", timeZone: "UTC" });

export function Summary({ payments }: { payments: Entry[] }) {
  const repeating = recurring(payments);
  const yearly = repeating.reduce((sum, r) => sum + r.yearly, 0);
  return (
    <>
      {repeating.length > 0 && (
        <Card title={t("Payments that repeat")} hint={t("About {amount} a year. Cancel what you no longer use.", { amount: money(yearly) })}>
          <Table caption={t("Payments that repeat")} head={[t("Merchant"), t("How often"), t("Amount"), t("A year")]}>
            {repeating.map((r) => (
              <tr key={r.merchant}>
                <td className="min-w-32 break-words">{r.merchant}</td>
                <td>{t(EVERY[r.every])}</td>
                <td className="font-mono whitespace-nowrap">{money(r.amount)}</td>
                <td className="font-mono whitespace-nowrap">{money(r.yearly)}</td>
              </tr>
            ))}
          </Table>
        </Card>
      )}
      <Card title={t("Where your money went")}>
        <div className="grid gap-6 sm:grid-cols-2">
          <Bars title={t("By merchant")} totals={byMerchant(payments)} name={(x) => x.label || t("Everything else")} />
          <Bars title={t("By month")} totals={byMonth(payments)} name={month} />
          {/* shown, not flagged: a big payment is not by itself a sign of fraud */}
          <Bars title={t("Largest single payments")} totals={largest(payments)} name={(x) => x.label} />
        </div>
      </Card>
    </>
  );
}
