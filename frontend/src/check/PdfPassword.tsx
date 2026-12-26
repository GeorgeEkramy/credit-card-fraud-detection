/** Banks often lock e-statements. The password is used here and nowhere else. */
import { type FormEvent, useState } from "react";
import { Button, Card, PasswordField } from "../components/ui";
import { t } from "../i18n";

export function PdfPassword({ wrong, busy, onSubmit }: { wrong: boolean; busy: boolean; onSubmit: (password: string) => void }) {
  const [password, setPassword] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(password);
  }

  return (
    <Card title={t("This PDF is locked")}>
      <form onSubmit={submit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="flex-1">
          <PasswordField
            label={t("Password of the PDF")}
            hint={t("It is used inside this browser tab only.")}
            autoComplete="off"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Button type="submit" variant="primary" busy={busy}>
          {t("Open")}
        </Button>
      </form>
      {wrong && (
        <p role="alert" className="mt-2 text-sm font-medium text-danger">
          {t("That password did not open the file. Try again.")}
        </p>
      )}
    </Card>
  );
}
