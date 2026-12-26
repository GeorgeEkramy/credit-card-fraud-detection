import { Copy, Download } from "lucide-react";
import { useId, useState } from "react";
import { Button, Card } from "../components/ui";
import { t } from "../i18n";
import { saveFile } from "../lib/api";
import { copyText } from "../lib/notify";
import { money } from "./money";
import type { Entry } from "./parse";

export function disputeText(charges: Entry[]): string {
  return [
    t("Subject: I do not recognise these charges"),
    "",
    t("Hello,"),
    t("I did not make, or do not recognise, the charges below. Please look into them, return the money if they are not valid, and block the card if needed."),
    "",
    ...charges.map((c) => `- ${c.day} · ${c.merchant || t("No description")} · ${money(c.amount)}`),
    "",
    t("Total: {amount}", { amount: money(charges.reduce((sum, c) => sum + c.amount, 0)) }),
    t("Please confirm that you received this and tell me what happens next."),
    "",
    t("My name:"),
    t("Card or account (last 4 digits only):"),
  ].join("\n");
}

/** A letter the person can edit and send to their bank. Nothing is sent from here. */
export function DisputeLetter({ charges }: { charges: Entry[] }) {
  const id = useId();
  const written = disputeText(charges);
  const [edit, setEdit] = useState({ from: written, text: written });
  // A change to the marked charges (or the language) writes the letter again.
  const text = edit.from === written ? edit.text : written;

  return (
    <Card title={t("Letter to your bank")} hint={t("Check it, add your details, then send it through your bank's app, website or branch.")}>
      <label htmlFor={id} className="sr-only">
        {t("Letter to your bank")}
      </label>
      <textarea id={id} dir="auto" rows={12} value={text} onChange={(e) => setEdit({ from: written, text: e.target.value })} className="w-full rounded-lg border border-line bg-surface p-3 text-base sm:text-sm" />
      <div className="mt-3 flex flex-wrap gap-2 print:hidden">
        <Button variant="primary" onClick={() => void copyText(text)}>
          <Copy aria-hidden className="size-4" /> {t("Copy")}
        </Button>
        <Button onClick={() => saveFile(new Blob([text], { type: "text/plain" }), "dispute-letter.txt")}>
          <Download aria-hidden className="size-4" /> {t("Download")}
        </Button>
      </div>
    </Card>
  );
}
