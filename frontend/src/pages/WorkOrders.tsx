import { useState } from "react";
import { Api, Page } from "../api";
import { Property, Task, Vendor } from "../types";
import { Form, Options, Panel, Status, Table, label, money, useAction, useLoad, when } from "../ui";

type Offer = { id: string; vendor_id: string; status: string; channel: string; price_cents: number | null; sent_at: string };
type Detail = { task: Task; monitor: { health: string }; offers: Offer[]; timeline: { id: string; summary: string; actor_type: string; created_at: string }[] };
type Candidates = { ranked: { vendor_id: string; name: string; score: number; channel: string; reasons: string[] }[]; excluded: { vendor_id: string; name: string; reason: string }[] };

export default function WorkOrders({ api, can }: { api: Api; can: (p: string) => boolean }) {
  const [selected, setSelected] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const { run, busy, notice } = useAction();
  const list = useLoad(async () => {
    const [tasks, properties, vendors] = await Promise.all([
      api<Page<Task>>("/tasks?limit=200"), api<Page<Property>>("/properties?limit=200"), api<Page<Vendor>>("/vendors?limit=200")]);
    return { tasks: tasks.items, properties: properties.items, vendors: vendors.items };
  }, [api]);
  if (!list.data) return <p>{list.error || "Loading…"}</p>;
  const { tasks, properties, vendors } = list.data;
  const create = (v: Record<string, string>) => run(async () => {
    const t = await api<Task>("/tasks", "POST", { ...v, budget_cents: v.budget ? Math.round(Number(v.budget) * 100) : null, budget: undefined, agent_managed: true });
    await list.reload(); setSelected(t.id); setCreating(false);
  }, "Work order created and dispatched");

  return <>
    <Panel name="Work orders" hint="Select a work order to act on it" action={can("workorder:manage") && <button className="primary" onClick={() => setCreating(!creating)}>+ Create work order</button>}>
      {notice}
      {creating && <Form submit="Dispatch agent" busy={busy} onSubmit={create}>
        <input name="title" placeholder="Work order title" required />
        <input name="description" placeholder="Scope of work" />
        <select name="property_id" required><option value="">Select property</option>{properties.map(p => <option value={p.id} key={p.id}>{p.address}</option>)}</select>
        <select name="work_order_type"><Options of={["maintenance", "preservation"]} /></select>
        <select name="category"><Options of={["plumbing", "electrical", "hvac", "locksmith", "general"]} /></select>
        <select name="priority"><Options of={["normal", "urgent"]} /></select>
        <input name="budget" type="number" min="0" step="0.01" placeholder="Budget (USD)" aria-label="Budget in US dollars" />
      </Form>}
      <Table head={["Work order", "Property", "Budget", "Status", "Attention"]} empty="No work orders yet.">
        {tasks.map(t => <tr key={t.id} className={selected === t.id ? "selected" : ""}>
          <td><button className="link" onClick={() => setSelected(t.id)}>{t.title}</button><small>{t.category || "general"}</small></td>
          <td>{properties.find(p => p.id === t.property_id)?.address || "—"}</td>
          <td>{money(t.budget_cents)}</td><td><Status value={t.status} /></td><td>{t.attention_reason || "—"}</td></tr>)}
      </Table>
    </Panel>
    {selected && <TaskDetail key={selected} id={selected} api={api} can={can} vendors={vendors} onChange={list.reload} />}
  </>;
}

