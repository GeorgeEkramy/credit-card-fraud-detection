import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { type DragEvent, useState } from "react";
import { post, saveFile } from "../lib/api";
import { money, risk, whole } from "../lib/format";
import { useSamples } from "../lib/queries";
import type { BatchResult, Sample } from "../lib/types";
import { Badge, Button, Card, cx, ErrorNote, Loading, PageHeader, Stat, Table } from "../components/ui";

const MAX_BYTES = 2_000_000;

export function toCsv(samples: Sample[]): string {
  const columns = Object.keys(samples[0]?.transaction ?? {});
  const rows = samples.map((s) => columns.map((c) => s.transaction[c]).join(","));
  return [columns.join(","), ...rows].join("\n");
}

export default function Batch() {
  const samples = useSamples();
  const queries = useQueryClient();
  const [over, setOver] = useState(false);
  const [problem, setProblem] = useState<Error | null>(null);
  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return post<BatchResult>("/predictions/upload", form);
    },
    onSuccess: () => void queries.invalidateQueries({ queryKey: ["summary"] }),
  });

  function send(file: File | undefined) {
    setProblem(null);
    if (!file) return;
    if (file.size > MAX_BYTES) return setProblem(new Error("The file is larger than 2 MB."));
    upload.mutate(file);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    send(event.dataTransfer.files[0]);
  }

  return (
    <>
      <PageHeader
        title="Batch scoring"
        subtitle="Upload a CSV (comma-separated values) file of up to 1,000 transactions; the riskiest come first"
        actions={
          <Button disabled={!samples.data?.length} onClick={() => saveFile(new Blob([toCsv(samples.data!)], { type: "text/csv" }), "example-transactions.csv")}>
            <Download aria-hidden className="size-4" /> Example CSV
          </Button>
        }
      />
      <Card>
        <label
          onDragOver={(event) => {
            event.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
          className={cx(
            "flex cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed p-8 text-center has-focus-visible:outline-2 has-focus-visible:outline-brand",
            over ? "border-brand bg-raised" : "border-line",
          )}
        >
          <Upload aria-hidden className="size-8 text-ink-soft" />
          <span className="font-medium">Choose a CSV file or drop it here</span>
          <span className="text-sm text-ink-soft">Columns: Time, V1–V28, Amount</span>
          <input
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            onChange={(event) => {
              send(event.target.files?.[0]);
              event.target.value = ""; // allow choosing the same file again
            }}
          />
        </label>
      </Card>

      <div className="mt-4 space-y-4">
        {upload.isPending && <Loading label="Scoring" />}
        {(problem ?? upload.error) && <ErrorNote error={problem ?? upload.error} />}
        {upload.data && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <Stat label="Transactions" value={whole(upload.data.total)} />
              <Stat label="Flagged" value={whole(upload.data.flagged)} />
              <Stat label="Flagged value" value={money(upload.data.items.reduce((sum, p) => sum + (p.flagged ? p.amount : 0), 0))} />
            </div>
            <Card title="Results">
              <Table caption="Batch results, riskiest first" head={["Row", "Amount", "Probability", "Decision", "Main reason"]}>
                {upload.data.items.slice(0, 200).map((p) => (
                  <tr key={p.id}>
                    <td>{p.reference}</td>
                    <td>{money(p.amount)}</td>
                    <td className="font-mono">{risk(p.probability)}</td>
                    <td>
                      <Badge tone={p.flagged ? "danger" : "ok"}>{p.flagged ? "Flagged" : "Passed"}</Badge>
                    </td>
                    <td className="font-mono text-xs">{p.contributions[0]?.feature ?? "—"}</td>
                  </tr>
                ))}
              </Table>
              {upload.data.total > 200 && <p className="mt-2 text-xs text-ink-soft">Showing the 200 riskiest. All rows are in History.</p>}
            </Card>
          </>
        )}
      </div>
    </>
  );
}
