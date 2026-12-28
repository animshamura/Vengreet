export type Token = { access_token: string; refresh_token: string };
export type Page<T> = { items: T[]; total: number };
export type Api = <T>(path: string, method?: string, body?: unknown, as?: "json" | "blob") => Promise<T>;
const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "") + "/api/v1";

export function createApi(get: () => Token | null, set: (t: Token | null) => void): Api {
  let refreshing: Promise<Token> | null = null; // one refresh at a time: refresh tokens rotate
  return async <T,>(path: string, method = "GET", body?: unknown, as: "json" | "blob" = "json"): Promise<T> => {
    const send = () => fetch(BASE + path, {
      method,
      headers: { ...(body instanceof FormData ? {} : { "Content-Type": "application/json" }), ...(get() ? { Authorization: `Bearer ${get()!.access_token}` } : {}) },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    });
    let res = await send();
    if (res.status === 401 && get() && path !== "/auth/login") {
      refreshing ??= fetch(BASE + "/auth/refresh", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: get()!.refresh_token }),
      }).then(async r => {
        if (!r.ok) { set(null); throw new Error("Your session has expired"); }
        const next = await r.json() as Token; set(next); return next;
      }).finally(() => { refreshing = null; });
      await refreshing;
      res = await send();
    }
    if (!res.ok) {
      const d = (await res.json().catch(() => ({}))).detail;
      const text = Array.isArray(d) ? d.map((x: { loc: string[]; msg: string }) => `${x.loc.at(-1)}: ${x.msg}`).join(", ") : d;
      throw new Error(text || `Request failed (${res.status})`);
    }
    if (res.status === 204) return undefined as T;
    return (as === "blob" ? res.blob() : res.json()) as Promise<T>;
  };
}
