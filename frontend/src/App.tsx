import { FormEvent, useEffect, useState } from "react";

type Page = "overview" | "properties" | "work-orders" | "vendors";
type Token = { access_token: string; refresh_token: string };
type User = { full_name: string; email: string; role: string; permissions: string[] };
type Property = { id: string; address: string; city: string; state: string; postal_code: string; occupancy_status: string; property_type: string };
type Task = { id: string; title: string; status: string; priority: string; work_order_type: string; category: string | null; property_id: string | null; due_at: string | null; attention_reason: string | null; assigned_vendor_id: string | null };
type Vendor = { id: string; name: string; category: string | null; status: string; email: string | null; phone: string | null };

const API_BASE_URL = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function BrandMark() {
  return <span className="mark" aria-hidden="true">
    <svg viewBox="0 0 48 48" focusable="false">
      <path d="M9 10 24 39 39 10" />
      <path d="M15 24h6l3-8 4 16 3-8h4" />
      <circle cx="39" cy="10" r="3" />
    </svg>
  </span>;
}

const api = async <T,>(
  path: string,
  token?: Token,
  init?: RequestInit,
  onRefresh?: (token: Token) => void,
): Promise<T> => {
  const request = (accessToken?: string) => fetch(`${API_BASE_URL}/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...init?.headers,
    },
  });
  let res = await request(token?.access_token);
  if (res.status === 401 && token?.refresh_token && onRefresh) {
    const refresh = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: token.refresh_token }),
    });
    if (!refresh.ok) throw new Error("Your session has expired");
    const next = await refresh.json() as Token;
    onRefresh(next);
    res = await request(next.access_token);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
};

function Login({ onLogin }: { onLogin: (token: Token) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError("");
    try { onLogin(await api<Token>("/auth/login", undefined, { method: "POST", body: JSON.stringify({ email, password }) })); }
    catch (err) { setError(err instanceof Error ? err.message : "Unable to sign in"); }
  };
  return <main className="login-shell">
    <section className="login-brand"><BrandMark /><h1>Vengreet</h1><p>AI-assisted vendor operations for property preservation and maintenance.</p></section>
    <form className="login-card" onSubmit={submit}>
      <span className="eyebrow">Operations workspace</span><h2>Welcome back</h2>
      <label>Email<input type="email" value={email} onChange={e => setEmail(e.target.value)} required /></label>
      <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
      {error && <p className="error">{error}</p>}
      <button className="primary" type="submit">Sign in</button>
    </form>
  </main>;
}

function App() {
  const [token, setToken] = useState<Token | null>(() => {
    try {
      const raw = localStorage.getItem("vengreet_tokens");
      return raw ? JSON.parse(raw) as Token : null;
    } catch {
      localStorage.removeItem("vengreet_tokens");
      return null;
    }
  });
  const [page, setPage] = useState<Page>("overview");
  const [user, setUser] = useState<User | null>(null);
  const [properties, setProperties] = useState<Property[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    localStorage.setItem("vengreet_tokens", JSON.stringify(token));
    Promise.all([
      api<User>("/auth/me", token, undefined, setToken),
      api<{ items: Property[] }>("/properties", token, undefined, setToken),
      api<{ items: Task[] }>("/tasks", token, undefined, setToken),
      api<{ items: Vendor[] }>("/vendors", token, undefined, setToken),
    ]).then(([u, p, t, v]) => { setUser(u); setProperties(p.items); setTasks(t.items); setVendors(v.items); })
      .catch(err => setError(err.message)).finally(() => setLoading(false));
  }, [token]);

  const logout = () => { localStorage.removeItem("vengreet_tokens"); setToken(null); setUser(null); };
  const refresh = async () => {
    if (!token) return;
    const data = await api<{ items: Property[] }>("/properties", token, undefined, setToken);
    setProperties(data.items);
  };
  const createProperty = async (body: Record<string, string>) => {
    if (!token) return;
    await api<Property>("/properties", token, { method: "POST", body: JSON.stringify(body) }, setToken);
    await refresh();
  };
  const createTask = async (body: Record<string, unknown>) => {
    if (!token) return;
    await api<Task>("/tasks", token, { method: "POST", body: JSON.stringify(body) }, setToken);
    const data = await api<{ items: Task[] }>("/tasks", token, undefined, setToken);
    setTasks(data.items);
  };
  const attention = tasks.filter(t => t.attention_reason).length;
  const active = tasks.filter(t => !["completed", "cancelled"].includes(t.status)).length;

  if (!token) return <Login onLogin={setToken} />;
  if (loading) return <main className="loading">Loading operations workspace…</main>;
  if (error) return <main className="loading error">{error}<button onClick={logout}>Sign out</button></main>;

  return <div className="app-shell">
    <aside>
      <div className="brand"><BrandMark /><span>Vengreet</span></div>
      <nav>
        {(["overview", "properties", "work-orders", "vendors"] as Page[]).map(p =>
          <button key={p} className={page === p ? "active" : ""} onClick={() => setPage(p)}>
            <span>{p === "overview" ? "⌂" : p === "properties" ? "▣" : p === "work-orders" ? "✓" : "◇"}</span>
            {p.replace("-", " ").replace(/\b\w/g, c => c.toUpperCase())}
          </button>)}
      </nav>
      <div className="user"><div className="avatar">{user?.full_name.charAt(0)}</div><div><strong>{user?.full_name}</strong><small>{user?.role.replace("_", " ")}</small></div></div>
      <button className="logout" onClick={logout}>Sign out</button>
    </aside>
    <main>
      <header><div><span className="eyebrow">Vendor operations</span><h1>{page.replace("-", " ").replace(/\b\w/g, c => c.toUpperCase())}</h1></div><span className="live">● Live</span></header>
      {page === "overview" && <Overview tasks={tasks} properties={properties} vendors={vendors} active={active} attention={attention} />}
      {page === "properties" && <Properties properties={properties} onCreate={createProperty} />}
      {page === "work-orders" && <WorkOrders tasks={tasks} properties={properties} onCreate={createTask} />}
      {page === "vendors" && <Vendors vendors={vendors} />}
    </main>
  </div>;
}

function Overview({ tasks, properties, vendors, active, attention }: { tasks: Task[]; properties: Property[]; vendors: Vendor[]; active: number; attention: number }) {
  return <>
    <section className="metrics">
      <Metric label="Active work orders" value={active} detail={`${tasks.filter(t => t.status === "completed").length} completed`} />
      <Metric label="Properties" value={properties.length} detail={`${properties.filter(p => p.occupancy_status === "vacant").length} vacant`} />
      <Metric label="Active vendors" value={vendors.filter(v => v.status === "active").length} detail={`${vendors.length} total`} />
      <Metric label="Needs attention" value={attention} detail={attention ? "Human review required" : "All on track"} alert={attention > 0} />
    </section>
    <section className="panel"><div className="panel-title"><div><h2>Operations queue</h2><p>Current work orders and agent decisions</p></div></div>
      <table><thead><tr><th>Work order</th><th>Type</th><th>Property</th><th>Status</th><th>Priority</th></tr></thead>
        <tbody>{tasks.slice(0, 8).map(t => <tr key={t.id}><td><strong>{t.title}</strong><small>{t.id.slice(0, 8)}</small></td><td><span className="tag">{t.work_order_type}</span></td><td>{t.property_id ? "Linked property" : "—"}</td><td><Status value={t.status} /></td><td>{t.priority}</td></tr>)}</tbody>
      </table>
    </section>
  </>;
}

function Metric({ label, value, detail, alert }: { label: string; value: number; detail: string; alert?: boolean }) {
  return <article className={alert ? "metric alert" : "metric"}><span>{label}</span><strong>{value}</strong><small>{detail}</small></article>;
}

function Status({ value }: { value: string }) {
  return <span className={`status ${value}`}>{value.replace("_", " ")}</span>;
}

function Properties({ properties, onCreate }: { properties: Property[]; onCreate: (body: Record<string,string>) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const fd = new FormData(e.currentTarget);
    await onCreate(Object.fromEntries(fd.entries()) as Record<string,string>);
    setOpen(false);
  };
  return <section className="panel"><div className="panel-title"><div><h2>Property registry</h2><p>Addresses, occupancy and access context</p></div><button className="primary" onClick={() => setOpen(true)}>+ Add property</button></div>
    {open && <form className="form-grid" onSubmit={submit}><input name="address" placeholder="Street address" required /><input name="city" placeholder="City" required /><input name="state" placeholder="State" required /><input name="postal_code" placeholder="Postal code" required /><select name="property_type"><option value="single_family">Single family</option><option value="multi_family">Multi family</option><option value="condo">Condo</option><option value="commercial">Commercial</option></select><select name="occupancy_status"><option value="unknown">Unknown occupancy</option><option value="occupied">Occupied</option><option value="vacant">Vacant</option></select><button className="primary">Save property</button></form>}
    <table><thead><tr><th>Address</th><th>Type</th><th>Occupancy</th><th>Location</th></tr></thead><tbody>{properties.map(p => <tr key={p.id}><td><strong>{p.address}</strong></td><td>{p.property_type.replace("_", " ")}</td><td><Status value={p.occupancy_status} /></td><td>{p.city}, {p.state} {p.postal_code}</td></tr>)}</tbody></table>
  </section>;
}

function WorkOrders({ tasks, properties, onCreate }: { tasks: Task[]; properties: Property[]; onCreate: (body: Record<string,unknown>) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const fd = new FormData(e.currentTarget);
    await onCreate({ title: fd.get("title"), description: fd.get("description"), property_id: fd.get("property_id"), work_order_type: fd.get("work_order_type"), category: fd.get("category"), priority: fd.get("priority"), agent_managed: true });
    setOpen(false);
  };
  return <section className="panel"><div className="panel-title"><div><h2>Work orders</h2><p>Preservation and maintenance jobs managed by the agent</p></div><button className="primary" onClick={() => setOpen(true)}>+ Create work order</button></div>
    {open && <form className="form-grid" onSubmit={submit}><input name="title" placeholder="Work order title" required /><input name="description" placeholder="Scope of work" /><select name="property_id" required><option value="">Select property</option>{properties.map(p => <option value={p.id} key={p.id}>{p.address}</option>)}</select><select name="work_order_type"><option value="maintenance">Maintenance</option><option value="preservation">Preservation</option></select><select name="category"><option value="plumbing">Plumbing</option><option value="electrical">Electrical</option><option value="hvac">HVAC</option><option value="locksmith">Locksmith</option><option value="general">General</option></select><select name="priority"><option value="normal">Normal</option><option value="urgent">Urgent</option></select><button className="primary">Dispatch agent</button></form>}
    <table><thead><tr><th>Work order</th><th>Type</th><th>Property</th><th>Status</th><th>Attention</th></tr></thead><tbody>{tasks.map(t => <tr key={t.id}><td><strong>{t.title}</strong><small>{t.category || "general"}</small></td><td><span className="tag">{t.work_order_type}</span></td><td>{properties.find(p => p.id === t.property_id)?.address || "—"}</td><td><Status value={t.status} /></td><td>{t.attention_reason || "—"}</td></tr>)}</tbody></table>
  </section>;
}

function Vendors({ vendors }: { vendors: Vendor[] }) {
  return <section className="panel"><div className="panel-title"><div><h2>Vendor registry</h2><p>Eligibility, compliance and performance</p></div></div><table><thead><tr><th>Vendor</th><th>Category</th><th>Contact</th><th>Status</th></tr></thead><tbody>{vendors.map(v => <tr key={v.id}><td><strong>{v.name}</strong></td><td>{v.category || "General"}</td><td>{v.email || v.phone || "—"}</td><td><Status value={v.status} /></td></tr>)}</tbody></table></section>;
}

export default App;
