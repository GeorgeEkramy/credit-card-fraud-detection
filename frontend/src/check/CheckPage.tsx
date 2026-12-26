import { FileSearch, Lock, ShieldCheck, Upload } from "lucide-react";
import { type DragEvent, useEffect, useMemo, useState } from "react";
import { Badge, Button, Card, cx, Empty, ErrorNote, LanguagePicker, Select, Stat, ThemeToggle, Warning } from "../components/ui";
import { COUNTRIES, countryOptions, guessCountry } from "../lib/countries";
import { AppError } from "../lib/errors";
import { percent } from "../lib/format";
import { recall, remember } from "../lib/storage";
import { analyse, type Model, type Reason } from "./engine";
import { exampleStatement } from "./example";
import data from "./model.json";
import { guessOptions, type Options, parseCsv, type Statement, toPayments } from "./parse";
import { locale, msg, t, useLanguage } from "../i18n";

const model = data as unknown as Model & { metrics: { shown: { recall: number; precision: number } } };
const MAX_BYTES = 5_000_000;
const SOURCE = "https://github.com/GeorgeEkramy/credit-card-fraud-detection";
const money = (x: number) => x.toLocaleString(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const explain = ({ text, values = {} }: Reason) => {
  const amounts = ["before", "after"];
  return t(text, Object.fromEntries(Object.entries(values).map(([k, v]) => [k, amounts.includes(k) ? money(Number(v)) : v])));
};
const COLUMNS = [
  ["date", msg("Date column")],
  ["description", msg("Description column")],
  ["amount", msg("Amount column")],
] as const;

type Loaded = { statement: Statement; options: Options; name: string };

export default function CheckPage() {
  const language = useLanguage();
  const [country, setCountry] = useState(() => {
    const saved = recall("country");
    return saved && saved in COUNTRIES ? saved : guessCountry();
  });
  useEffect(() => {
    document.title = `${t("Check my statement")} · Sentinel`;
  });
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [problem, setProblem] = useState<Error | null>(null);
  const [known, setKnown] = useState<ReadonlySet<number>>(new Set());
  const [over, setOver] = useState(false);

  function load(text: string, name: string) {
    const statement = parseCsv(text);
    setKnown(new Set());
    if (statement.rows.length === 0) {
      setLoaded(null);
      return setProblem(new AppError(msg("That file has no rows. Export your statement as CSV, with a header line.")));
    }
    setProblem(null);
    setLoaded({ statement, options: guessOptions(statement, COUNTRIES[country]), name });
  }

  async function open(file: File | undefined) {
    if (!file) return;
    if (file.size > MAX_BYTES) {
      return setProblem(new AppError(msg("The file is larger than 5 MB. Export a shorter period."), {}, 413));
    }
    try {
      const text = await file.text();
      // Excel and PDF files are not text: say what to do instead of showing nonsense columns.
      if (text.startsWith("PK") || text.startsWith("%PDF") || text.includes("\u0000")) {
        return setProblem(new AppError(msg("This looks like an Excel or PDF file. Save it as CSV first, then choose the CSV file.")));
      }
      load(text, file.name);
    } catch (error) {
      console.error(error);
      setProblem(new AppError(msg("The file could not be read. Check that it is still there and try again.")));
    }
  }

  function choose(next: string) {
    remember("country", next);
    setCountry(next);
    setKnown(new Set());
    setLoaded((now) => now && { ...now, options: guessOptions(now.statement, COUNTRIES[next]) });
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    void open(event.dataTransfer.files[0]);
  }

  const report = useMemo(() => {
    if (!loaded) return null;
    try {
      const { payments, skipped, hasTime } = toPayments(loaded.statement, loaded.options);
      const results = payments.length ? analyse(payments, hasTime, model) : [];
      const findings = results
        .map((result, id) => ({ ...result, ...payments[id]!, id }))
        .filter((f) => f.flagged)
        .sort((a, b) => Number(b.urgent) - Number(a.urgent) || b.time - a.time);
      return { checked: payments.length, skipped, findings, failed: false };
    } catch (error) {
      console.error(error);
      return { checked: 0, skipped: 0, findings: [], failed: true };
    }
  }, [loaded]);

  const unresolved = report?.findings.filter((f) => !known.has(f.id)) ?? [];
  const set = (change: Partial<Options>) => {
    setKnown(new Set());
    setLoaded((now) => now && { ...now, options: { ...now.options, ...change } });
  };

  return (
    <div className="mx-auto max-w-3xl p-4 sm:p-6">
      <header className="flex items-center justify-between gap-3">
        <a href="/" className="flex min-h-11 items-center gap-2 text-lg font-semibold">
          <ShieldCheck aria-hidden className="size-6 text-brand" />
          Sentinel
        </a>
        <span className="flex gap-2">
          <LanguagePicker />
          <ThemeToggle />
        </span>
      </header>

      <main className="mt-8 space-y-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">{t("Find the charges you should look at")}</h1>
          <p className="mt-2 text-ink-soft">
            {t("Load a statement from your bank or card. Unusual payments, double charges and price rises are listed with the reason.")}
          </p>
          <p className="mt-2 flex items-center gap-2 text-sm font-medium text-ok">
            <Lock aria-hidden className="size-4 shrink-0" />
            {t("Your file is read inside this browser tab and is never uploaded.")}
          </p>
        </div>

        <Card>
          <div className="mb-3">
          <Select label={t("Country of your bank (how it writes dates and numbers)")} value={country} onChange={(e) => choose(e.target.value)}>
            {countryOptions(language).map(({ code, name }) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </Select>
          </div>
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
            <span className="font-medium">{t("Choose your statement file or drop it here")}</span>
            <span className="text-sm text-ink-soft">{t("A CSV (comma-separated values) file with a date, a description and an amount. Three months or more works best.")}</span>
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
            <p className="text-sm text-ink-soft">{t("In your bank's website or app, look for “Download” or “Export” and pick CSV.")}</p>
            <Button onClick={() => load(exampleStatement(), msg("example statement"))}>
              <FileSearch aria-hidden className="size-4" /> {t("Try an example")}
            </Button>
          </div>
        </Card>

        {problem && <ErrorNote error={problem} />}
        {report?.failed && (
          <ErrorNote error={new AppError(msg("This statement could not be checked. Try another export from your bank."))} />
        )}

        {loaded && report && (
          <>
            <div aria-live="polite" className="grid grid-cols-2 gap-3 sm:grid-cols-3 [&>:last-child]:col-span-2 sm:[&>:last-child]:col-span-1">
              <Stat label={t("Payments checked")} value={report.checked.toLocaleString(locale())} />
              <Stat label={t("To look at")} value={unresolved.length} />
              <Stat label={t("Amount involved")} value={money(unresolved.reduce((sum, f) => sum + f.amount, 0))} />
            </div>

            {report.checked < 10 && (
              <Warning>
                {report.checked === 0
                  ? t("No payments could be read. Check the columns below.")
                  : t("Fewer than 10 payments: too few to know what is usual for you, so treat this result with care.")}
              </Warning>
            )}

            <details className="rounded-xl border border-line bg-surface p-4" open={report.checked === 0}>
              <summary className="text-sm font-medium">
                {t("Columns read from {name}", { name: t(loaded.name) })}
                {report.skipped > 0 && ` ${t("(rows skipped as income, refunds or unreadable: {count})", { count: report.skipped })}`}
              </summary>
              <div className="mt-3 grid gap-3 sm:grid-cols-3">
                {COLUMNS.map(([column, label]) => (
                  <Select
                    key={column}
                    label={t(label)}
                    value={loaded.options[column]}
                    onChange={(e) => set({ [column]: Number(e.target.value) })}
                  >
                    {loaded.statement.header.map((name, i) => (
                      <option key={i} value={i}>
                        {name || t("Column {number}", { number: i + 1 })}
                      </option>
                    ))}
                  </Select>
                ))}
                <Select label={t("Dates are")} value={loaded.options.dayFirst ? "day" : "month"} onChange={(e) => set({ dayFirst: e.target.value === "day" })}>
                  <option value="day">{t("Day first (31/12)")}</option>
                  <option value="month">{t("Month first (12/31)")}</option>
                </Select>
                <Select label={t("Money spent is")} value={loaded.options.spending} onChange={(e) => set({ spending: e.target.value as Options["spending"] })}>
                  <option value="negative">{t("A negative number")}</option>
                  <option value="positive">{t("A positive number")}</option>
                </Select>
              </div>
            </details>

            {report.findings.length === 0 && report.checked > 0 && (
              <Card>
                <Empty title={t("Nothing stands out")}>{t("That is a good sign, not a guarantee. Still glance over your statement.")}</Empty>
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
                      <p className="font-medium break-words">{f.merchant || t("No description")}</p>
                      <p className="tabular text-sm text-ink-soft">{f.day}</p>
                    </div>
                    <p className="tabular font-mono text-lg font-semibold">{money(f.amount)}</p>
                  </div>
                  <ul className="mt-2 list-disc ps-5 text-sm">
                    {f.reasons.map((reason) => (
                      <li key={reason.text}>{explain(reason)}</li>
                    ))}
                  </ul>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <Badge tone={known.has(f.id) ? "ok" : f.urgent ? "danger" : "warn"}>
                      {known.has(f.id) ? t("You recognise it") : f.urgent ? t("Check this first") : t("Worth a look")}
                    </Badge>
                    <Button
                      aria-pressed={known.has(f.id)}
                      onClick={() => {
                        const next = new Set(known);
                        if (!next.delete(f.id)) next.add(f.id);
                        setKnown(next);
                      }}
                    >
                      {known.has(f.id) ? t("Undo") : t("I recognise this")}
                    </Button>
                  </div>
                </li>
              ))}
            </ul>

            <Card title={t("If you do not recognise a charge")}>
              <ol className="list-decimal space-y-1 ps-5 text-sm">
                <li>{t("Call the number on the back of your card, or your bank's fraud line.")}</li>
                <li>{t("Freeze or block the card, in the app if you can.")}</li>
                <li>{t("Dispute the charge. Banks set a time limit, so do not wait.")}</li>
                <li>{t("Change the password of the shop or account involved.")}</li>
              </ol>
            </Card>
          </>
        )}

        <footer className="border-t border-line pt-4 text-xs text-ink-soft">
          {t("This finds payments that are unusual for you. It cannot know they are fraud, it can miss fraud, and it is not advice from your bank. The model learned from simulated card histories: there it found {recall} of fraud, and {precision} of what it flagged was fraud. Real statements will differ.", {
            recall: percent(model.metrics.shown.recall, 0),
            precision: percent(model.metrics.shown.precision, 0),
          })}
          <a href={SOURCE} rel="noreferrer" className="mt-2 flex min-h-11 w-fit items-center font-medium text-brand underline">
            {t("Source code and documentation on GitHub")}
          </a>
        </footer>
      </main>
    </div>
  );
}
