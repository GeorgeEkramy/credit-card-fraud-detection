import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { Download, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { download, get } from "../lib/api";
import { dateTime, money, risk, whole } from "../lib/format";
import type { Prediction, PredictionPage } from "../lib/types";
import { PredictionDetail, VerdictBadge } from "../components/Prediction";
import { Badge, Button, Card, cx, Empty, ErrorNote, Loading, PageHeader, Table } from "../components/ui";
import { msg, t } from "../i18n";
import { notify } from "../lib/notify";

const SIZE = 25;
const FILTERS = [
  { value: "", label: msg("All") },
  { value: "true", label: msg("Flagged") },
  { value: "false", label: msg("Passed") },
];

function DetailDialog({ prediction, onClose, onChange }: { prediction: Prediction; onClose: () => void; onChange: (p: Prediction) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  // The native dialog traps focus, closes on Escape and returns focus afterwards.
  useEffect(() => dialog.current?.showModal(), []);
  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="detail-title"
      className="m-auto max-h-[90dvh] w-[min(34rem,calc(100vw-2rem))] rounded-2xl border border-line bg-surface p-5 text-ink"
    >
      <div className="mb-4 flex items-center justify-between">
        <h2 id="detail-title" className="text-lg font-semibold">
          {t("Transaction #{id}", { id: prediction.id })}
        </h2>
        <Button aria-label={t("Close")} className="min-w-11 px-0" onClick={() => dialog.current?.close()}>
          <X aria-hidden className="size-4" />
        </Button>
      </div>
      <PredictionDetail prediction={prediction} onReviewed={onChange} />
    </dialog>
  );
}

export default function History() {
  const [params, setParams] = useSearchParams(); // filters survive reload and Back
  const flagged = params.get("flagged") ?? "";
  const page = Math.max(Number(params.get("page")) || 1, 1);
  const [selected, setSelected] = useState<Prediction | null>(null);
  const filter = flagged ? `&flagged=${flagged}` : "";
  const history = useQuery({
    queryKey: ["history", flagged, page],
    queryFn: () => get<PredictionPage>(`/predictions?page=${page}&size=${SIZE}${filter}`),
    placeholderData: keepPreviousData,
  });
  const exportCsv = useMutation({
    mutationFn: () => download(`/predictions/export.csv?${filter.slice(1)}`, "predictions.csv"),
    onSuccess: () => notify({ message: msg("The CSV file was downloaded.") }),
  });
  const pages = Math.max(Math.ceil((history.data?.total ?? 0) / SIZE), 1);

  return (
    <>
      <PageHeader
        title={t("History")}
        subtitle={t("Every scored transaction and its review")}
        actions={
          <Button busy={exportCsv.isPending} onClick={() => exportCsv.mutate()}>
            <Download aria-hidden className="size-4" /> {t("Export CSV")}
          </Button>
        }
      />
      {exportCsv.isError && <ErrorNote error={exportCsv.error} />}
      <div role="group" aria-label={t("Filter by decision")} className="mb-3 flex gap-1">
        {FILTERS.map(({ value, label }) => (
          <Button
            key={label}
            aria-pressed={flagged === value}
            className={cx(flagged === value && "border-brand! text-brand")}
            onClick={() => setParams(value ? { flagged: value } : {})}
          >
            {t(label)}
          </Button>
        ))}
      </div>
      <Card>
        {history.isPending ? (
          <Loading />
        ) : history.isError ? (
          <ErrorNote error={history.error} onRetry={() => void history.refetch()} />
        ) : history.data.items.length === 0 ? (
          <Empty title={t("No transactions here")}>{t("Score one from the Score or Batch page.")}</Empty>
        ) : (
          <>
            {/* Phones keep what an analyst acts on: amount, risk, decision, open. */}
            <Table
              caption={t("Scored transactions")}
              head={["#", t("Time"), t("Reference"), t("Amount"), t("Probability"), t("Decision"), t("Verdict"), ""]}
              className="max-sm:[&_tr>*]:px-1.5 max-sm:[&_tr>*:nth-child(-n+3)]:hidden max-sm:[&_tr>*:nth-child(7)]:hidden"
            >
              {history.data.items.map((p) => (
                <tr key={p.id} className="hover:bg-raised">
                  <td>{p.id}</td>
                  <td className="whitespace-nowrap">{dateTime(p.created_at)}</td>
                  <td className="max-w-40 truncate">{p.reference || "—"}</td>
                  <td>{money(p.amount)}</td>
                  <td className="font-mono">{risk(p.probability)}</td>
                  <td>
                    <Badge tone={p.flagged ? "danger" : "ok"}>{p.flagged ? t("Flagged") : t("Passed")}</Badge>
                  </td>
                  <td>
                    <VerdictBadge verdict={p.verdict} />
                  </td>
                  <td>
                    <Button onClick={() => setSelected(p)} aria-label={t("Open transaction {id}", { id: p.id })}>
                      {t("Open")}
                    </Button>
                  </td>
                </tr>
              ))}
            </Table>
            <nav aria-label={t("Pages")} className="mt-4 flex items-center justify-between gap-3 text-sm">
              <span className="text-ink-soft">
                {t("{count} results · page {page} of {pages}", { count: whole(history.data.total), page, pages })}
              </span>
              <span className="flex gap-2">
                <Button disabled={page <= 1} onClick={() => setParams({ ...(flagged && { flagged }), page: String(page - 1) })}>
                  {t("Previous")}
                </Button>
                <Button disabled={page >= pages} onClick={() => setParams({ ...(flagged && { flagged }), page: String(page + 1) })}>
                  {t("Next")}
                </Button>
              </span>
            </nav>
          </>
        )}
      </Card>
      {selected && <DetailDialog prediction={selected} onClose={() => setSelected(null)} onChange={setSelected} />}
    </>
  );
}
