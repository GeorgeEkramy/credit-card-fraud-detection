import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { demoAvailable } from "../lib/api";
import { useAuth } from "../lib/auth";
import { OfflineBanner } from "../components/feedback";
import { Button, ErrorNote, Field, LanguagePicker } from "../components/ui";
import { t } from "../i18n";

export default function Login() {
  const { signIn, signInDemo, notice } = useAuth();
  const demo = useQuery({ queryKey: ["demo"], queryFn: demoAvailable, retry: false });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [reveal, setReveal] = useState(false);

  useEffect(() => {
    document.title = `${t("Sign in")} · Sentinel`;
  });

  async function attempt(enter: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await enter();
    } catch (problem) {
      setError(problem);
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void attempt(() => signIn(String(form.get("username")), String(form.get("password"))));
  }

  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-2xl border border-line bg-surface p-6 sm:p-8">
        <div className="flex items-center justify-between gap-3">
          <ShieldCheck aria-hidden className="size-10 text-brand" />
          <LanguagePicker />
        </div>
        <OfflineBanner />
        <h1 className="mt-4 text-2xl font-semibold">{t("Sign in to Sentinel")}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t("Fraud detection console for analysts")}</p>
        {demo.data && (
          <div className="mt-6 border-b border-line pb-6">
            <Button variant="primary" busy={busy} className="w-full" onClick={() => void attempt(signInDemo)}>
              {t("Try the demo")}
            </Button>
            <p className="mt-2 text-sm text-ink-soft">{t("No account needed. Other visitors can see what you type there.")}</p>
          </div>
        )}
        <form onSubmit={submit} className="mt-6 space-y-4">
          <Field label={t("Username")} name="username" autoComplete="username" required autoFocus maxLength={32} />
          <div className="relative">
            <Field label={t("Password")} name="password" type={reveal ? "text" : "password"} autoComplete="current-password" required maxLength={128} />
            <button
              type="button"
              aria-label={reveal ? t("Hide password") : t("Show password")}
              aria-pressed={reveal}
              onClick={() => setReveal(!reveal)}
              className="absolute end-0 bottom-0 flex size-11 items-center justify-center rounded-lg text-ink-soft"
            >
              {reveal ? <EyeOff aria-hidden className="size-4" /> : <Eye aria-hidden className="size-4" />}
            </button>
          </div>
          {(error ?? notice) !== null && <ErrorNote error={error ?? notice} />}
          <Button type="submit" variant={demo.data ? "secondary" : "primary"} busy={busy} className="w-full">
            {t("Sign in")}
          </Button>
        </form>
        <a href="/check.html" className="mt-6 flex min-h-11 items-center justify-center rounded-lg border border-line px-4 py-2 text-center text-sm font-medium">
          {t("Check your own statement (no account needed)")}
        </a>
      </div>
    </main>
  );
}
