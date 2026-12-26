import { FileSearch, Lock, Printer, Upload } from "lucide-react";
import { type DragEvent, useEffect, useMemo, useState } from "react";
import { Badge, Button, Card, cx, Empty, ErrorNote, Select, Stat, Warning } from "../components/ui";
import { COUNTRIES, countryOptions, guessCountry } from "../lib/countries";
import { AppError } from "../lib/errors";
import { percent } from "../lib/format";
import { recall, remember } from "../lib/storage";
import { Afford } from "./Afford";
import { analyse, type Model, type Reason } from "./engine";
import { exampleStatement } from "./example";
import { DisputeLetter } from "./DisputeLetter";
import { keep, kept, type Loaded, type Mark } from "./kept";
import { money } from "./money";
import { PdfPassword } from "./PdfPassword";
import { listed, setShop, type ShopList, shops } from "./saved";
import { Summary } from "./Summary";
import data from "./model.json";
import { guessOptions, type Options, parseCsv, type Statement, toPayments } from "./parse";
import { locale, msg, t, useLanguage } from "../i18n";

const model = data as unknown as Model & { metrics: { shown: { recall: number; precision: number } } };
const MAX_BYTES = 5_000_000;
const SOURCE = "https://github.com/GeorgeEkramy/credit-card-fraud-detection";
const explain = ({ text, values = {} }: Reason) => {
  const amounts = ["before", "after"];
  return t(text, Object.fromEntries(Object.entries(values).map(([k, v]) => [k, amounts.includes(k) ? money(Number(v)) : v])));
};
const COLUMNS = [
  ["date", msg("Date column")],
  ["description", msg("Description column")],
  ["amount", msg("Amount column")],
] as const;

