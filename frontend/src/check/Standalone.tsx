import { ShieldCheck } from "lucide-react";
import { useEffect } from "react";
import { LanguagePicker, ThemeToggle } from "../components/ui";
import { t, useLanguage } from "../i18n";
import StatementChecker from "./CheckPage";

/** check.html: the checker alone, where the browser itself forbids every connection. */
export default function Standalone() {
  useLanguage();
  useEffect(() => {
    document.title = `${t("Check my statement")} · Sentinel`;
  });
  return (
    <div className="p-4 sm:p-6">
      <header className="mx-auto mb-8 flex max-w-3xl items-center justify-between gap-3">
        <a href="/" className="flex min-h-11 items-center gap-2 text-lg font-semibold">
          <ShieldCheck aria-hidden className="size-6 text-brand" />
          Sentinel
        </a>
        <span className="flex gap-2">
          <LanguagePicker />
          <ThemeToggle />
        </span>
      </header>
      <main>
        <StatementChecker />
      </main>
    </div>
  );
}
