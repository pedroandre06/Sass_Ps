export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public data: Record<string, any> = {}) {
    super(message);
  }
  get fields(): Record<string, string> {
    return this.data.fields ?? {};
  }
}

let refreshing: Promise<boolean> | null = null;

/** Renova a sessão uma única vez, mesmo com várias chamadas simultâneas. */
function refresh(): Promise<boolean> {
  refreshing ??= fetch("/api/auth/refresh", { method: "POST", headers: { "X-Requested-With": "alento" } })
    .then((r) => r.ok, () => false)
    .finally(() => { refreshing = null; });
  return refreshing;
}

async function request(method: string, path: string, body?: unknown, retry = true): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: { "X-Requested-With": "alento", ...(body !== undefined && { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "offline", "Sem conexão com o servidor. Verifique sua internet.");
  }
  if (res.ok) return res;
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && data.code === "unauthenticated" && retry && !path.startsWith("/auth/refresh") && (await refresh())) {
    return request(method, path, body, false);
  }
  throw new ApiError(res.status, data.code ?? "error", data.message ?? "Não foi possível concluir. Tente de novo.", data);
}

const json = async (r: Promise<Response>) => (await r).json();

export const api = {
  get: (path: string, params?: Record<string, unknown>) => {
    const query = new URLSearchParams();
    for (const [k, v] of Object.entries(params ?? {})) if (v !== undefined && v !== null && v !== "") query.set(k, String(v));
    return json(request("GET", path + (query.size ? `?${query}` : "")));
  },
  post: (path: string, body: unknown = {}) => json(request("POST", path, body)),
  put: (path: string, body: unknown) => json(request("PUT", path, body)),
  patch: (path: string, body: unknown) => json(request("PATCH", path, body)),
  del: (path: string) => json(request("DELETE", path)),
  async download(path: string, filename: string) {
    const url = URL.createObjectURL(await (await request("GET", path)).blob());
    Object.assign(document.createElement("a"), { href: url, download: filename }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