/** The statement check: a page of the app, and the whole of check.html. */
export default function StatementChecker() {
  const language = useLanguage();
  const [country, setCountry] = useState(() => {
    const saved = recall("country");
    return saved && saved in COUNTRIES ? saved : guessCountry();
  });
  const [loaded, setLoaded] = useState<Loaded | null>(kept.loaded);
  const [problem, setProblem] = useState<Error | null>(null);
  const [marks, setMarks] = useState<ReadonlyMap<number, Mark>>(kept.marks);
  useEffect(() => {
    keep({ loaded, marks });
  }, [loaded, marks]);
  const [over, setOver] = useState(false);
  const [reading, setReading] = useState(false);
  const [locked, setLocked] = useState<{ file: File; wrong: boolean } | null>(null);
  const [pasted, setPasted] = useState("");
  const [saved, setSaved] = useState(() => ({ trusted: shops("trustedShops"), reported: shops("reportedShops") }));

  function remember_shop(list: ShopList, merchant: string, on: boolean) {
    setShop(list, merchant, on);
    setSaved({ trusted: shops("trustedShops"), reported: shops("reportedShops") });
  }

  function mark(id: number, merchant: string, next: Mark) {
    const after = new Map(marks);
    const on = after.get(id) !== next;
    if (on) after.set(id, next);
    else after.delete(id);
    setMarks(after);
    if (next === "notMine") remember_shop("reportedShops", merchant, on); // warn about this shop next time
  }

  function load(statement: Statement, name: string) {
    setLocked(null);
    setMarks(new Map());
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
      if (text.startsWith("%PDF")) return await openPdf(file);
      // Excel files are not text: say what to do instead of showing nonsense columns.
      if (text.startsWith("PK") || text.includes("\u0000")) {
        return setProblem(new AppError(msg("This looks like an Excel file. Save it as CSV or PDF first, then choose that file.")));
      }
      load(parseCsv(text), file.name);
    } catch (error) {
      console.error(error);
      setProblem(new AppError(msg("The file could not be read. Check that it is still there and try again.")));
    }
  }

  async function openPdf(file: File, password?: string) {
    setReading(true);
    setProblem(null);
    try {
      // the reader is large, so it is fetched only now
      const [{ isLocked, readPdf }, { toTable }] = await Promise.all([import("./pdf"), import("./table")]).catch((error) => {
        console.error(error);
        throw new AppError(msg("The PDF reader could not be loaded. Check your connection and try again."));
      });
      let pages;
      try {
        pages = await readPdf(file, password);
      } catch (error) {
        if (isLocked(error)) return setLocked({ file, wrong: password !== undefined });
        throw error;
      }
      if (pages.every((words) => words.length === 0)) {
        throw new AppError(msg("This PDF holds only pictures of pages, so there is no text to read. Download the statement from your bank's website or app."));
      }
      const table = toTable(pages);
      if (!table) throw new AppError(msg("No list of transactions was found in this PDF. Export your statement as CSV instead."));
      load(table, file.name);
    } catch (error) {
      console.error(error);
      setLocked(null);
      setLoaded(null);
      setProblem(error instanceof AppError ? error : new AppError(msg("The file could not be read. Check that it is still there and try again.")));
    } finally {
      setReading(false);
    }
  }

  function choose(next: string) {
    remember("country", next);
    setCountry(next);
    setMarks(new Map());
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
      return { checked: payments.length, skipped, payments, results, failed: false };
    } catch (error) {
      console.error(error);
      return { checked: 0, skipped: 0, payments: [], results: [], failed: true };
    }
  }, [loaded]);

  // What the model found, plus shops the person reported before.
  const findings = (report?.results ?? [])
    .map((result, id) => {
      const payment = report!.payments[id]!;
      const before = listed(saved.reported, payment.merchant) && !marks.has(id);
      return {
        ...result,
        ...payment,
        id,
        flagged: result.flagged || before || marks.has(id),
        urgent: result.urgent || before,
        reasons: before ? [{ text: msg("You reported a charge from this shop before") }, ...result.reasons] : result.reasons,
        trusted: listed(saved.trusted, payment.merchant),
      };
    })
    .filter((f) => f.flagged)
    .sort((a, b) => Number(a.trusted) - Number(b.trusted) || Number(b.urgent) - Number(a.urgent) || b.time - a.time);
  const settled = (f: (typeof findings)[number]) => marks.get(f.id) === "mine" || (f.trusted && !marks.has(f.id));
  const unresolved = findings.filter((f) => !settled(f));
  const disputed = findings.filter((f) => marks.get(f.id) === "notMine");
  const set = (change: Partial<Options>) => {
    setMarks(new Map());
    setLoaded((now) => now && { ...now, options: { ...now.options, ...change } });
  };

  return (
    <div className="mx-auto max-w-3xl space-y-4">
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

        <Card className="print:hidden">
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
            <span className="text-sm text-ink-soft">{t("A PDF statement or a CSV file with a date, a description and an amount. Three months or more works best.")}</span>
            <input
              type="file"
              accept=".csv,.txt,.pdf,text/csv,application/pdf"
              className="sr-only"
              onChange={(event) => {
                void open(event.target.files?.[0]);
                event.target.value = "";
              }}
            />
          </label>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-ink-soft">{t("In your bank's website or app, look for “Download” or “Export” and pick CSV or PDF.")}</p>
            <Button onClick={() => load(parseCsv(exampleStatement()), msg("example statement"))}>
              <FileSearch aria-hidden className="size-4" /> {t("Try an example")}
            </Button>
          </div>
          <details className="mt-3">
            <summary className="text-sm font-medium">{t("Or paste rows copied from Excel")}</summary>
            <form
              className="mt-2 space-y-2"
              onSubmit={(event) => {
                event.preventDefault();
                load(parseCsv(pasted), msg("pasted rows"));
              }}
            >
              <label htmlFor="pasted-rows" className="block text-sm text-ink-soft">
                {t("Copy the rows together with the header line, then paste them here.")}
              </label>
              <textarea id="pasted-rows" dir="auto" rows={5} required maxLength={MAX_BYTES} value={pasted} onChange={(e) => setPasted(e.target.value)} className="w-full rounded-lg border border-line bg-surface p-3 font-mono text-base sm:text-sm" />
              <Button type="submit">{t("Check these rows")}</Button>
            </form>
          </details>
        </Card>

        {reading && (
          <p role="status" className="text-sm text-ink-soft">
            {t("Reading the PDF…")}
          </p>
        )}
        {locked && <PdfPassword wrong={locked.wrong} busy={reading} onSubmit={(password) => void openPdf(locked.file, password)} />}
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

            {findings.length === 0 && report.checked > 0 && (
              <Card>
                <Empty title={t("Nothing stands out")}>{t("That is a good sign, not a guarantee. Still glance over your statement.")}</Empty>
              </Card>
            )}

            <ul className="space-y-3">
              {findings.map((f) => (
                <li key={f.id} className={cx(
                    "rounded-xl border p-4 print:break-inside-avoid",
                    settled(f) ? "border-dashed border-line bg-raised" : cx("bg-surface", f.urgent ? "border-danger" : "border-line"),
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
                    <Badge tone={settled(f) ? "ok" : f.urgent || marks.has(f.id) ? "danger" : "warn"}>
                      {marks.get(f.id) === "notMine" ? t("Not yours")
                        : marks.get(f.id) === "mine" ? t("You recognise it")
                        : f.trusted ? t("A shop you trust")
                        : f.urgent ? t("Check this first") : t("Worth a look")}
                    </Badge>
                    <div className="flex flex-wrap gap-2 print:hidden">
                      <Button aria-pressed={marks.get(f.id) === "mine"} onClick={() => mark(f.id, f.merchant, "mine")}>
                        {t("I recognise this")}
                      </Button>
                      <Button aria-pressed={marks.get(f.id) === "notMine"} variant="danger" onClick={() => mark(f.id, f.merchant, "notMine")}>
                        {t("Not mine")}
                      </Button>
                      {f.merchant && (marks.get(f.id) === "mine" || f.trusted) && (
                        <Button onClick={() => remember_shop("trustedShops", f.merchant, !f.trusted)}>
                          {f.trusted ? t("Stop trusting this shop") : t("Always trust this shop")}
                        </Button>
                      )}
                    </div>
                  </div>
                </li>
              ))}
            </ul>

            {disputed.length > 0 && <DisputeLetter charges={disputed} />}

            <Card title={t("If you do not recognise a charge")}>
              <ol className="list-decimal space-y-1 ps-5 text-sm">
                <li>{t("Call the number on the back of your card, or your bank's fraud line.")}</li>
                <li>{t("Freeze or block the card, in the app if you can.")}</li>
                <li>{t("Dispute the charge. Banks set a time limit, so do not wait.")}</li>
                <li>{t("Change the password of the shop or account involved.")}</li>
                <li>{t("Never give anyone a one-time code, a PIN or a password, even if they say they are your bank.")}</li>
              </ol>
            </Card>

            {report.payments.length > 0 && <Summary payments={report.payments} />}

            {report.payments.length > 0 && <Afford statement={loaded.statement} options={loaded.options} />}

            <Button className="print:hidden" onClick={() => window.print()}>
              <Printer aria-hidden className="size-4" /> {t("Print or save as PDF")}
            </Button>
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
    </div>
  );
}
