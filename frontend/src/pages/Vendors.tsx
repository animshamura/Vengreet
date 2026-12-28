import { useState } from "react";
import { Api, Page } from "../api";
import { Vendor } from "../types";
import { Form, Options, Panel, Status, Table, label, useAction, useLoad } from "../ui";

type Doc = { id: string; doc_type: string; reference: string | null; expires_on: string | null; file_name: string | null };

export default function Vendors({ api, can }: { api: Api; can: (p: string) => boolean }) {
  const [editing, setEditing] = useState<Vendor | "new" | null>(null);
  const { run, busy, notice } = useAction();
  const d = useLoad(() => api<Page<Vendor>>("/vendors?limit=200").then(r => r.items), [api]);
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const current = editing && editing !== "new" ? d.data.find(v => v.id === editing.id) || editing : null;
  const save = (v: Record<string, string>) => run(async () => {
    const body = Object.fromEntries(Object.entries(v).map(([k, x]) => [k, x || null]));
    await api(current ? `/vendors/${current.id}` : "/vendors", current ? "PATCH" : "POST", body);
    await d.reload(); setEditing(null);
  });
  const statuses = ["active", "prospect", ...(can("vendor:suspend") ? ["suspended", "terminated"] : [])];
  if (current && !statuses.includes(current.status)) statuses.push(current.status);
  return <>
    <Panel name="Vendor registry" hint="Contacts, channels and compliance" action={can("vendor:manage") && <button className="primary" onClick={() => setEditing("new")}>+ Add vendor</button>}>
      {notice}
      {editing && <div key={current?.id || "new"}><Form submit={current ? "Save changes" : "Add vendor"} busy={busy} onSubmit={save}>
        <input name="name" placeholder="Company name" defaultValue={current?.name} required />
        <input name="category" placeholder="Category, e.g. plumbing" defaultValue={current?.category || ""} />
        <input name="contact_name" placeholder="Contact name" defaultValue={current?.contact_name || ""} />
        <input name="email" type="email" placeholder="Email" defaultValue={current?.email || ""} />
        <input name="phone" placeholder="Phone, e.g. +15550100001" defaultValue={current?.phone || ""} />
        <select name="preferred_channel" defaultValue={current?.preferred_channel || "sms"}><Options of={["sms", "voice", "email", "portal"]} /></select>
        <select name="status" defaultValue={current?.status || "active"}><Options of={statuses} /></select>
      </Form><button className="ghost" onClick={() => setEditing(null)}>Close</button></div>}
      <Table head={["Vendor", "Category", "Contact", "Prefers", "Status"]} empty="No vendors yet.">
        {d.data.map(v => <tr key={v.id}><td>{can("vendor:manage") ? <button className="link" onClick={() => setEditing(v)}>{v.name}</button> : v.name}
          {v.opted_out_channels.length > 0 && <small>Opted out: {v.opted_out_channels.join(", ")}</small>}</td>
          <td>{v.category || "General"}</td><td>{v.email || v.phone || "—"}</td><td>{label(v.preferred_channel)}</td><td><Status value={v.status} /></td></tr>)}
      </Table>
    </Panel>
    {current && <VendorExtras key={current.id} vendor={current} api={api} can={can} onChange={d.reload} />}
  </>;
}

function VendorExtras({ vendor, api, can, onChange }: { vendor: Vendor; api: Api; can: (p: string) => boolean; onChange: () => Promise<unknown> }) {
  const docs = useLoad(() => api<Doc[]>(`/vendors/${vendor.id}/documents`), [api, vendor.id]);
  const { run, busy, notice } = useAction();
  const upload = (docId: string, file: File) => run(async () => {
    const body = new FormData(); body.append("file", file);
    await api(`/vendors/${vendor.id}/documents/${docId}/file`, "PUT", body); await docs.reload();
  }, "File uploaded");
  const download = (x: Doc) => run(async () => {
    const url = URL.createObjectURL(await api<Blob>(`/vendors/${vendor.id}/documents/${x.id}/file`, "GET", undefined, "blob"));
    const a = document.createElement("a"); a.href = url; a.download = x.file_name || "document"; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, "Download started");
  return <Panel name={`${vendor.name}: documents and portal`}>
    {notice}
    <Table head={["Document", "Reference", "Expires", "File", ""]} empty="No documents recorded.">
      {(docs.data || []).map(x => <tr key={x.id}><td>{x.doc_type}</td><td>{x.reference || "—"}</td><td>{x.expires_on || "—"}</td>
        <td>{x.file_name && <button className="link" onClick={() => download(x)}>{x.file_name}</button>}
          {can("vendor:manage") && <input type="file" accept=".pdf,.png,.jpg,.jpeg" aria-label={`Upload file for ${x.doc_type}`} onChange={e => { const f = e.target.files?.[0]; if (f) upload(x.id, f); e.target.value = ""; }} />}</td>
        <td>{can("vendor:manage") && <button className="ghost danger" onClick={() => run(async () => { await api(`/vendors/${vendor.id}/documents/${x.id}`, "DELETE"); await docs.reload(); }, "Removed")}>Remove</button>}</td></tr>)}
    </Table>
    {can("vendor:manage") && <Form submit="Add document" busy={busy} onSubmit={v => run(async () => { await api(`/vendors/${vendor.id}/documents`, "POST", { doc_type: v.doc_type, reference: v.reference || null, expires_on: v.expires_on || null }); await docs.reload(); })}>
      <input name="doc_type" placeholder="Document type, e.g. insurance" required /><input name="reference" placeholder="Reference" /><input name="expires_on" type="date" aria-label="Expiry date" />
    </Form>}
    {can("vendor:manage") && !vendor.has_portal_login && <><h3>Create portal login</h3>
      <Form submit="Create login" busy={busy} onSubmit={v => run(async () => { await api(`/vendors/${vendor.id}/portal-user`, "POST", v); await onChange(); }, "Portal login created")}>
        <input name="full_name" placeholder="Full name" required /><input name="email" type="email" placeholder="Login email" required /><input name="password" type="password" placeholder="Password (12+ characters)" minLength={12} required />
      </Form></>}
  </Panel>;
}
