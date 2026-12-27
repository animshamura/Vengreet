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
    <section className="login-brand">
      <div className="login-brand-top"><BrandMark /><span>VENGREET</span></div>
      <div className="login-brand-copy">
        <span className="login-kicker">THE OPERATIONS SIGNAL</span>
        <h1>Move every<br /><em>vendor job</em><br />forward.</h1>
        <p>AI-assisted dispatch, clear accountability, and one live view of every property and work order.</p>
      </div>
      <div className="login-capabilities">
        <span><i>01</i> Intelligent dispatch</span>
        <span><i>02</i> Live task control</span>
        <span><i>03</i> Human oversight</span>
      </div>
      <div className="login-visual" aria-hidden="true">
        <div className="property-map">
          <span className="map-label label-property">PRESERVE</span>
          <span className="map-label label-vendor">MATCH</span>
          <span className="map-label label-work">MAINTAIN</span>
          <svg className="property-network" viewBox="0 0 420 420" focusable="false">
          <defs>
            <linearGradient id="property-route" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#00f5d4" />
              <stop offset=".55" stopColor="#7c3cff" />
              <stop offset="1" stopColor="#ff3d71" />
            </linearGradient>
            <filter id="property-glow">
              <feGaussianBlur stdDeviation="5" result="blur" />
              <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>
          <g className="map-grid">
            <path d="M20 85H400M20 145H400M20 205H400M20 265H400M20 325H400" />
            <path d="M85 20V400M145 20V400M205 20V400M265 20V400M325 20V400" />
          </g>
          <path className="dispatch-route route-a" d="M210 210 C145 190 112 132 62 82" />
          <path className="dispatch-route route-b" d="M210 210 C264 164 308 128 358 82" />
          <path className="dispatch-route route-c" d="M210 210 C264 266 309 306 358 348" />
          <path className="dispatch-route route-d" d="M210 210 C146 262 108 304 62 348" />
          <g className="vendor-pin pin-a">
            <circle cx="62" cy="82" r="25" />
            <path d="M50 84h24l-4-10h-16zM54 84v8h16v-8M58 92v-8h8v8" />
          </g>
          <g className="vendor-pin pin-b">
            <circle cx="358" cy="82" r="25" />
            <path d="M346 84h24l-4-10h-16zM350 84v8h16v-8M354 92v-8h8v8" />
          </g>
          <g className="vendor-pin pin-c">
            <circle cx="358" cy="348" r="25" />
            <path d="M346 350h24l-4-10h-16zM350 350v8h16v-8M354 358v-8h8v8" />
          </g>
          <g className="vendor-pin pin-d">
            <circle cx="62" cy="348" r="25" />
            <path d="M50 350h24l-4-10h-16zM54 350v8h16v-8M58 358v-8h8v8" />
          </g>
          <g className="property-building">
            <circle cx="210" cy="210" r="72" />
            <path className="property-roof" d="M170 206 210 171l40 35" />
            <path d="M178 201v50h64v-50M194 251v-29h18v29M202 192h16" />
            <path className="property-window" d="M184 216h11v11h-11zM225 216h11v11h-11z" />
            <path className="inspection-sweep" d="M164 235h92" />
          </g>
          <g className="dispatch-bead">
            <circle r="6" />
            <animateMotion dur="4.2s" repeatCount="indefinite" path="M210 210 C145 190 112 132 62 82" />
          </g>
          <g className="dispatch-bead bead-two">
            <circle r="6" />
            <animateMotion dur="5.1s" begin="-2.4s" repeatCount="indefinite" path="M210 210 C264 164 308 128 358 82" />
          </g>
        </svg>
        <div className="work-order-chip">
          <span className="chip-icon">✓</span>
          <div><small>PRESERVATION ORDER</small><strong>Vendor dispatched</strong></div>
          <span className="chip-status">LIVE</span>
        </div>
        <div className="vendor-score vendor-score-a"><b>92</b><span>Vendor fit</span></div>
        <div className="vendor-score vendor-score-b"><b>87</b><span>Capacity</span></div>
        <div className="preservation-stage">
          <span className="stage-node stage-active"><i>1</i>Inspect</span>
          <span className="stage-line" />
          <span className="stage-node stage-match"><i>2</i>Match</span>
          <span className="stage-line" />
          <span className="stage-node stage-maintain"><i>3</i>Maintain</span>
        </div>
      </div>
      </div>
    </section>
    <section className="login-panel">
      <div className="login-mobile-brand"><BrandMark /><span>VENGREET</span></div>
      <form className="login-card" onSubmit={submit}>
        <div className="login-card-heading">
          <span className="eyebrow">Secure operations access</span>
          <h2>Welcome back</h2>
          <p>Sign in to manage your properties, vendors, and work orders.</p>
        </div>
        <label>Email address<span className="input-wrap"><span className="input-icon">@</span><input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@company.com" required /></span></label>
        <label>Password<span className="input-wrap"><span className="input-icon">⌑</span><input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter your password" required /></span></label>
        {error && <p className="error"><span>!</span>{error}</p>}
        <button className="primary login-submit" type="submit"><span>Enter workspace</span><b>→</b></button>
        <div className="login-security"><span>●</span> Protected by encrypted sessions and role-based access</div>
      </form>
      <div className="login-footer"><span>Vengreet Operations</span><span>AI-assisted · Human-controlled</span></div>
    </section>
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
  const completed = tasks.filter(t => t.status === "completed").length;
  const urgent = tasks.filter(t => t.priority === "urgent").length;
  const openTasks = tasks.filter(t => !["completed", "cancelled"].includes(t.status));
  const recentTasks = [...tasks].slice(0, 5);

  return <>
    <section className="overview-hero">
      <div>
        <span className="hero-kicker">VENGREET SIGNAL</span>
        <h2>Every job.<br /><em>One clear view.</em></h2>
        <p>Monitor dispatch, property coverage, and vendor activity from one live operations surface.</p>
      </div>
      <div className="signal-orbit" aria-hidden="true">
        <span className="orbit-ring ring-one" />
        <span className="orbit-ring ring-two" />
        <span className="signal-core"><BrandMark /></span>
        <span className="signal-dot dot-one" />
        <span className="signal-dot dot-two" />
        <span className="signal-dot dot-three" />
      </div>
    </section>
    <section className="metrics">
      <Metric label="Active work orders" value={active} detail={`${completed} completed`} />
      <Metric label="Properties" value={properties.length} detail={`${properties.filter(p => p.occupancy_status === "vacant").length} vacant`} />
      <Metric label="Active vendors" value={vendors.filter(v => v.status === "active").length} detail={`${vendors.length} total`} />
      <Metric label="Needs attention" value={attention} detail={attention ? "Human review required" : "All on track"} alert={attention > 0} />
    </section>
    <section className="dashboard-grid">
      <section className="panel operations-panel">
        <div className="panel-title"><div><h2>Operations queue</h2><p>Current work orders and agent decisions</p></div><span className="panel-count">{openTasks.length} open</span></div>
      <table><thead><tr><th>Work order</th><th>Type</th><th>Property</th><th>Status</th><th>Priority</th></tr></thead>
        <tbody>{tasks.slice(0, 8).map(t => <tr key={t.id}><td><strong>{t.title}</strong><small>{t.id.slice(0, 8)}</small></td><td><span className="tag">{t.work_order_type}</span></td><td>{t.property_id ? "Linked property" : "—"}</td><td><Status value={t.status} /></td><td>{t.priority}</td></tr>)}</tbody>
      </table>
      </section>
      <aside className="insights-panel">
        <div className="insight-heading"><span>Operations pulse</span><strong>{urgent ? `${urgent} urgent` : "Stable"}</strong></div>
        <div className="pulse-bars" aria-hidden="true">
          {[38, 58, 44, 72, 61, 88, 68, 94, 76, 100].map((height, i) => <span key={i} style={{ height: `${height}%` }} />)}
        </div>
        <div className="insight-stats">
          <div><span>Open</span><strong>{openTasks.length}</strong></div>
          <div><span>Completed</span><strong>{completed}</strong></div>
          <div><span>Vendors</span><strong>{vendors.length}</strong></div>
        </div>
      </aside>
    </section>
    <section className="panel activity-panel">
      <div className="panel-title"><div><h2>Recent activity</h2><p>Latest work-order movement across the network</p></div></div>
      <div className="activity-list">
        {recentTasks.length ? recentTasks.map((task, index) =>
          <div className="activity-item" key={task.id}>
            <span className={`activity-node node-${index % 3}`} />
            <div><strong>{task.title}</strong><small>{task.category || "General"} · {task.status.replace("_", " ")}</small></div>
            <Status value={task.status} />
          </div>) :
          <div className="empty-state">No work-order activity yet.</div>}
      </div>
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
