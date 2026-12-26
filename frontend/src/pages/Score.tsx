import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Shuffle } from "lucide-react";
import { type FormEvent, useState } from "react";
import { post } from "../lib/api";
import { useModel, useSamples } from "../lib/queries";
import type { Prediction, Sample, Transaction } from "../lib/types";
import { PredictionDetail } from "../components/Prediction";
import { Badge, Button, Card, Empty, ErrorNote, Field, Loading, PageHeader } from "../components/ui";
import { t } from "../i18n";

export default function Score() {
  const model = useModel();
  const samples = useSamples();
  const queries = useQueryClient();
  const [values, setValues] = useState<Record<string, string>>({});
  const [reference, setReference] = useState("");
  const [truth, setTruth] = useState<Sample["label"] | null>(null);
  const [result, setResult] = useState<Prediction | null>(null);

  const score = useMutation({
    mutationFn: (transaction: Transaction) => post<Prediction>("/predictions", { transaction, reference }),
    onSuccess: (prediction) => {
      setResult(prediction);
      void queries.invalidateQueries({ queryKey: ["summary"] });
      void queries.invalidateQueries({ queryKey: ["history"] });
    },
  });

  if (model.isPending) return <Loading label={t("Loading model")} />;
  if (model.isError) return <ErrorNote error={model.error} onRetry={() => void model.refetch()} />;

  const inputs = model.data.inputs;
  // The form is generated from the model card, so it follows the model's inputs.
  const hidden = Object.keys(inputs).filter((name) => name !== "Time" && name !== "Amount");
  const valueOf = (name: string) => values[name] ?? String(Number(inputs[name]!.median.toFixed(4)));
  const edit = (name: string) => (event: { target: { value: string } }) => {
    setValues({ ...values, [name]: event.target.value });
    setTruth(null);
  };

  function load(label: Sample["label"]) {
    const matching = samples.data?.filter((s) => s.label === label) ?? [];
    const sample = matching[Math.floor(Math.random() * matching.length)];
    if (!sample) return;
    setValues(Object.fromEntries(Object.entries(sample.transaction).map(([k, v]) => [k, String(v)])));
    setTruth(label);
    setResult(null);
    score.reset();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    score.mutate(Object.fromEntries(Object.keys(inputs).map((name) => [name, Number(valueOf(name))])));
  }

  return (
    <>
      <PageHeader title={t("Score a transaction")} subtitle={t("See the decision and the reasons behind it")} />
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card title={t("Transaction")} hint={t("Load a real held-out example, or type values yourself.")}>
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <Button onClick={() => load(0)} disabled={!samples.data?.length}>
              <Shuffle aria-hidden className="size-4" /> {t("Legitimate example")}
            </Button>
            <Button onClick={() => load(1)} disabled={!samples.data?.length}>
              <Shuffle aria-hidden className="size-4" /> {t("Fraud example")}
            </Button>
            {truth !== null && <Badge tone={truth ? "danger" : "ok"}>{truth ? t("Loaded: actually fraud") : t("Loaded: actually legitimate")}</Badge>}
          </div>
          <form onSubmit={submit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t("Amount (EUR)")} type="number" min={0} step="any" required value={valueOf("Amount")} onChange={edit("Amount")} />
              <Field label={t("Time (seconds)")} type="number" min={0} step="any" required hint={t("Since the first transaction")} value={valueOf("Time")} onChange={edit("Time")} />
            </div>
            <Field
              label={t("Reference (optional)")}
              hint={t("Letters, numbers, spaces, dot, dash, underscore")}
              maxLength={64}
              pattern="[A-Za-z0-9 _.\-]*"
              value={reference}
              onChange={(event) => setReference(event.target.value)}
            />
            <details className="rounded-lg border border-line p-3">
              <summary className="text-sm font-medium">{t("Anonymised components ({count})", { count: hidden.length })}</summary>
              <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {hidden.map((name) => (
                  <Field key={name} label={name} type="number" step="any" required value={valueOf(name)} onChange={edit(name)} />
                ))}
              </div>
            </details>
            {score.isError && <ErrorNote error={score.error} />}
            <Button type="submit" variant="primary" busy={score.isPending} className="w-full">
              {t("Score transaction")}
            </Button>
          </form>
        </Card>
        <Card title={t("Decision")}>
          {result ? (
            <PredictionDetail prediction={result} onReviewed={setResult} />
          ) : (
            <Empty title={t("Nothing scored yet")}>{t("Load an example and press “Score transaction”.")}</Empty>
          )}
        </Card>
      </div>
    </>
  );
}
