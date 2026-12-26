/** Many borrowers at once, from a CSV file that is read in the browser. */
import { useMutation } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { parseCsv } from "../check/parse";
import { Button, Card as Panel, ErrorNote, Loading, Stat, Table } from "../components/ui";
import { t } from "../i18n";
import { post, saveFile } from "../lib/api";
import { percent, risk, whole } from "../lib/format";
import { type Card, MAX_ROWS, rowsFromCsv, template, type Values } from "./model";

const csv = (text: string, name: string) => saveFile(new Blob([text], { type: "text/csv" }), name);

export function Many({ card }: { card: Card }) {
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const rows: Values[] = rowsFromCsv(card, parseCsv(await file.text()));
      const { probabilities } = await post<{ probabilities: number[] }>(`/credit/${card.key}/batch`, { transactions: rows });
      return probabilities.map((probability, index) => ({ line: index + 2, probability })).sort((a, b) => b.probability - a.probability);
    },
  });
  const results = upload.data;
  const average = results ? results.reduce((sum, r) => sum + r.probability, 0) / results.length : 0;

  return (
    <div className="space-y-4">
      <Panel
        title={t("Score a file")}
        hint={t("A CSV file of up to {limit} borrowers, with the columns of the example.", { limit: whole(MAX_ROWS) })}
      >
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => csv(template(card), `${card.key}-example.csv`)}>
            <Download aria-hidden className="size-4" /> {t("Example CSV")}
          </Button>
          <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg bg-brand px-4 text-sm font-medium text-brand-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-brand">
            <Upload aria-hidden className="size-4" /> {t("Choose a CSV file")}
            <input
              type="file"
              accept=".csv,text/csv"
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) upload.mutate(file);
                event.target.value = ""; // allow choosing the same file again
              }}
            />
          </label>
        </div>
      </Panel>

      {upload.isPending && <Loading label={t("Scoring")} />}
      {upload.isError && <ErrorNote error={upload.error} />}

      {results && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Stat label={t("Borrowers")} value={whole(results.length)} />
            <Stat label={t("Average risk")} value={percent(average)} />
            <Stat label={t("Above the average in the data")} value={whole(results.filter((r) => r.probability > card.base_rate).length)} />
          </div>
          <Panel title={t("Results")}>
            <Button onClick={() => csv(["line,risk", ...results.map((r) => `${r.line},${r.probability.toFixed(5)}`)].join("\n"), `${card.key}-risk.csv`)}>
              <Download aria-hidden className="size-4" /> {t("Download results")}
            </Button>
            <Table caption={t("Batch results, riskiest first")} head={[t("Row"), t("Estimated risk")]} className="mt-3">
              {results.slice(0, 100).map((r) => (
                <tr key={r.line}>
                  <td>{r.line}</td>
                  <td className="font-mono">{risk(r.probability)}</td>
                </tr>
              ))}
            </Table>
          </Panel>
        </>
      )}
    </div>
  );
}
