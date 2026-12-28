import { FormEvent, ReactNode, useCallback, useEffect, useState } from "react";

export const label = (s: string) => s.replace(/_/g, " ");
export const title = (s: string) => label(s).replace(/-/g, " ").replace(/\b\w/g, c => c.toUpperCase());
export const money = (c: number | null) => c == null ? "—" : `$${(c / 100).toLocaleString()}`;
export const when = (s: string | null) => s ? new Date(/Z|[+-]\d\d:\d\d$/.test(s) ? s : s + "Z").toLocaleString() : "—";
export const Status = ({ value }: { value: string }) => <span className={`status ${value}`}>{label(value)}</span>;

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const reload = useCallback(() => fn().then(d => { setData(d); setError(""); }).catch(e => setError(e.message)), deps);
  useEffect(() => { setData(null); reload(); }, [reload]);
  return { data, error, reload };
}

/** Runs an action and reports the outcome instead of failing silently. */
export function useAction() {
  const [note, setNote] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<unknown>, ok = "Saved") => {
    setBusy(true); setNote(null);
    try { await fn(); setNote({ text: ok }); return true; }
    catch (e) { setNote({ text: e instanceof Error ? e.message : "Something went wrong", bad: true }); return false; }
    finally { setBusy(false); }
  };
  const notice = note && <p role="status" className={note.bad ? "notice bad" : "notice"}>{note.text}</p>;
  return { run, busy, notice };
}

export function Panel({ name, hint, action, children }: { name: string; hint?: string; action?: ReactNode; children: ReactNode }) {
  return <section className="panel stack"><div className="panel-title"><div><h2>{name}</h2>{hint && <p>{hint}</p>}</div>{action}</div>{children}</section>;
}

export function Table({ head, children, empty }: { head: string[]; children: ReactNode[]; empty: string }) {
  return <div className="scroll"><table><thead><tr>{head.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
    <tbody>{children.length ? children : <tr><td colSpan={head.length}>{empty}</td></tr>}</tbody></table></div>;
}

export function Form({ onSubmit, submit, children, busy }: { onSubmit: (v: Record<string, string>) => Promise<boolean>; submit: string; children: ReactNode; busy?: boolean }) {
  const handle = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const values = Object.fromEntries(new FormData(form).entries()) as Record<string, string>;
    if (await onSubmit(values)) form.reset();
  };
  return <form className="form-grid" onSubmit={handle}>{children}<button className="primary" disabled={busy}>{submit}</button></form>;
}

export const Options = ({ of }: { of: string[] }) => <>{of.map(o => <option key={o} value={o}>{title(o)}</option>)}</>;
