import { FormEvent, useMemo, useRef, useState } from "react";
import { Api, Page, Token, createApi } from "./api";
import { Property, Task, User, Vendor } from "./types";
import { Status, title, useLoad } from "./ui";
import WorkOrders from "./pages/WorkOrders";
import Messages from "./pages/Messages";
import Vendors from "./pages/Vendors";
import Portal from "./pages/Portal";
import Invoices from "./pages/Invoices";
import Organizations from "./pages/Organizations";
import { Alerts, Settings, Users } from "./pages/Admin";

const KEY = "vengreet_tokens";
const stored = (): Token | null => { try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch { return null; } };
const PAGES: [string, string, string][] = [["overview", "⌂", "workorder:read"], ["properties", "▣", "workorder:read"],
  ["work-orders", "✓", "workorder:read"], ["vendors", "◇", "vendor:read"], ["messages", "✉", "communication:read"],
  ["alerts", "!", "monitoring:read"], ["invoices", "$", "invoice:read"], ["users", "◎", "user:read"], ["settings", "⚙", "automation:manage"]];

function BrandMark() {
  return <span className="mark" aria-hidden="true">
    <svg viewBox="0 0 48 48" focusable="false">
      <path d="M9 10 24 39 39 10" />
      <path d="M15 24h6l3-8 4 16 3-8h4" />
      <circle cx="39" cy="10" r="3" />
    </svg>
  </span>;
}

function Login({ api, onLogin }: { api: Api; onLogin: (token: Token) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError("");
    try { onLogin(await api<Token>("/auth/login", "POST", { email, password })); }
    catch (err) { setError(err instanceof Error ? err.message : "Unable to sign in"); }
  };
  return <main className="login-shell">
    <section className="login-brand">
      <div className="login-brand-top"><BrandMark /><span>VENGREET</span></div>
      <div className="login-brand-copy">
        <span className="login-kicker">PROPERTY OPERATIONS</span>
        <h1>Manage every<br /><em>property</em><br />with clarity.</h1>
        <p>Preservation, maintenance, and vendor operations in one focused workspace.</p>
      </div>
      <div className="login-visual" aria-hidden="true">
        <div className="editorial-cover">
          <div className="cover-house">
            <span className="cover-sun" />
            <span className="cover-roof" />
            <span className="cover-wall" />
            <span className="cover-window window-a" />
            <span className="cover-window window-b" />
            <span className="cover-door" />
            <span className="cover-shadow" />
          </div>
          <div className="cover-caption">
            <small>PROPERTY CONTROL</small>
            <strong>148 Cedar Lane</strong>
          </div>
          <div className="cover-status">
            <span>INSPECTION</span><i /><span>DISPATCH</span><i /><span>MAINTENANCE</span>
          </div>
        </div>
      </div>
    </section>
    <section className="login-panel">
      <div className="login-mobile-brand"><BrandMark /><span>VENGREET</span></div>
      <form className="login-card" onSubmit={submit}>
        <div className="login-card-heading">
          <span className="eyebrow">OPERATIONS WORKSPACE</span>
          <h2>Welcome back</h2>
          <p>Sign in to manage your properties, work orders, and vendors.</p>
        </div>
        <label>Email address<span className="input-wrap"><input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@company.com" required /></span></label>
        <label>Password<span className="input-wrap"><input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter your password" required /></span></label>
        {error && <p className="error"><span>!</span>{error}</p>}
        <button className="primary login-submit" type="submit"><span>Sign in</span><b>→</b></button>
        <div className="login-security"><span>●</span> Secure, role-based access</div>
      </form>
      <div className="login-footer"><span>VENGREET OPERATIONS</span><span>PROPERTY · VENDOR · CONTROL</span></div>
    </section>
  </main>;
}

