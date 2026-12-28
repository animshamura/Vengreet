import { Api, Page } from "../api";
import { Task, Vendor } from "../types";
import { Form, Panel, Status, Table, money, useAction, useLoad } from "../ui";

type Invoice = { id: string; vendor_id: string; task_id: string; amount_cents: number; agreed_price_cents: number | null; reference: string | null; status: string; payment_reference: string | null };

export default function Invoices({ api, can }: { api: Api; can: (p: string) => boolean }) {
  const { run, busy, notice } = useAction();
  const d = useLoad(async () => {
    const [i, t, v] = await Promise.all([api<Invoice[]>("/invoices"), api<Page<Task>>("/tasks?status=completed&limit=200"), api<Page<Vendor>>("/vendors?limit=200")]);
    return { invoices: i, tasks: t.items, vendors: v.items };
  }, [api]);
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const { invoices, tasks, vendors } = d.data;
  const post = (path: string, body: unknown, ok: string) => run(async () => { await api(path, "POST", body); await d.reload(); }, ok);
  const open = tasks.filter(t => t.assigned_vendor_id && !invoices.some(i => i.task_id === t.id));
  return <Panel name="Invoices and payments" hint="Records approvals and payments. No money is moved by Vengreet.">
    {notice}
    {can("invoice:manage") && <Form submit="Record invoice" busy={busy} onSubmit={v => post("/invoices", { task_id: v.task_id, amount_cents: Math.round(Number(v.amount) * 100), reference: v.reference || null }, "Invoice recorded")}>
      <select name="task_id" required><option value="">Completed work order…</option>{open.map(t => <option key={t.id} value={t.id}>{t.title} (agreed {money(t.agreed_price_cents)})</option>)}</select>
      <input name="amount" type="number" min="0.01" step="0.01" placeholder="Amount (USD)" required />
      <input name="reference" placeholder="Vendor invoice number" />
    </Form>}
    <Table head={["Work order", "Vendor", "Amount", "Status", ""]} empty="No invoices yet.">
      {invoices.map(i => <tr key={i.id}>
        <td>{tasks.find(t => t.id === i.task_id)?.title || i.task_id.slice(0, 8)}<small>{i.reference}</small></td>
        <td>{vendors.find(v => v.id === i.vendor_id)?.name || i.vendor_id.slice(0, 8)}</td>
        <td>{money(i.amount_cents)}{i.agreed_price_cents != null && i.amount_cents > i.agreed_price_cents && <small>Above agreed {money(i.agreed_price_cents)}</small>}</td>
        <td><Status value={i.status} />{i.payment_reference && <small>{i.payment_reference}</small>}</td>
        <td>{can("payment:approve") && i.status === "submitted" && <div className="actions">
            <button className="primary" disabled={busy} onClick={() => post(`/invoices/${i.id}/approve`, undefined, "Approved")}>Approve</button>
            <button className="ghost danger" disabled={busy} onClick={() => post(`/invoices/${i.id}/reject`, undefined, "Rejected")}>Reject</button></div>}
          {can("payment:approve") && i.status === "approved" && <Form submit="Mark paid" busy={busy} onSubmit={v => post(`/invoices/${i.id}/pay`, v, "Marked as paid")}>
            <input name="payment_reference" placeholder="Payment reference" required /></Form>}</td>
      </tr>)}
    </Table>
  </Panel>;
}
