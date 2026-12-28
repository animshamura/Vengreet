import { Api } from "../api";
import { Form, Panel, Table, useAction, useLoad, when } from "../ui";

type Org = { id: string; name: string; slug: string; is_active: boolean; created_at: string };

export default function Organizations({ api }: { api: Api }) {
  const d = useLoad(() => api<Org[]>("/organizations"), [api]);
  const { run, busy, notice } = useAction();
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  return <Panel name="Organizations" hint="Each company sees only its own data">
    {notice}
    <Form submit="Create organization" busy={busy} onSubmit={v => run(async () => { await api("/organizations", "POST", v); await d.reload(); }, "Organization created")}>
      <input name="name" placeholder="Company name" minLength={2} required />
      <input name="slug" placeholder="Short ID, e.g. acme" pattern="[a-z0-9][a-z0-9\-]{1,98}" title="Lowercase letters, numbers and hyphens" required />
      <input name="admin_full_name" placeholder="Admin full name" required />
      <input name="admin_email" type="email" placeholder="Admin email" required />
      <input name="admin_password" type="password" placeholder="Admin password (12+ characters)" minLength={12} required />
    </Form>
    <Table head={["Name", "Short ID", "Created"]} empty="No organizations yet.">
      {d.data.map(o => <tr key={o.id}><td>{o.name}</td><td>{o.slug}</td><td>{when(o.created_at)}</td></tr>)}
    </Table>
  </Panel>;
}
