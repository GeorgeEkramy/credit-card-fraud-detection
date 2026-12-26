/** Where to send a copy of every payment that needs a person, for the account owner's own system. */
import { useQuery } from "@tanstack/react-query";
import { Copy, Send, Trash2 } from "lucide-react";
import { useState } from "react";
import { get, post, remove } from "../lib/api";
import { dateTime } from "../lib/format";
import { copyText } from "../lib/notify";
import { Action, text } from "./Action";
import { Button, Card, ErrorNote, Field, PasswordField } from "./ui";
import { t } from "../i18n";

type Hook = { url: string | null; last_at: string | null; last_ok: boolean | null };

export function Webhook() {
  const hook = useQuery({ queryKey: ["webhook"], queryFn: () => get<Hook>("/auth/webhook") });
  const [secret, setSecret] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const url = hook.data?.url;

  async function run(work: () => Promise<unknown>) {
    setError(null);
    setBusy(true);
    try {
      await work();
      await hook.refetch();
    } catch (problem) {
      setError(problem);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={t("Alerts to your system")} hint={t("When a payment should be reviewed or blocked, a copy is sent to your web address. Slack and Google Chat addresses work too.")}>
      <div className="space-y-3">
        {(hook.error ?? error) !== null && <ErrorNote error={hook.error ?? error} />}
        {url && (
          <div className="space-y-2 text-sm">
            <p>
              {t("Sending to")}{" "}
              <bdi dir="ltr" className="font-mono wrap-anywhere">
                {url}
              </bdi>
            </p>
            {/* Kept in the page so a screen reader hears the result of a test. */}
            <p role="status" className="text-ink-soft">
              {hook.data?.last_at
                ? hook.data.last_ok
                  ? t("Last alert delivered {date}", { date: dateTime(hook.data.last_at) })
                  : t("Last alert was not accepted {date}. Check the address and your system.", { date: dateTime(hook.data.last_at) })
                : t("Nothing sent yet")}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button busy={busy} onClick={() => void run(() => post("/auth/webhook/test", {}))}>
                <Send aria-hidden className="size-4" /> {t("Send a test")}
              </Button>
              <Button
                variant="danger"
                onClick={() =>
                  void run(async () => {
                    await remove("/auth/webhook");
                    setSecret(null);
                  })
                }
              >
                <Trash2 aria-hidden className="size-4" /> {t("Stop sending")}
              </Button>
            </div>
          </div>
        )}

        {secret && (
          <div role="status" className="rounded-lg border-2 border-brand p-3">
            <p className="text-sm">{t("Copy this signing secret now. It is shown only once. Your system uses it to check that an alert is really from us.")}</p>
            <p dir="ltr" className="mt-2 font-mono font-semibold wrap-anywhere select-all">
              {secret}
            </p>
            <div className="mt-2">
              <Button onClick={() => void copyText(secret)}>
                <Copy aria-hidden className="size-4" /> {t("Copy")}
              </Button>
            </div>
          </div>
        )}

        <Action
          label={t("Save the address")}
          submit={async (form) => {
            const answer = await post<{ secret: string }>("/auth/webhook", { url: text(form, "url"), password: text(form, "current") });
            setSecret(answer.secret);
            await hook.refetch();
          }}
        >
          <Field label={t("Web address")} hint={t("It must start with https://")} name="url" type="url" dir="ltr" minLength={10} maxLength={500} required autoComplete="off" />
          <PasswordField label={t("Current password")} name="current" required autoComplete="current-password" />
        </Action>
      </div>
    </Card>
  );
}
