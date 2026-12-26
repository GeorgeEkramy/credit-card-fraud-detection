/** The real-time guard: decide on a payment as it happens, using what the card did before. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { countryOptions, currencyOptions, typical } from "../lib/countries";
import { dateTime, inCurrency, localNow, percent, risk } from "../lib/format";
import type { GuardAction, GuardDecision, GuardOutcome, GuardPayment, GuardPolicy } from "../lib/types";
import { Contributions } from "../components/Prediction";
import { Badge, Button, Card, Empty, ErrorNote, Field, Loading, PageHeader, Select, Stat, Table } from "../components/ui";

const CATEGORIES = [
  "entertainment", "food_dining", "gas_transport", "grocery_net", "grocery_pos", "health_fitness", "home",
  "kids_pets", "misc_net", "misc_pos", "personal_care", "shopping_net", "shopping_pos", "travel",
];
const categoryName = (code: string) => code.replace(/_net$/, " (online)").replace(/_pos$/, " (in person)").replace("_", " and ");

const REASONS: Record<string, string> = {
  amount: "Amount",
  category: "Kind of purchase",
  hour: "Time of day",
  weekday: "Day of the week",
  history_size: "Earlier payments on this card",
  amount_vs_usual: "Amount against this card's usual",
  amount_z: "How unusual the amount is",
  amount_vs_largest: "Amount against this card's largest",
  amount_vs_category: "Amount against usual for this kind",
  category_share: "How often the card buys this kind",
  merchant_seen: "Merchant used before",
  hours_since_last: "Time since the last payment",
  count_1h: "Payments in the last hour",
  count_24h: "Payments in the last day",
  spend_24h: "Spent in the last day",
  count_7d: "Payments in the last week",
  large_24h: "Large payments in the last day",
};

const TONE = { approve: "ok", review: "warn", block: "danger" } as const;
const VERB: Record<GuardAction, string> = { approve: "Approve", review: "Send to review", block: "Block" };
type Cost = "gross_margin" | "dispute_fee" | "operations_overhead" | "churn_penalty" | "review_cost";
// `dollars` is the usual figure in the United States; other countries get the equivalent in their own money.
const COSTS: { key: Cost; label: string; hint?: string; dollars?: number }[] = [
  { key: "gross_margin", label: "Gross margin", hint: "0.4 means 40% of a sale is profit" },
  { key: "dispute_fee", label: "Dispute fee per chargeback", dollars: 30 },
  { key: "operations_overhead", label: "Staff cost per chargeback", dollars: 50 },
  { key: "churn_penalty", label: "Loss from upsetting a good customer", dollars: 15 },
  { key: "review_cost", label: "Cost of one manual review", dollars: 4 },
];

const HOUR = 3_600_000;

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
  const queries = useQueryClient();
  const policy = useQuery({ queryKey: ["guard-policy"], queryFn: () => get<GuardOutcome>("/guard/policy") });
  const recent = useQuery({ queryKey: ["guard-recent"], queryFn: () => get<GuardDecision[]>("/guard/recent?limit=10") });
  const [form, setForm] = useState({ card_id: "", amount: "", merchant: "", category: "", currency: "" });
  const refresh = () => void queries.invalidateQueries({ queryKey: ["guard-recent"] });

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

  if (policy.isPending) return <Loading label="Loading the guard" />;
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
      <PageHeader title="Live guard" subtitle="Approve, review or block a payment from what the card did before" />
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card title="Payment" hint="Never enter a card number. Use the token your system already has.">
          <Button onClick={() => example.mutate(policy.data.policy)} busy={example.isPending} className="mb-4">
            Make an example card
          </Button>
          {example.isError && <ErrorNote error={example.error} />}
          <form onSubmit={submit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Card token" required maxLength={64} pattern="[A-Za-z0-9_\-]+" autoComplete="off" value={form.card_id} onChange={edit("card_id")} />
              <Field label="Amount" type="number" min="0.01" step="any" required value={form.amount} onChange={edit("amount")} />
              <Select label="Currency" value={chosen} onChange={edit("currency")}>
                {currencyOptions(country).map(({ code, name }) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ))}
              </Select>
              <Field label="Merchant" required maxLength={100} value={form.merchant} onChange={edit("merchant")} />
              <Select label="Kind of purchase" value={form.category} onChange={edit("category")}>
                <option value="">Not known</option>
                {CATEGORIES.map((code) => (
                  <option key={code} value={code}>
                    {categoryName(code)}
                  </option>
                ))}
              </Select>
            </div>
            {decide.isError && <ErrorNote error={decide.error} />}
            <Button type="submit" variant="primary" busy={decide.isPending} className="w-full">
              Decide
            </Button>
          </form>
        </Card>
        <Card title="Decision">
          <div aria-live="polite">
            {result ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="tabular font-mono text-4xl font-semibold">{risk(result.probability)}</span>
                  <Badge tone={TONE[result.action]}>{VERB[result.action]}</Badge>
                </div>
                <p className="text-sm text-ink-soft">
                  Chance of fraud. This card had {result.history_size} earlier payments in the last 60 days.
                </p>
                <div>
                  <h3 className="text-sm font-semibold">Expected cost of each choice</h3>
                  <dl className="mt-2 grid grid-cols-3 gap-2 text-center">
                    {(Object.keys(VERB) as GuardAction[]).map((action) => (
                      <div key={action} className={`rounded-lg border p-2 ${action === result.action ? "border-2 border-brand" : "border-line"}`}>
                        <dt className="text-sm">{VERB[action]}</dt>
                        <dd className="tabular font-mono font-semibold break-words">{inCurrency(result.expected_costs[action], currency)}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
                <Contributions items={result.reasons} label={(feature) => REASONS[feature] ?? feature} />
              </div>
            ) : (
              <Empty title="No decision yet">Make an example card, then press “Decide”.</Empty>
            )}
          </div>
        </Card>
      </div>

      <Card title="Recent decisions" className="mt-4">
        {recent.data?.length ? (
          <Table caption="Recent decisions" head={["When", "Card", "Merchant", "Amount", "Risk", "Decision"]}>
            {recent.data.map((row) => (
              <tr key={row.id}>
                <td className="whitespace-nowrap">{dateTime(row.at)}</td>
                <td className="font-mono whitespace-nowrap">{row.card_id}</td>
                <td>{row.merchant}</td>
                <td className="whitespace-nowrap">{inCurrency(row.amount, row.currency || currency)}</td>
                <td>{risk(row.probability)}</td>
                <td>
                  <Badge tone={TONE[row.action]}>{VERB[row.action]}</Badge>
                </td>
              </tr>
            ))}
          </Table>
        ) : (
          <Empty title="Nothing decided yet" />
        )}
      </Card>

      <CostPolicy saved={policy.data} />
    </>
  );
}

function CostPolicy({ saved }: { saved: GuardOutcome }) {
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
    onSuccess: (data) => queries.setQueryData(["guard-policy"], data),
  });
  const shown = preview.data ?? save.data ?? saved;
  const { outcome } = shown;
  const compact = (value: number) =>
    new Intl.NumberFormat("en-IE", { style: "currency", currency: shown.policy.currency, notation: "compact" }).format(value);

  return (
    <Card title="What a mistake costs" hint="The guard picks whichever choice is expected to cost least." className="mt-4">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          preview.mutate();
        }}
        className="space-y-4"
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Select label="Country of your cardholders" value={country} onChange={(event) => move(event.target.value)}>
            {countryOptions().map(({ code, name }) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </Select>
          <Select label="Currency of these costs" value={String(draft.currency)} onChange={(event) => move(country, event.target.value)}>
            {currencyOptions(country).map(({ code, name }) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </Select>
          {COSTS.map(({ key, label, hint }) => (
            <Field key={key} label={label} hint={hint} type="number" min="0" max={key === "gross_margin" ? 1 : undefined} step="any" required
              value={String(draft[key])} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
          ))}
        </div>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" className="size-5" checked={Boolean(draft.card_issuer)}
            onChange={(event) => setDraft({ ...draft, card_issuer: event.target.checked })} />
          I am the card issuer (a missed fraud costs the whole amount, not only the goods)
        </label>
        {(preview.isError || save.isError) && <ErrorNote error={preview.error ?? save.error} />}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="primary" busy={preview.isPending}>
            Try these costs
          </Button>
          {session?.role === "admin" && (
            <Button busy={save.isPending} onClick={() => save.mutate(undefined, { onSuccess: () => preview.reset() })}>
              Save for everyone
            </Button>
          )}
        </div>
      </form>
      <div role="status" className="mt-4 grid gap-3 min-[26rem]:grid-cols-2 lg:grid-cols-3">
        <Stat label="Total cost with the guard" value={compact(outcome.cost)} />
        <Stat label="Total cost approving everything" value={compact(outcome.cost_approving_everything)} />
        <Stat label="Fraud caught" value={percent(outcome.recall)} />
        <Stat label="Alerts that were fraud" value={percent(outcome.precision)} />
        <Stat label="Sent to review" value={percent(outcome.review_share, 2)} />
        <Stat label="Blocked" value={percent(outcome.block_share, 2)} />
      </div>
      <p className="mt-3 text-sm text-ink-soft">
        Measured on {shown.payments.toLocaleString("en-IE")} simulated payments the model never saw, assuming a reviewer always decides
        correctly. Your own traffic will differ.
      </p>
    </Card>
  );
}
