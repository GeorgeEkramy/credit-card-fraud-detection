import { Copy, Download, KeyRound } from "lucide-react";
import { saveFile } from "../lib/api";
import { notify } from "../lib/notify";
import { msg, t } from "../i18n";
import { Button } from "./ui";

/** The one time a recovery code is on screen: make it easy to keep. */
export function RecoveryCode({ code, username }: { code: string; username: string }) {
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      notify({ message: msg("Copied") });
    } catch {
      notify({ message: msg("Copying did not work. Select the code and copy it yourself.") });
    }
  }
  return (
    <div className="rounded-lg border-2 border-brand p-4">
      <h2 className="flex items-center gap-2 font-semibold">
        <KeyRound aria-hidden className="size-5 shrink-0 text-brand" />
        {t("Your recovery code")}
      </h2>
      <p className="mt-1 text-sm">{t("Keep it somewhere safe. It is the only way back in if you forget your password, and it is shown only now.")}</p>
      <p className="mt-3 font-mono text-lg font-semibold wrap-anywhere select-all" dir="ltr">{code}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button onClick={() => void copy()}>
          <Copy aria-hidden className="size-4" /> {t("Copy")}
        </Button>
        <Button onClick={() => saveFile(new Blob([`Sentinel\n${username}\n${code}\n`], { type: "text/plain" }), "sentinel-recovery-code.txt")}>
          <Download aria-hidden className="size-4" /> {t("Download")}
        </Button>
      </div>
    </div>
  );
}