function Overview({ tasks, properties, vendors, active, attention }: { tasks: Task[]; properties: Property[]; vendors: Vendor[]; active: number; attention: number }) {
  const completed = tasks.filter(t => t.status === "completed").length;
  const urgent = tasks.filter(t => t.priority === "urgent").length;
  const openTasks = tasks.filter(t => !["completed", "cancelled"].includes(t.status));
  const recentTasks = [...tasks].slice(0, 5);

  const week = Array.from({ length: 7 }, (_, i) => {
    const date = new Date(Date.now() - (6 - i) * 86400000);
    const key = date.toISOString().slice(0, 10);
    return { key, day: date.toLocaleDateString("en", { weekday: "short", timeZone: "UTC" }), count: tasks.filter(t => t.created_at.startsWith(key)).length };
  });
  const peak = Math.max(1, ...week.map(d => d.count));

  return <>
    <section className="overview-hero">
      <div className="overview-hero-copy">
        <span className="hero-kicker">PROPERTY OPERATIONS</span>
        <h2>Every property.<br /><em>One clear view.</em></h2>
        <p>Preservation, maintenance, and vendor operations in one focused workspace.</p>
      </div>
      <div className="dashboard-property-animation" aria-hidden="true">
        <div className="editorial-cover dashboard-cover">
          <div className="cover-house">
            <span className="cover-sun" />
            <span className="cover-roof" />
            <span className="cover-wall" />
            <span className="cover-window window-a" />
            <span className="cover-window window-b" />
            <span className="cover-door" />
            <span className="cover-shadow" />
          </div>
          <div className="cover-caption">
            <small>PROPERTY CONTROL</small>
            <strong>148 Cedar Lane</strong>
          </div>
          <div className="cover-status">
            <span>INSPECTION</span><i /><span>DISPATCH</span><i /><span>MAINTENANCE</span>
          </div>
        </div>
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
        <div className="insight-heading"><span>Created, last 7 days</span><strong>{urgent ? `${urgent} urgent` : "Stable"}</strong></div>
        <div className="bars" role="img" aria-label={`Work orders created in the last 7 days: ${week.map(d => `${d.day} ${d.count}`).join(", ")}`}>
          {week.map(d => <div key={d.key}><b>{d.count}</b><i style={{ height: `${(d.count / peak) * 60 + 2}px` }} /><span>{d.day}</span></div>)}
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

function Properties({ properties, onCreate, canEdit }: { canEdit: boolean; properties: Property[]; onCreate: (body: Record<string,string>) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState("");
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const fd = new FormData(e.currentTarget);
    setFailed("");
    try { await onCreate(Object.fromEntries(fd.entries()) as Record<string,string>); setOpen(false); }
    catch (err) { setFailed(err instanceof Error ? err.message : "Could not save"); }
  };
  return <section className="panel"><div className="panel-title"><div><h2>Property registry</h2><p>Addresses, occupancy and access context</p></div>{canEdit && <button className="primary" onClick={() => setOpen(true)}>+ Add property</button>}</div>
    {failed && <p className="notice bad">{failed}</p>}
    {open && <form className="form-grid" onSubmit={submit}><input name="address" placeholder="Street address" required /><input name="city" placeholder="City" required /><input name="state" placeholder="State" required /><input name="postal_code" placeholder="Postal code" required /><select name="property_type"><option value="single_family">Single family</option><option value="multi_family">Multi family</option><option value="condo">Condo</option><option value="commercial">Commercial</option></select><select name="occupancy_status"><option value="unknown">Unknown occupancy</option><option value="occupied">Occupied</option><option value="vacant">Vacant</option></select><button className="primary">Save property</button></form>}
    <table><thead><tr><th>Address</th><th>Type</th><th>Occupancy</th><th>Location</th></tr></thead><tbody>{properties.map(p => <tr key={p.id}><td><strong>{p.address}</strong></td><td>{p.property_type.replace("_", " ")}</td><td><Status value={p.occupancy_status} /></td><td>{p.city}, {p.state} {p.postal_code}</td></tr>)}</tbody></table>
  </section>;
}

function App() {
  const [token, setToken] = useState<Token | null>(stored);
  const tokenRef = useRef(token);
  const api = useMemo(() => createApi(() => tokenRef.current, t => {
    tokenRef.current = t;
    if (t) localStorage.setItem(KEY, JSON.stringify(t)); else localStorage.removeItem(KEY);
    setToken(t);
  }), []);
  const signIn = (t: Token) => { tokenRef.current = t; localStorage.setItem(KEY, JSON.stringify(t)); setToken(t); };
  const signOut = () => { tokenRef.current = null; localStorage.removeItem(KEY); setToken(null); };
  if (!token) return <Login api={api} onLogin={signIn} />;
  return <Shell api={api} signOut={signOut} />;
}

function Shell({ api, signOut }: { api: Api; signOut: () => void }) {
  const [selected, setPage] = useState("overview");
  const me = useLoad(() => api<User>("/auth/me"), [api]);
  if (!me.data) return <main className={me.error ? "loading error" : "loading"}>{me.error || "Loading operations workspace…"}{me.error && <button onClick={signOut}>Sign out</button>}</main>;
  const user = me.data;
  const can = (p: string) => user.permissions.includes(p);
  const vendorLogin = user.role === "vendor";
  // A super admin has no organization of their own, so they only manage organizations.
  const superAdmin = user.role === "super_admin";
  const pages = vendorLogin ? [] : superAdmin ? [["organizations", "▦", ""]] : PAGES.filter(p => can(p[2]));
  const page = superAdmin ? "organizations" : selected;

  return <div className="app-shell">
    <aside>
      <div className="brand"><BrandMark /><span>Vengreet</span></div>
      <nav>{pages.map(([p, icon]) => <button key={p} className={page === p ? "active" : ""} onClick={() => setPage(p)}><span>{icon}</span>{title(p)}</button>)}</nav>
      <div className="user"><div className="avatar">{user.full_name.charAt(0)}</div><div><strong>{user.full_name}</strong><small>{user.role.replace("_", " ")}</small></div></div>
      <button className="logout" onClick={signOut}>Sign out</button>
    </aside>
    <main>
      <header><div><span className="eyebrow">Vendor operations</span><h1>{vendorLogin ? "Vendor Portal" : title(page)}</h1></div></header>
      {vendorLogin ? <Portal api={api} /> : <>
        {(page === "overview" || page === "properties") && <Records key={page} api={api} page={page} can={can} />}
        {page === "work-orders" && <WorkOrders api={api} can={can} />}
        {page === "vendors" && <Vendors api={api} can={can} />}
        {page === "messages" && <Messages api={api} can={can} />}
        {page === "organizations" && <Organizations api={api} />}
        {page === "invoices" && <Invoices api={api} can={can} />}
        {page === "alerts" && <Alerts api={api} can={can} />}
        {page === "users" && <Users api={api} can={can} me={user.id} />}
        {page === "settings" && <Settings api={api} can={can} />}
      </>}
    </main>
  </div>;
}

function Records({ api, page, can }: { api: Api; page: string; can: (p: string) => boolean }) {
  const d = useLoad(async () => {
    const [p, t, v] = await Promise.all([api<Page<Property>>("/properties?limit=200"), api<Page<Task>>("/tasks?limit=200"), api<Page<Vendor>>("/vendors?limit=200")]);
    return { properties: p.items, tasks: t.items, vendors: v.items };
  }, [api]);
  if (!d.data) return <p>{d.error || "Loading…"}</p>;
  const { properties, tasks, vendors } = d.data;
  if (page === "properties") return <Properties properties={properties} canEdit={can("workorder:manage")} onCreate={async body => { await api("/properties", "POST", body); await d.reload(); }} />;
  return <Overview tasks={tasks} properties={properties} vendors={vendors} attention={tasks.filter(t => t.attention_reason).length}
    active={tasks.filter(t => !["completed", "cancelled"].includes(t.status)).length} />;
}

export default App;
