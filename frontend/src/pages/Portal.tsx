import { Api, Page } from "../api";
import { Message } from "../types";
import { Form, Panel, Status, money, useAction, useLoad, when } from "../ui";

type Job = { id: string; ref: string; title: string; description: string | null; status: string; progress_percent: number; agreed_price_cents: number | null };
type Offer = { offer_id: string; expires_at: string; task: Job };

export default function Portal({ api }: { api: Api }) {
  const d = useLoad(async () => {
    const [offers, tasks, messages] = await Promise.all([api<Offer[]>("/portal/offers"), api<Job[]>("/portal/tasks"), api<Page<Message>>("/portal/messages")]);
    return { offers, tasks, messages: messages.items };
  }, [api]);
  const { run, busy, notice } = useAction();
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const post = (path: string, body: unknown, ok: string) => run(async () => { await api(path, "POST", body); await d.reload(); }, ok);
  return <>
    {notice}
    <Panel name="Job offers" action={<button className="ghost" onClick={d.reload}>Refresh</button>}>
      {d.data.offers.length === 0 && <p>No open offers.</p>}
      {d.data.offers.map(o => <div key={o.offer_id}><strong>{o.task.title}</strong><p>{o.task.description} · expires {when(o.expires_at)}</p>
        <Form submit="Accept" busy={busy} onSubmit={v => post(`/portal/offers/${o.offer_id}/respond`, { accept: true, price_cents: Math.round(Number(v.price) * 100) }, "Accepted")}>
          <input name="price" type="number" min="0.01" step="0.01" placeholder="Your price (USD)" required /></Form>
        <button className="ghost danger" onClick={() => post(`/portal/offers/${o.offer_id}/respond`, { accept: false }, "Declined")}>Decline</button></div>)}
    </Panel>
    <Panel name="Your jobs">
      {d.data.tasks.length === 0 && <p>No assigned jobs.</p>}
      {d.data.tasks.map(t => <div key={t.id}><strong>{t.title}</strong> <Status value={t.status} /><p>Ref {t.ref} · {t.progress_percent}% · {money(t.agreed_price_cents)}</p>
        <Form submit="Send update" busy={busy} onSubmit={v => post(`/portal/tasks/${t.id}/progress`, { percent: v.percent ? Number(v.percent) : null, note: v.note || null, done: v.state === "done", blocked: v.state === "blocked" }, "Update sent")}>
          <input name="percent" type="number" min="0" max="100" placeholder="% complete" /><input name="note" placeholder="Note" />
          <select name="state"><option value="progress">In progress</option><option value="blocked">Blocked</option><option value="done">Done</option></select></Form></div>)}
    </Panel>
    <Panel name="Messages">
      <div className="thread">{[...d.data.messages].reverse().map(m => <div key={m.id} className={`bubble ${m.direction === "inbound" ? "outbound" : "inbound"}`}><p>{m.body}</p><small>{when(m.created_at)}</small></div>)}</div>
      <Form submit="Send" busy={busy} onSubmit={v => post("/portal/messages", { body: v.body }, "Sent")}><input name="body" placeholder="Write a message" required /></Form>
    </Panel>
  </>;
}
