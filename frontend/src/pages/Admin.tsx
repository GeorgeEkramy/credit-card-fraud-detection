import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef } from "react";
import { get, post } from "../lib/api";
import { dateTime } from "../lib/format";
import type { AuditEvent, UserAccount } from "../lib/types";
import { Badge, Button, Card, ErrorNote, Field, Loading, PageHeader, Select, Table } from "../components/ui";

export default function Admin() {
  const queries = useQueryClient();
  const form = useRef<HTMLFormElement>(null);
  const users = useQuery({ queryKey: ["users"], queryFn: () => get<UserAccount[]>("/users") });
  const audit = useQuery({ queryKey: ["audit"], queryFn: () => get<AuditEvent[]>("/audit?limit=100") });
  const create = useMutation({
    mutationFn: (body: Record<string, string>) => post<UserAccount>("/users", body),
    onSuccess: () => {
      form.current?.reset();
      void queries.invalidateQueries({ queryKey: ["users"] });
      void queries.invalidateQueries({ queryKey: ["audit"] });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    create.mutate(Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>);
  }

  return (
    <>
      <PageHeader title="Administration" subtitle="Accounts and the audit trail" />
      <div className="grid items-start gap-4 lg:grid-cols-[20rem_1fr]">
        <Card title="New account">
          <form ref={form} onSubmit={submit} className="space-y-3">
            <Field label="Username" name="username" required pattern="[A-Za-z0-9_.\-]{3,32}" hint="3-32 letters, numbers, _ . -" autoComplete="off" />
            <Field label="Password" name="password" type="password" required minLength={12} maxLength={128} hint="At least 12 characters" autoComplete="new-password" />
            <Select label="Role" name="role" defaultValue="analyst">
              <option value="analyst">Analyst</option>
              <option value="admin">Administrator</option>
            </Select>
            {create.isError && <ErrorNote error={create.error} />}
            {create.isSuccess && (
              <p role="status" className="text-sm text-ok">
                Account “{create.data.username}” created.
              </p>
            )}
            <Button type="submit" variant="primary" busy={create.isPending} className="w-full">
              Create account
            </Button>
          </form>
        </Card>
        <Card title="Accounts">
          {users.isPending ? (
            <Loading />
          ) : users.isError ? (
            <ErrorNote error={users.error} />
          ) : (
            <Table caption="Accounts" head={["Username", "Role", "State"]}>
              {users.data.map((u) => (
                <tr key={u.id}>
                  <td>{u.username}</td>
                  <td className="capitalize">{u.role}</td>
                  <td>
                    <Badge tone={u.active ? "ok" : "neutral"}>{u.active ? "Active" : "Disabled"}</Badge>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>
      <Card title="Audit trail" hint="The 100 most recent security-relevant events" className="mt-4">
        {audit.isPending ? (
          <Loading />
        ) : audit.isError ? (
          <ErrorNote error={audit.error} />
        ) : (
          <Table caption="Audit events" head={["When", "Who", "Action", "Detail", "Address"]}>
            {audit.data.map((e, i) => (
              <tr key={`${e.at}-${i}`}>
                <td className="whitespace-nowrap">{dateTime(e.at)}</td>
                <td>{e.actor}</td>
                <td className="font-mono text-xs">{e.action}</td>
                <td>{e.detail}</td>
                <td className="font-mono text-xs">{e.ip}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}
