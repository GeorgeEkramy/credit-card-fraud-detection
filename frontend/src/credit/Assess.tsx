/** One borrower: fill in what you know, see the risk, why, what would help and what lending would be worth. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Contributions } from "../components/Contributions";
import { Badge, Button, Card as Panel, Empty, ErrorNote, Field, Select, Table } from "../components/ui";
import { msg, t } from "../i18n";
import { get, post } from "../lib/api";
import { dateTime, percent, risk } from "../lib/format";
import { advise, type Assessment, type Card, type Feature, KINDS, toText, toValue } from "./model";

const ACTIONS = {
  approve: { tone: "ok", label: msg("Worth lending") },
  review: { tone: "warn", label: msg("Ask a person to decide") },
  decline: { tone: "danger", label: msg("Likely to lose money") },
} as const;

const typicalValues = (card: Card) => Object.fromEntries(card.features.map((f) => [f.name, toText(f, f.typical)]));

/** A choice or number as the reader sees it. Programme names and year counts are not translated. */
function display(feature: Feature, value: number) {
  if (feature.kind === "choice") return t(feature.choices[value] ?? String(value));
  return feature.kind === "percent" ? percent(value, 0) : String(Math.round(value * 100) / 100);
}

export function Assess({ card }: { card: Card }) {
  const queries = useQueryClient();
  const [form, setForm] = useState<Record<string, string>>(() => typicalValues(card));
  const [money, setMoney] = useState({ profit: "10", loss: "60" });
  const score = useMutation({
    mutationFn: () =>
      post<Assessment>(
        `/credit/${card.key}/score`,
        Object.fromEntries(card.features.map((f) => [f.name, f.kind === "choice" ? Number(form[f.name]) : toValue(f, form[f.name]!)])),
      ),
    onSuccess: () => void queries.invalidateQueries({ queryKey: ["credit-history"] }),
  });

  const byName = new Map(card.features.map((f) => [f.name, f]));
  const label = (name: string) => t(byName.get(name)?.label ?? name);
  const result = score.data;
  const advice = result && advise(result.probability, Number(money.profit) || 0, Number(money.loss) || 0);

  function submit(event: FormEvent) {
    event.preventDefault();
    score.mutate();
  }

  return (
    <div className="space-y-4">
      <Panel title={t("About the borrower")} hint={t("It starts with a typical borrower from the data. Leave a number empty if you do not know it.")}>
        <form onSubmit={submit}>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {card.features.map((feature) =>
              feature.kind === "choice" ? (
                <Select key={feature.name} label={t(feature.label)} value={form[feature.name]} onChange={(e) => setForm({ ...form, [feature.name]: e.target.value })}>
                  {feature.choices.map((choice, index) => (
                    <option key={choice} value={index}>
                      {t(choice)}
                    </option>
                  ))}
                </Select>
              ) : (
                <Field
                  key={feature.name}
                  label={t(feature.label)}
                  type="number"
                  inputMode="decimal"
                  step="any"
                  value={form[feature.name]}
                  onChange={(e) => setForm({ ...form, [feature.name]: e.target.value })}
                />
              ),
            )}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button type="submit" variant="primary" busy={score.isPending}>
              {t("Assess")}
            </Button>
            <Button onClick={() => (setForm(typicalValues(card)), score.reset())}>{t("Start again")}</Button>
          </div>
        </form>
      </Panel>

      {score.isError && <ErrorNote error={score.error} />}

      <div aria-live="polite">
        {result && advice && (
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title={t("Estimated risk")}>
              <p className="tabular font-mono text-4xl font-semibold">{risk(result.probability)}</p>
              <p className="mt-1 text-sm text-ink-soft">
                {t(OUTCOMES[card.key]!, { average: percent(card.base_rate) })}
              </p>
              <div className="mt-5">
                <Contributions items={result.reasons} label={label} note={t("Right of the line raises the risk, left lowers it. Longer bars matter more.")} />
              </div>
            </Panel>

            <div className="space-y-4">
              <Panel title={t("Is it worth lending?")} hint={t("Put in your own figures, as a share of the amount lent.")}>
                <div className="grid grid-cols-2 gap-3">
                  <Field label={t("Profit if repaid (%)")} type="number" min="0" step="any" value={money.profit} onChange={(e) => setMoney({ ...money, profit: e.target.value })} />
                  <Field label={t("Loss if not (%)")} type="number" min="0" step="any" value={money.loss} onChange={(e) => setMoney({ ...money, loss: e.target.value })} />
                </div>
                <p className="mt-4">
                  <Badge tone={ACTIONS[advice.action].tone}>{t(ACTIONS[advice.action].label)}</Badge>
                </p>
                <p className="mt-2 text-sm">
                  {t("Expected result for every 100 lent: {value}. It breaks even at a risk of {threshold}.", {
                    value: (Math.round(advice.expected * 100) / 100).toString(),
                    threshold: percent(advice.threshold || 0),
                  })}
                </p>
              </Panel>

              <Panel title={t("What would lower the risk")}>
                {result.suggestions.length ? (
                  <ul className="space-y-2 text-sm">
                    {result.suggestions.map(({ feature, value, probability }) => (
                      <li key={feature} className="flex flex-wrap items-baseline justify-between gap-x-3 rounded-lg border border-line p-3">
                        <span>
                          {label(feature)}: <b>{display(byName.get(feature)!, value)}</b>
                        </span>
                        <span className="tabular font-mono text-ok">
                          <bdi dir="ltr">
                            {risk(result.probability)} → {risk(probability)}
                          </bdi>
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-ink-soft">{t("Nothing the borrower can change would lower the risk by much.")}</p>
                )}
              </Panel>
            </div>
          </div>
        )}
      </div>

      <p className="text-xs text-ink-soft">
        {t("A statistical estimate from public records of other borrowers. It must never be the only reason to refuse anyone.")}
      </p>
      <History />
    </div>
  );
}

const OUTCOMES: Record<string, string> = {
  business: msg("Chance that this loan is written off as a loss. The average in the data is {average}."),
  cardholder: msg("Chance that the next card payment is missed. The average in the data is {average}."),
  company: msg("Chance of bankruptcy within the chosen number of years. The average in the data is {average}."),
};

function History() {
  const history = useQuery({ queryKey: ["credit-history"], queryFn: () => get<Assessment[]>("/credit/history?limit=10") });
  return (
    <Panel title={t("Your recent assessments")}>
      {history.isError ? (
        <ErrorNote error={history.error} onRetry={() => void history.refetch()} />
      ) : !history.data?.length ? (
        <Empty title={t("Nothing assessed yet")} />
      ) : (
        <Table caption={t("Your recent assessments")} head={[t("When"), t("Borrower"), t("Estimated risk")]}>
          {history.data.map((item) => (
            <tr key={item.id}>
              <td>{dateTime(item.at)}</td>
              <td>{t(KINDS.find((kind) => kind.key === item.product)?.label ?? item.product)}</td>
              <td className="font-mono">{risk(item.probability)}</td>
            </tr>
          ))}
        </Table>
      )}
    </Panel>
  );
}
