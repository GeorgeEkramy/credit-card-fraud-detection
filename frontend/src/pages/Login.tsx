import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { useAuth } from "../lib/auth";
import { Button, ErrorNote, Field } from "../components/ui";

export default function Login() {
  const { signIn } = useAuth();
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [reveal, setReveal] = useState(false);

  useEffect(() => {
    document.title = "Sign in · Sentinel";
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await signIn(String(form.get("username")), String(form.get("password")));
    } catch (problem) {
      setError(problem);
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-2xl border border-line bg-surface p-6 sm:p-8">
        <ShieldCheck aria-hidden className="size-10 text-brand" />
        <h1 className="mt-4 text-2xl font-semibold">Sign in to Sentinel</h1>
        <p className="mt-1 text-sm text-ink-soft">Fraud detection console for analysts</p>
        <form onSubmit={submit} className="mt-6 space-y-4">
          <Field label="Username" name="username" autoComplete="username" required autoFocus maxLength={32} />
          <div className="relative">
            <Field label="Password" name="password" type={reveal ? "text" : "password"} autoComplete="current-password" required maxLength={128} />
            <button
              type="button"
              aria-label={reveal ? "Hide password" : "Show password"}
              aria-pressed={reveal}
              onClick={() => setReveal(!reveal)}
              className="absolute right-0 bottom-0 flex size-11 items-center justify-center rounded-lg text-ink-soft"
            >
              {reveal ? <EyeOff aria-hidden className="size-4" /> : <Eye aria-hidden className="size-4" />}
            </button>
          </div>
          {error !== null && <ErrorNote error={error} />}
          <Button type="submit" variant="primary" busy={busy} className="w-full">
            Sign in
          </Button>
        </form>
        <a href="/check.html" className="mt-6 flex min-h-11 items-center justify-center rounded-lg border border-line px-4 py-2 text-center text-sm font-medium">
          Check your own statement (no account needed)
        </a>
      </div>
    </main>
  );
}
