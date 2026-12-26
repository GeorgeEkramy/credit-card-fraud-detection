import { type FormEvent, type ReactNode, useState } from "react";
import { useNavigate } from "react-router";
import * as api from "../lib/api";
import { isDemo, useAuth } from "../lib/auth";
import { notify } from "../lib/notify";
import { RecoveryCode } from "../components/RecoveryCode";
import { Button, Card, ErrorNote, PageHeader, PasswordField } from "../components/ui";
import { msg, t } from "../i18n";

/** A small form: its fields, a button, and its own waiting and failure states. */
function Action({ submit, label, danger, children }: { submit: (form: FormData) => Promise<void>; label: string; danger?: boolean; children: ReactNode }) {
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    setBusy(true);
    setError(null);
    try {
      await submit(new FormData(element));
      element.reset();
    } catch (problem) {
      setError(problem);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void run(event)} className="space-y-3">
      {children}
      {error !== null && <ErrorNote error={error} />}
      <Button type="submit" variant={danger ? "danger" : "primary"} busy={busy}>
        {label}
      </Button>
    </form>
  );
}

const text = (form: FormData, name: string) => String(form.get(name) ?? "");

export default function Account() {
  const { session, leave } = useAuth();
  const navigate = useNavigate();
  const [code, setCode] = useState("");
  const header = <PageHeader title={t("My account")} subtitle={session?.username} />;

  if (isDemo(session)) {
    return (
      <>
        {header}
        <Card>
          <p className="text-sm">{t("The demo account cannot be changed. Create your own account.")}</p>
        </Card>
      </>
    );
  }

  const current = <PasswordField label={t("Current password")} name="current" required autoComplete="current-password" />;
  return (
    <>
      {header}
      <div className="grid max-w-3xl items-start gap-4 md:grid-cols-2">
        <Card title={t("Change password")} hint={t("Your other devices are signed out.")}>
          <Action
            label={t("Change password")}
            submit={async (form) => {
              await api.changePassword(text(form, "current"), text(form, "new"));
              notify({ message: msg("Your password was changed.") });
            }}
          >
            {current}
            <PasswordField label={t("New password")} name="new" required minLength={12} autoComplete="new-password" hint={t("At least 12 characters")} />
          </Action>
        </Card>
        <Card title={t("Recovery code")} hint={t("Lost it? Make a new one. The old one stops working.")}>
          <div className="space-y-3">
            <Action label={t("Make a new code")} submit={async (form) => setCode((await api.post<{ recovery_code: string }>("/auth/recovery-code", { password: text(form, "current") })).recovery_code)}>
              {current}
            </Action>
            {code && <RecoveryCode code={code} username={session?.username ?? ""} />}
          </div>
        </Card>
        {session?.role !== "admin" && (
          <Card title={t("Delete account")} hint={t("Your transactions, cards and reviews are erased for good. The record of sign-ins is kept for security.")} className="md:col-span-2">
            <div className="max-w-sm">
              <Action
                danger
                label={t("Delete my account")}
                submit={async (form) => {
                  await api.deleteAccount(text(form, "current"));
                  leave();
                  void navigate("/statement");
                  notify({ message: msg("Your account was deleted.") });
                }}
              >
                {current}
                <label className="flex min-h-11 items-center gap-2 text-sm">
                  <input type="checkbox" required className="size-5 shrink-0" />
                  {t("I understand this cannot be undone")}
                </label>
              </Action>
            </div>
          </Card>
        )}
      </div>
    </>
  );
}
