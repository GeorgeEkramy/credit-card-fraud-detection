import { Download } from "lucide-react";
/** The real-time guard: decide on a payment as it happens, using what the card did before. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { download, get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { countryOptions, currencyOptions, typical } from "../lib/countries";
import { compactMoney, dateTime, inCurrency, localNow, percent, risk, whole } from "../lib/format";
import type { GuardAction, GuardDecision, GuardOutcome, GuardPayment, GuardPolicy, Verdict } from "../lib/types";
import { Contributions } from "../components/Contributions";
import { VerdictBadge } from "../components/Prediction";
import { Badge, Button, Card, Empty, ErrorNote, Field, Loading, PageHeader, Select, Stat, Table } from "../components/ui";
import { locale, msg, t, useLanguage } from "../i18n";
import { notify } from "../lib/notify";

const CATEGORY_NAMES: Record<string, string> = {
  entertainment: msg("Entertainment"),
  food_dining: msg("Food and dining"),
  gas_transport: msg("Fuel and transport"),
  grocery_net: msg("Groceries (online)"),
  grocery_pos: msg("Groceries (in person)"),
  health_fitness: msg("Health and fitness"),
  home: msg("Home"),
  kids_pets: msg("Children and pets"),
  misc_net: msg("Other (online)"),
  misc_pos: msg("Other (in person)"),
  personal_care: msg("Personal care"),
  shopping_net: msg("Shopping (online)"),
  shopping_pos: msg("Shopping (in person)"),
  travel: msg("Travel"),
};

const REASONS: Record<string, string> = {
  amount: msg("Amount"),
  category: msg("Kind of purchase"),
  hour: msg("Time of day"),
  weekday: msg("Day of the week"),
  history_size: msg("Earlier payments on this card"),
  amount_vs_usual: msg("Amount against this card's usual"),
  amount_z: msg("How unusual the amount is"),
  amount_vs_largest: msg("Amount against this card's largest"),
  amount_vs_category: msg("Amount against usual for this kind"),
  category_share: msg("How often the card buys this kind"),
  merchant_seen: msg("Merchant used before"),
  hours_since_last: msg("Time since the last payment"),
  count_1h: msg("Payments in the last hour"),
  count_24h: msg("Payments in the last day"),
  spend_24h: msg("Spent in the last day"),
  count_7d: msg("Payments in the last week"),
  large_24h: msg("Large payments in the last day"),
};

const TONE = { approve: "ok", review: "warn", block: "danger" } as const;
const VERB: Record<GuardAction, string> = { approve: msg("Approve"), review: msg("Send to review"), block: msg("Block") };
type Cost = "gross_margin" | "dispute_fee" | "operations_overhead" | "churn_penalty" | "review_cost";
// `dollars` is the usual figure in the United States; other countries get the equivalent in their own money.
const COSTS: { key: Cost; label: string; hint?: string; dollars?: number }[] = [
  { key: "gross_margin", label: msg("Gross margin"), hint: msg("0.4 means 40% of a sale is profit") },
  { key: "dispute_fee", label: msg("Dispute fee per chargeback"), dollars: 30 },
  { key: "operations_overhead", label: msg("Staff cost per chargeback"), dollars: 50 },
  { key: "churn_penalty", label: msg("Loss from upsetting a good customer"), dollars: 15 },
  { key: "review_cost", label: msg("Cost of one manual review"), dollars: 4 },
];

const HOUR = 3_600_000;

type Tally = Record<GuardAction | Verdict, number>;

/** A token for a made-up card with three weeks of ordinary shopping and two large online orders just now. */
async function exampleCard({ country, currency }: GuardPolicy): Promise<string> {
  const card = `demo-${crypto.randomUUID().slice(0, 8)}`;
  const ago = (hours: number) => new Date(Date.now() - hours * HOUR).toISOString();
  const history: [number, number, string, string][] = [
    [500, 42.1, "Corner Market", "grocery_pos"], [430, 18.5, "Bean Cafe", "food_dining"],
    [360, 55, "Fuel Stop", "gas_transport"], [288, 39.9, "Corner Market", "grocery_pos"],
    [210, 24, "Bean Cafe", "food_dining"], [120, 47.3, "Corner Market", "grocery_pos"],
    [0.7, 640, "Gadget Depot", "shopping_net"], [0.3, 712, "Gift Card Hub", "misc_net"],
  ];
  for (const [hours, value, merchant, category] of history) {
    const amount = typical(value, country, currency);
    await post<GuardDecision>("/guard/score", { card_id: card, amount, currency, merchant, category, at: ago(hours) });
  }
  return card;
}