function TaskDetail({ id, api, can, vendors, onChange }: { id: string; api: Api; can: (p: string) => boolean; vendors: Vendor[]; onChange: () => Promise<unknown> }) {
  const d = useLoad(() => api<Detail>(`/tasks/${id}`), [api, id]);
  const { run, busy, notice } = useAction();
  const [vendorId, setVendorId] = useState("");
  const [ranking, setRanking] = useState<Candidates | null>(null);
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const { task, offers, timeline, monitor } = d.data;
  const act = (path: string, body: unknown, ok: string) => run(async () => { await api(`/tasks/${id}/${path}`, "POST", body); await Promise.all([d.reload(), onChange()]); }, ok);
  const name = (v: string) => vendors.find(x => x.id === v)?.name || v.slice(0, 8);
  const closed = ["completed", "cancelled"].includes(task.status);
  const assignable = ["open", "offered", "pending_approval"].includes(task.status);
  const working = ["assigned", "in_progress", "pending_review"].includes(task.status);
  const manage = can("assignment:manage");

  return <Panel name={task.title} hint={`Ref ${task.id.slice(0, 8)} · ${label(monitor.health)} · ${task.progress_percent}% · agreed ${money(task.agreed_price_cents)}`}
    action={<button className="ghost" onClick={() => { d.reload(); onChange(); }}>Refresh</button>}>
    {notice}
    <div className="actions">
      {manage && task.status === "open" && <button className="primary" disabled={busy} onClick={() => act("dispatch", undefined, "Dispatch run")}>Dispatch agent</button>}
      {manage && working && <><button className="ghost" disabled={busy} onClick={() => act("checkin", undefined, "Check-in requested")}>Send check-in</button>
        <button className="primary" disabled={busy} onClick={() => act("complete", {}, "Marked complete")}>Complete</button></>}
      {manage && task.attention_reason && <button className="ghost" disabled={busy} onClick={() => act("clear-attention", undefined, "Flag cleared")}>Clear flag</button>}
      {manage && !closed && <button className="ghost" onClick={() => run(async () => setRanking(await api<Candidates>(`/tasks/${id}/candidates`)), "Ranking loaded")}>Who is eligible?</button>}
      {can("workorder:manage") && !closed && <button className="ghost danger" disabled={busy} onClick={() => act("cancel", undefined, "Cancelled")}>Cancel work order</button>}
    </div>
    {manage && assignable && <div className="actions">
      <select value={vendorId} onChange={e => setVendorId(e.target.value)} aria-label="Vendor to assign"><option value="">Assign a vendor manually…</option>{vendors.filter(v => v.status === "active").map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select>
      <button className="ghost" disabled={!vendorId || busy} onClick={() => act("assign", { vendor_id: vendorId }, "Vendor assigned")}>Assign</button>
    </div>}
    {ranking && <><h3>Eligible vendors</h3>
    <Table head={["Order", "Vendor", "Score", "Channel", "Why"]} empty="No vendor is eligible right now.">
      {ranking.ranked.map((r, i) => <tr key={r.vendor_id}><td>{i + 1}</td><td>{r.name}</td><td>{r.score}</td><td>{r.channel}</td><td>{r.reasons.join(" · ")}</td></tr>)}
    </Table>
    <h3>Not eligible</h3>
    <Table head={["Vendor", "Reason"]} empty="No vendor was excluded.">
      {ranking.excluded.map(r => <tr key={r.vendor_id}><td>{r.name}</td><td>{r.reason}</td></tr>)}
    </Table></>}
    <h3>Offers</h3>
    <Table head={["Vendor", "Channel", "Quote", "Status", ""]} empty="No offers sent.">
      {offers.map(o => <tr key={o.id}><td>{name(o.vendor_id)}</td><td>{o.channel}</td><td>{money(o.price_cents)}</td><td><Status value={o.status} /></td>
        <td>{task.status === "pending_approval" && o.status === "accepted" && can("approval:decide") &&
          <button className="primary" disabled={busy} onClick={() => act("approve", { offer_id: o.id }, "Approved and assigned")}>Approve</button>}</td></tr>)}
    </Table>
    <h3>Timeline</h3>
    <ol className="timeline">{timeline.map(e => <li key={e.id}><span>{e.summary}</span><small>{e.actor_type} · {when(e.created_at)}</small></li>)}</ol>
  </Panel>;
}
