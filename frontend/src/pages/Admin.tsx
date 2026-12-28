import { Api, Page } from "../api";
import { User } from "../types";
import { Form, Options, Panel, Status, Table, title, useAction, useLoad, when } from "../ui";

type Can = (p: string) => boolean;
type Alert = { id: string; kind: string; severity: string; message: string; status: string; created_at: string };
type Policy = Record<string, string | number | boolean>;

export function Alerts({ api, can }: { api: Api; can: Can }) {
  const d = useLoad(() => api<Page<Alert>>("/monitoring/alerts?status=all&limit=200").then(r => r.items), [api]);
  const { run, busy, notice } = useAction();
  const post = (path: string, ok: string) => run(async () => { await api(path, "POST"); await d.reload(); }, ok);
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  return <Panel name="Monitoring alerts" hint="Vendor and task issues" action={can("monitoring:manage") && <button className="primary" disabled={busy} onClick={() => post("/monitoring/run", "Monitoring pass finished")}>Run monitoring now</button>}>
    {notice}
    <Table head={["Alert", "Severity", "Status", "Raised", ""]} empty="No alerts.">
      {d.data.map(a => <tr key={a.id}><td><strong>{a.message}</strong><small>{title(a.kind)}</small></td><td>{a.severity}</td><td><Status value={a.status} /></td><td>{when(a.created_at)}</td>
        <td><div className="actions">{can("monitoring:manage") && a.status !== "resolved" && <>
          {a.status === "open" && <button className="ghost" onClick={() => post(`/monitoring/alerts/${a.id}/acknowledge`, "Acknowledged")}>Acknowledge</button>}
          <button className="ghost" onClick={() => post(`/monitoring/alerts/${a.id}/resolve`, "Resolved")}>Resolve</button>
          {["doc_expired", "doc_expiring", "no_response"].includes(a.kind) && can("communication:send") && <button className="ghost" onClick={() => post(`/monitoring/alerts/${a.id}/remind-vendor`, "Reminder recorded")}>Remind vendor</button>}
        </>}</div></td></tr>)}
    </Table>
  </Panel>;
}

export function Settings({ api, can }: { api: Api; can: Can }) {
  const d = useLoad(() => api<Policy>("/automation/policy"), [api]);
  const { run, busy, notice } = useAction();
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const policy = d.data, editable = can("automation:manage");
  const save = async (form: HTMLFormElement) => {
    const body = Object.fromEntries(Object.entries(policy).filter(([k]) => form.elements.namedItem(k)).map(([k, old]) => {
      const el = form.elements.namedItem(k) as HTMLInputElement;
      if (typeof old === "boolean") return [k, el.checked];
      if (k === "max_auto_budget_cents") return [k, Math.round(Number(el.value) * 100)];
      return [k, typeof old === "number" ? Number(el.value) : el.value];
    }));
    await run(async () => { await api("/automation/policy", "PUT", body); await d.reload(); });
  };
  return <Panel name="Automation settings" hint="Limits the agent must stay inside">
    {notice}
    <form className="settings" onSubmit={e => { e.preventDefault(); save(e.currentTarget); }}>
      {Object.entries(policy).map(([k, v]) => <label key={k}>{k === "max_auto_budget_cents" ? "Max Auto Budget (USD)" : title(k)}
        {typeof v === "boolean" ? <input type="checkbox" name={k} defaultChecked={v} disabled={!editable} />
          : <input name={k} type={typeof v === "number" ? "number" : "text"} defaultValue={k === "max_auto_budget_cents" ? Number(v) / 100 : v} step={k === "max_auto_budget_cents" ? "0.01" : undefined} disabled={!editable} required />}</label>)}
      {editable && <button className="primary" disabled={busy}>Save settings</button>}
    </form>
  </Panel>;
}

export function Users({ api, can, me }: { api: Api; can: Can; me: string }) {
  const d = useLoad(() => api<Page<User>>("/users?limit=200").then(r => r.items), [api]);
  const { run, busy, notice } = useAction();
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const roles = ["operations_manager", "vendor_manager", "finance_manager", "compliance_officer", "qc_inspector", "auditor", "company_admin"];
  return <Panel name="Users" hint="Staff accounts and roles">
    {notice}
    {can("user:manage") && <Form submit="Add user" busy={busy} onSubmit={v => run(async () => { await api("/users", "POST", v); await d.reload(); }, "User added")}>
      <input name="full_name" placeholder="Full name" required /><input name="email" type="email" placeholder="Email" required /><input name="password" type="password" placeholder="Password (12+ characters)" minLength={12} required /><select name="role"><Options of={roles} /></select>
    </Form>}
    <Table head={["Name", "Email", "Role", "Active", ""]} empty="No users.">
      {d.data.map(u => <tr key={u.id}><td>{u.full_name}</td><td>{u.email}</td><td>{title(u.role)}</td><td>{u.is_active ? "Yes" : "No"}</td>
        <td>{can("user:manage") && u.id !== me && <button className="ghost" onClick={() => run(async () => { await api(`/users/${u.id}`, "PATCH", { is_active: !u.is_active }); await d.reload(); })}>{u.is_active ? "Deactivate" : "Activate"}</button>}</td></tr>)}
    </Table>
  </Panel>;
}