export default function Guard() {
  const language = useLanguage();
  const queries = useQueryClient();
  const policy = useQuery({ queryKey: ["guard-policy"], queryFn: () => get<GuardOutcome>("/guard/policy") });
  const recent = useQuery({ queryKey: ["guard-recent"], queryFn: () => get<GuardDecision[]>("/guard/recent?limit=10") });
  const tally = useQuery({ queryKey: ["guard-summary"], queryFn: () => get<Tally>("/guard/summary") });
  const [form, setForm] = useState({ card_id: "", amount: "", merchant: "", category: "", currency: "" });
  const refresh = () => {
    void queries.invalidateQueries({ queryKey: ["guard-recent"] });
    void queries.invalidateQueries({ queryKey: ["guard-summary"] });
  };
  const review = useMutation({
    mutationFn: ({ id, verdict }: { id: number; verdict: Verdict }) => post<GuardDecision>(`/guard/${id}/review`, { verdict }, "PATCH"),
    onSuccess: () => {
      notify({ message: msg("Your verdict was saved.") });
      refresh();
    },
  });
  const exportCsv = useMutation({ mutationFn: () => download("/guard/export.csv", "guard-decisions.csv") });

  const decide = useMutation({
    mutationFn: (payment: GuardPayment) => post<GuardDecision>("/guard/score", payment),
    onSuccess: refresh,
  });
  const example = useMutation({
    mutationFn: exampleCard,
    onSuccess: (card, { country, currency }) => {
      const amount = String(typical(890, country, currency));
      setForm({ card_id: card, amount, merchant: "Online Electronics", category: "shopping_net", currency });
      decide.reset();
      refresh();
    },
  });

  if (policy.isPending) return <Loading label={t("Loading the guard")} />;
  if (policy.isError) return <ErrorNote error={policy.error} onRetry={() => void policy.refetch()} />;

  const edit = (name: keyof typeof form) => (event: { target: { value: string } }) =>
    setForm({ ...form, [name]: event.target.value });
  function submit(event: FormEvent) {
    event.preventDefault();
    decide.mutate({ ...form, currency: chosen, amount: Number(form.amount), at: localNow() });
  }
  const result = decide.data;
  const { country, currency } = policy.data.policy; // the costs, and payments by default, are in this money
  const chosen = form.currency || currency;

  return (
    <>
      <PageHeader title={t("Live guard")} subtitle={t("Approve, review or block a payment from what the card did before")} />
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card title={t("Payment")} hint={t("Never enter a card number. Use the token your system already has.")}>
          <Button onClick={() => example.mutate(policy.data.policy)} busy={example.isPending} className="mb-4">
            {t("Make an example card")}
          </Button>
          {example.isError && <ErrorNote error={example.error} />}
          <form onSubmit={submit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t("Card token")} required maxLength={64} pattern="[A-Za-z0-9_\-]+" autoComplete="off" value={form.card_id} onChange={edit("card_id")} />
              <Field label={t("Amount")} type="number" min="0.01" step="any" required value={form.amount} onChange={edit("amount")} />
              <Select label={t("Currency")} value={chosen} onChange={edit("currency")}>
                {currencyOptions(country, language).map(({ code, name }) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ))}
              </Select>
              <Field label={t("Merchant")} required maxLength={100} value={form.merchant} onChange={edit("merchant")} />
              <Select label={t("Kind of purchase")} value={form.category} onChange={edit("category")}>
                <option value="">{t("Not known")}</option>
                {Object.entries(CATEGORY_NAMES).map(([code, name]) => (
                  <option key={code} value={code}>
                    {t(name)}
                  </option>
                ))}
              </Select>
            </div>
            {decide.isError && <ErrorNote error={decide.error} />}
            <Button type="submit" variant="primary" busy={decide.isPending} className="w-full">
              {t("Decide")}
            </Button>
          </form>
        </Card>
        <Card title={t("Decision")}>
          <div aria-live="polite">
            {result ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="tabular font-mono text-4xl font-semibold">{risk(result.probability)}</span>
                  <Badge tone={TONE[result.action]}>{t(VERB[result.action])}</Badge>
                </div>
                <p className="text-sm text-ink-soft">
                  {t("Chance of fraud. Earlier payments on this card in the last 60 days: {count}.", { count: result.history_size })}
                </p>
                <div className="@container">
                  <h3 className="text-sm font-semibold">{t("Expected cost of each choice")}</h3>
                  <dl className="mt-2 grid gap-2 text-center @sm:grid-cols-3">
                    {(Object.keys(VERB) as GuardAction[]).map((action) => (
                      <div key={action} className={`flex flex-wrap items-center justify-between gap-x-2 rounded-lg border p-2 @sm:block ${action === result.action ? "border-2 border-brand" : "border-line"}`}>
                        <dt className="text-sm">{t(VERB[action])}</dt>
                        <dd className="tabular font-mono font-semibold wrap-anywhere">{inCurrency(result.expected_costs[action], currency)}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
                <Contributions items={result.reasons} label={(feature) => t(REASONS[feature] ?? feature)} />
              </div>
            ) : (
              <Empty title={t("No decision yet")}>{t("Make an example card, then press “Decide”.")}</Empty>
            )}
          </div>
        </Card>
      </div>

      {tally.data && <Summary tally={tally.data} />}

      <Card title={t("Recent decisions")} hint={t("Say what a held or blocked payment turned out to be: the next model can learn from it.")} className="mt-4">
        {Boolean(recent.data?.length) && (
          <Button className="mb-3" busy={exportCsv.isPending} onClick={() => exportCsv.mutate()}>
            <Download aria-hidden className="size-4" /> {t("Export CSV")}
          </Button>
        )}
        {(exportCsv.error ?? review.error) && <ErrorNote error={exportCsv.error ?? review.error} />}
        {recent.data?.length ? (
          <Table caption={t("Recent decisions")} head={[t("When"), t("Card"), t("Merchant"), t("Amount"), t("Risk"), t("Decision"), t("Verdict")]}>
            {recent.data.map((row) => (
              <tr key={row.id}>
                <td className="whitespace-nowrap">{dateTime(row.at)}</td>
                <td className="font-mono whitespace-nowrap">{row.card_id}</td>
                <td>{row.merchant}</td>
                <td className="whitespace-nowrap">{inCurrency(row.amount, row.currency || currency)}</td>
                <td>{risk(row.probability)}</td>
                <td>
                  <Badge tone={TONE[row.action]}>{t(VERB[row.action])}</Badge>
                </td>
                <td>
                  {row.verdict ? (
                    <VerdictBadge verdict={row.verdict} />
                  ) : row.action === "approve" ? (
                    "—"
                  ) : (
                    <span className="flex gap-2">
                      <Button variant="danger" className="whitespace-nowrap" onClick={() => review.mutate({ id: row.id, verdict: "confirmed_fraud" })}>
                        {t("Confirm fraud")}
                      </Button>
                      <Button className="whitespace-nowrap" onClick={() => review.mutate({ id: row.id, verdict: "false_positive" })}>
                        {t("Mark legitimate")}
                      </Button>
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </Table>
        ) : (
          <Empty title={t("Nothing decided yet")} />
        )}
      </Card>

      <CostPolicy saved={policy.data} />
    </>
  );
}

/** Everything decided so far, and how often a flag turned out to be right. */
function Summary({ tally }: { tally: Tally }) {
  const total = tally.approve + tally.review + tally.block;
  const judged = tally.confirmed_fraud + tally.false_positive;
  if (!total) return null;
  return (
    <section aria-label={t("Summary of decisions")} className="mt-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat label={t("Approve")} value={whole(tally.approve)} />
        <Stat label={t("Send to review")} value={whole(tally.review)} />
        <Stat label={t("Block")} value={whole(tally.block)} />
        <Stat label={t("Found to be fraud")} value={whole(tally.confirmed_fraud)} />
        <Stat label={t("False alarms")} value={whole(tally.false_positive)} />
      </div>
      {judged > 0 && <p className="mt-2 text-sm text-ink-soft">{t("Of the payments you judged, {share} were fraud.", { share: percent(tally.confirmed_fraud / judged, 0) })}</p>}
    </section>
  );
}

function CostPolicy({ saved }: { saved: GuardOutcome }) {
  const language = useLanguage();
  const { session } = useAuth();
  const queries = useQueryClient();
  const [draft, setDraft] = useState(() => ({
    ...Object.fromEntries(COSTS.map(({ key }) => [key, String(saved.policy[key])])),
    card_issuer: saved.policy.card_issuer,
    country: saved.policy.country,
    currency: saved.policy.currency,
  }) as Record<string, string | boolean>);
  const body = () =>
    ({
      ...Object.fromEntries(COSTS.map(({ key }) => [key, Number(draft[key])])),
      card_issuer: draft.card_issuer,
      country: draft.country,
      currency: draft.currency,
    }) as unknown as GuardPolicy;
  const country = String(draft.country);

  /** Another country or currency: offer its typical costs instead of keeping figures from other money. */
  function move(country: string, currency = currencyOptions(country)[0]!.code) {
    const costs = COSTS.flatMap(({ key, dollars }) => (dollars ? [[key, String(typical(dollars, country, currency))]] : []));
    setDraft({ ...draft, ...Object.fromEntries(costs), country, currency });
  }

  const preview = useMutation({ mutationFn: () => post<GuardOutcome>("/guard/policy/preview", body()) });
  const save = useMutation({
    mutationFn: () => post<GuardOutcome>("/guard/policy", body(), "PATCH"),
    onSuccess: (data) => {
      queries.setQueryData(["guard-policy"], data);
      notify({ message: msg("The costs were saved for everyone.") });
    },
  });
  const shown = preview.data ?? save.data ?? saved;
  const { outcome } = shown;
  const compact = (value: number) => compactMoney(value, shown.policy.currency);

  return (
    <Card title={t("What a mistake costs")} hint={t("The guard picks whichever choice is expected to cost least.")} className="mt-4">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          preview.mutate();
        }}
        className="space-y-4"
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Select label={t("Country of your cardholders")} value={country} onChange={(event) => move(event.target.value)}>
            {countryOptions(language).map(({ code, name }) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </Select>
          <Select label={t("Currency of these costs")} value={String(draft.currency)} onChange={(event) => move(country, event.target.value)}>
            {currencyOptions(country, language).map(({ code, name }) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </Select>
          {COSTS.map(({ key, label, hint }) => (
            <Field key={key} label={t(label)} hint={hint && t(hint)} type="number" min="0" max={key === "gross_margin" ? 1 : undefined} step="any" required
              value={String(draft[key])} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
          ))}
        </div>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" className="size-5" checked={Boolean(draft.card_issuer)}
            onChange={(event) => setDraft({ ...draft, card_issuer: event.target.checked })} />
          {t("I am the card issuer (a missed fraud costs the whole amount, not only the goods)")}
        </label>
        {(preview.isError || save.isError) && <ErrorNote error={preview.error ?? save.error} />}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="primary" busy={preview.isPending}>
            {t("Try these costs")}
          </Button>
          {session?.role === "admin" && (
            <Button busy={save.isPending} onClick={() => save.mutate(undefined, { onSuccess: () => preview.reset() })}>
              {t("Save for everyone")}
            </Button>
          )}
        </div>
      </form>
      <div role="status" className="mt-4 grid gap-3 min-[26rem]:grid-cols-2 lg:grid-cols-3">
        <Stat label={t("Total cost with the guard")} value={compact(outcome.cost)} />
        <Stat label={t("Total cost approving everything")} value={compact(outcome.cost_approving_everything)} />
        <Stat label={t("Fraud caught")} value={percent(outcome.recall)} />
        <Stat label={t("Alerts that were fraud")} value={percent(outcome.precision)} />
        <Stat label={t("Sent to review")} value={percent(outcome.review_share, 2)} />
        <Stat label={t("Blocked")} value={percent(outcome.block_share, 2)} />
      </div>
      <p className="mt-3 text-sm text-ink-soft">
        {t("Measured on {count} simulated payments the model never saw, assuming a reviewer always decides correctly. Your own traffic will differ.", { count: shown.payments.toLocaleString(locale()) })}
      </p>
    </Card>
  );
}
