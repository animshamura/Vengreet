import { useState } from "react";
import { Api, Page } from "../api";
import { Message, Vendor } from "../types";
import { Form, Options, Panel, Status, Table, label, title, useAction, useLoad, when } from "../ui";

type Call = { id: string; vendor_id: string; task_id: string | null; purpose: string; status: string; error: string | null; created_at: string; script: string; transcript: { speaker: string; text: string }[] };

export default function Messages({ api, can }: { api: Api; can: (p: string) => boolean }) {
  const [vendorId, setVendorId] = useState("");
  const { run, busy, notice } = useAction();
  const d = useLoad(async () => {
    const [v, m, c] = await Promise.all([api<Page<Vendor>>("/vendors?limit=200"), api<Page<Message>>("/messages?limit=200"), api<Page<Call>>("/calls?limit=200")]);
    return { vendors: v.items, messages: m.items, calls: c.items };
  }, [api]);
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const { vendors, messages, calls } = d.data;
  const name = (id: string) => vendors.find(v => v.id === id)?.name || id.slice(0, 8);
  const active = vendorId || messages[0]?.vendor_id || vendors[0]?.id || "";
  const thread = messages.filter(m => m.vendor_id === active).reverse();
  const unread = (id: string) => messages.filter(m => m.vendor_id === id && m.direction === "inbound" && !m.read_at);
  const open = (id: string) => {
    setVendorId(id);
    if (unread(id).length) run(async () => { await Promise.all(unread(id).map(m => api(`/messages/${m.id}/read`, "POST"))); await d.reload(); }, "Marked as read");
  };
  return <>
    <Panel name="Messages" hint="SMS, email and portal threads" action={<button className="ghost" onClick={d.reload}>Refresh</button>}>
      {notice}
      <div className="actions">{vendors.map(v => <button key={v.id} className={v.id === active ? "primary" : "ghost"} onClick={() => open(v.id)}>{v.name}{unread(v.id).length ? ` (${unread(v.id).length})` : ""}</button>)}</div>
      <div className="thread">{thread.length ? thread.map(m => <div key={m.id} className={`bubble ${m.direction}`}>{m.subject && <strong>{m.subject}</strong>}<p>{m.body}</p><small>{m.channel} · {label(m.status)} · {when(m.created_at)}{m.error ? ` · ${m.error}` : ""}</small></div>) : <p>No messages with this vendor yet.</p>}</div>
      {can("communication:send") && active && <Form submit="Send" busy={busy} onSubmit={v => run(async () => { await api(`/vendors/${active}/messages`, "POST", { channel: v.channel, body: v.body }); await d.reload(); }, "Message recorded")}>
        <select name="channel" key={active} defaultValue={["sms", "email"].includes(vendors.find(v => v.id === active)?.preferred_channel || "") ? vendors.find(v => v.id === active)!.preferred_channel : "sms"}><Options of={["sms", "email", "portal"]} /></select>
        <input name="body" placeholder={`Message to ${name(active)}`} required />
      </Form>}
    </Panel>
    <Panel name="Voice calls" hint="Calls placed by the agent">
      <Table head={["Vendor", "Purpose", "Status", "Placed", "Transcript"]} empty="No calls yet.">
        {calls.map(c => <tr key={c.id}><td>{name(c.vendor_id)}</td><td>{title(c.purpose)}</td><td><Status value={c.status} /></td><td>{when(c.created_at)}</td><td><details><summary>View</summary>
          <p><strong>Agent:</strong> {c.script}</p>
          {c.transcript.map((line, i) => <p key={i}><strong>{title(line.speaker)}:</strong> {line.text}</p>)}
          {!c.transcript.length && <p>No reply recorded.</p>}{c.error && <p>{c.error}</p>}
        </details></td></tr>)}
      </Table>
    </Panel>
  </>;
}
