import { FileSearch, Lock, ShieldCheck, Upload } from "lucide-react";
import { type DragEvent, useMemo, useState } from "react";
import { Badge, Button, Card, cx, Empty, ErrorNote, Select, Stat, ThemeToggle } from "../components/ui";
import { analyse, type Model } from "./engine";
import { exampleStatement } from "./example";
import data from "./model.json";
import { guessOptions, type Options, parseCsv, type Statement, toPayments } from "./parse";

const model = data as unknown as Model & { metrics: { shown: { recall: number; precision: number } } };
const MAX_BYTES = 5_000_000;
const money = (x: number) => x.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const percent = (x: number) => `${Math.round(100 * x)}%`;

type Loaded = { statement: Statement; options: Options; name: string };

export default function CheckPage() {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [problem, setProblem] = useState<Error | null>(null);
  const [known, setKnown] = useState<ReadonlySet<number>>(new Set());
  const [over, setOver] = useState(false);

  function load(text: string, name: string) {
    const statement = parseCsv(text);
    setKnown(new Set());
    if (statement.rows.length === 0) {
      setLoaded(null);
      return setProblem(new Error("That file has no rows. Export your statement as CSV, with a header line."));
    }
    setProblem(null);
    setLoaded({ statement, options: guessOptions(statement), name });
  }

  async function open(file: File | undefined) {
    if (!file) return;
    if (file.size > MAX_BYTES) return setProblem(new Error("The file is larger than 5 MB. Export a shorter period."));
    load(await file.text(), file.name);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    void open(event.dataTransfer.files[0]);
  }

  const report = useMemo(() => {
    if (!loaded) return null;
    const { payments, skipped, hasTime } = toPayments(loaded.statement, loaded.options);
    const results = payments.length ? analyse(payments, hasTime, model) : [];
    const findings = results
      .map((result, id) => ({ ...result, ...payments[id]!, id }))
      .filter((f) => f.flagged)
      .sort((a, b) => Number(b.urgent) - Number(a.urgent) || b.time - a.time);
    return { checked: payments.length, skipped, findings };
  }, [loaded]);

  const unresolved = report?.findings.filter((f) => !known.has(f.id)) ?? [];
  const set = (change: Partial<Options>) => {
    setKnown(new Set());
    setLoaded((now) => now && { ...now, options: { ...now.options, ...change } });
  };

  return (
    <div className="mx-auto max-w-3xl p-4 sm:p-6">
      <header className="flex items-center justify-between gap-3">
        <span className="flex items-center gap-2 text-lg font-semibold">
          <ShieldCheck aria-hidden className="size-6 text-brand" />
          Sentinel
        </span>
        <ThemeToggle />
      </header>

      <main className="mt-8 space-y-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">Find the charges you should look at</h1>
          <p className="mt-2 text-ink-soft">
            Load a statement from your bank or card. Unusual payments, double charges and price rises are listed with the reason.
          </p>
          <p className="mt-2 flex items-center gap-2 text-sm font-medium text-ok">
            <Lock aria-hidden className="size-4 shrink-0" />
            Your file is read inside this browser tab and is never uploaded.
          </p>
        </div>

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
            <span className="font-medium">Choose your statement file or drop it here</span>
            <span className="text-sm text-ink-soft">A CSV (comma-separated values) file with a date, a description and an amount. Three months or more works best.</span>
            <input
              type="file"
              accept=".csv,.txt,text/csv"
              className="sr-only"
              onChange={(event) => {
                void open(event.target.files?.[0]);
                event.target.value = "";
              }}
            />
          </label>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-ink-soft">In your bank's website or app, look for "Download" or "Export" and pick CSV.</p>
            <Button onClick={() => load(exampleStatement(), "example statement")}>
              <FileSearch aria-hidden className="size-4" /> Try an example
            </Button>
          </div>
        </Card>

        {problem && <ErrorNote error={problem} />}

        {loaded && report && (
          <>
            <div aria-live="polite" className="grid grid-cols-2 gap-3 sm:grid-cols-3 [&>:last-child]:col-span-2 sm:[&>:last-child]:col-span-1">
              <Stat label="Payments checked" value={report.checked.toLocaleString()} />
              <Stat label="To look at" value={unresolved.length} />
              <Stat label="Amount involved" value={money(unresolved.reduce((sum, f) => sum + f.amount, 0))} />
            </div>

            {report.checked < 10 && (
              <ErrorNote
                error={
                  new Error(
                    report.checked === 0
                      ? "No payments could be read. Check the columns below."
                      : "Fewer than 10 payments: too few to know what is usual for you, so treat this result with care.",
                  )
                }
              />
            )}

            <details className="rounded-xl border border-line bg-surface p-4" open={report.checked === 0}>
              <summary className="text-sm font-medium">
                Columns read from {loaded.name}
                {report.skipped > 0 && ` (${report.skipped} rows skipped: income, refunds or unreadable)`}
              </summary>
              <div className="mt-3 grid gap-3 sm:grid-cols-3">
                {(["date", "description", "amount"] as const).map((column) => (
                  <Select
                    key={column}
                    label={`${column[0]!.toUpperCase()}${column.slice(1)} column`}
                    value={loaded.options[column]}
                    onChange={(e) => set({ [column]: Number(e.target.value) })}
                  >
                    {loaded.statement.header.map((name, i) => (
                      <option key={i} value={i}>
                        {name || `Column ${i + 1}`}
                      </option>
                    ))}
                  </Select>
                ))}
                <Select label="Dates are" value={loaded.options.dayFirst ? "day" : "month"} onChange={(e) => set({ dayFirst: e.target.value === "day" })}>
                  <option value="day">Day first (31/12)</option>
                  <option value="month">Month first (12/31)</option>
                </Select>
                <Select label="Money spent is" value={loaded.options.spending} onChange={(e) => set({ spending: e.target.value as Options["spending"] })}>
                  <option value="negative">A negative number</option>
                  <option value="positive">A positive number</option>
                </Select>
              </div>
            </details>

            {report.findings.length === 0 && report.checked > 0 && (
              <Card>
                <Empty title="Nothing stands out">That is a good sign, not a guarantee. Still glance over your statement.</Empty>
              </Card>
            )}

            <ul className="space-y-3">
              {report.findings.map((f) => (
                <li key={f.id} className={cx(
                    "rounded-xl border p-4",
                    known.has(f.id) ? "border-dashed border-line bg-raised" : cx("bg-surface", f.urgent ? "border-danger" : "border-line"),
                  )}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-medium break-words">{f.merchant || "No description"}</p>
                      <p className="tabular text-sm text-ink-soft">{f.day}</p>
                    </div>
                    <p className="tabular font-mono text-lg font-semibold">{money(f.amount)}</p>
                  </div>
                  <ul className="mt-2 list-disc pl-5 text-sm">
                    {f.reasons.map((reason) => (
                      <li key={reason}>{reason}</li>
                    ))}
                  </ul>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <Badge tone={known.has(f.id) ? "ok" : f.urgent ? "danger" : "warn"}>
                      {known.has(f.id) ? "You recognise it" : f.urgent ? "Check this first" : "Worth a look"}
                    </Badge>
                    <Button
                      aria-pressed={known.has(f.id)}
                      onClick={() => {
                        const next = new Set(known);
                        if (!next.delete(f.id)) next.add(f.id);
                        setKnown(next);
                      }}
                    >
                      {known.has(f.id) ? "Undo" : "I recognise this"}
                    </Button>
                  </div>
                </li>
              ))}
            </ul>

            <Card title="If you do not recognise a charge">
              <ol className="list-decimal space-y-1 pl-5 text-sm">
                <li>Call the number on the back of your card, or your bank's fraud line.</li>
                <li>Freeze or block the card, in the app if you can.</li>
                <li>Dispute the charge. Banks set a time limit, so do not wait.</li>
                <li>Change the password of the shop or account involved.</li>
              </ol>
            </Card>
          </>
        )}

        <footer className="border-t border-line pt-4 text-xs text-ink-soft">
          This finds payments that are unusual for you. It cannot know they are fraud, it can miss fraud, and it is not advice from
          your bank. The model learned from simulated card histories: there it found {percent(model.metrics.shown.recall)} of fraud,
          and {percent(model.metrics.shown.precision)} of what it flagged was fraud. Real statements will differ.
        </footer>
      </main>
    </div>
  );
}
