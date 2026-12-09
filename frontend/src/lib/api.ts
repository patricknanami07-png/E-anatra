// Client HTTP : jetons JWT, renouvellement automatique, erreurs lisibles.
const ACCESS_KEY = "ac_access";
const REFRESH_KEY = "ac_refresh";

export class ApiError extends Error {
  status: number;
  data: any;
  code?: string;

  constructor(status: number, data: any) {
    super(flatten(data).join(" ") || `Erreur ${status}`);
    this.status = status;
    this.data = data;
    this.code = data && typeof data === "object" ? data.code : undefined;
  }
}

const FIELD_LABELS: Record<string, string> = {
  email: "E-mail",
  password: "Mot de passe",
  new_password: "Nouveau mot de passe",
  old_password: "Mot de passe actuel",
  first_name: "Prénom",
  last_name: "Nom",
  accept_terms: "Conditions générales",
  reference: "Référence",
  proof: "Preuve de paiement",
  file: "Fichier",
  message: "Message",
  subject: "Objet",
  name: "Nom",
};

function flatten(data: any): string[] {
  if (data == null) return [];
  if (typeof data === "string") return [data];
  if (Array.isArray(data)) return data.flatMap(flatten);
  if (typeof data === "object") {
    if (typeof data.detail === "string") return [data.detail];
    return Object.entries(data).flatMap(([key, value]) => {
      if (key === "code" || key === "until" || key === "permanent") return [];
      return flatten(value).map((m) => (key === "non_field_errors" || key === "detail" ? m : `${FIELD_LABELS[key] ?? key} : ${m}`));
    });
  }
  return [String(data)];
}

export function errorMessage(error: unknown, fallback = "Une erreur est survenue. Réessayez."): string {
  if (error instanceof ApiError) {
    if (error.status === 0) return "Connexion impossible. Vérifiez votre accès Internet.";
    if (error.status === 429) return "Trop de tentatives. Patientez un instant avant de réessayer.";
    return error.message || fallback;
  }
  return error instanceof Error && error.message ? error.message : fallback;
}

export const tokens = {
  access: () => localStorage.getItem(ACCESS_KEY),
  refresh: () => localStorage.getItem(REFRESH_KEY),
  set(access: string, refresh?: string) {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export function notifyLogout(reason?: string) {
  tokens.clear();
  window.dispatchEvent(new CustomEvent("auth:logout", { detail: reason }));
}

let refreshing: Promise<boolean> | null = null;

async function refreshTokens(): Promise<boolean> {
  const refresh = tokens.refresh();
  if (!refresh) return false;
  if (!refreshing) {
    refreshing = fetch("/api/auth/refresh/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    })
      .then(async (res) => {
        if (!res.ok) return false;
        const data = await res.json();
        tokens.set(data.access, data.refresh ?? refresh);
        return true;
      })
      .catch(() => false)
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

interface Options {
  auth?: boolean;
  blob?: boolean;
}

async function parse(res: Response, blob?: boolean): Promise<any> {
  if (res.status === 204) return undefined;
  if (blob && res.ok) return res.blob();
  const type = res.headers.get("content-type") || "";
  if (type.includes("application/json")) return res.json().catch(() => undefined);
  return res.text().catch(() => undefined);
}

async function request<T>(method: string, path: string, body?: unknown, options: Options = {}): Promise<T> {
  const useAuth = options.auth !== false;
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;

  const send = () => {
    const headers: Record<string, string> = {};
    if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
    const access = tokens.access();
    if (access && useAuth) headers["Authorization"] = `Bearer ${access}`;
    return fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
    });
  };

  let res: Response;
  try {
    res = await send();
  } catch {
    throw new ApiError(0, { detail: "Connexion impossible." });
  }

  if (res.status === 401 && useAuth && tokens.access()) {
    const peek = await res.clone().json().catch(() => undefined);
    if (peek && peek.code === "account_suspended") {
      notifyLogout(peek.detail);
      throw new ApiError(401, peek);
    }
    if (await refreshTokens()) {
      try {
        res = await send();
      } catch {
        throw new ApiError(0, { detail: "Connexion impossible." });
      }
    } else {
      notifyLogout();
    }
  }

  const data = await parse(res, options.blob);
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export const api = {
  get: <T>(path: string, options?: Options) => request<T>("GET", path, undefined, options),
  post: <T>(path: string, body?: unknown, options?: Options) => request<T>("POST", path, body ?? {}, options),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body ?? {}),
  del: <T>(path: string) => request<T>("DELETE", path),
  blob: (path: string) => request<Blob>("GET", path, undefined, { blob: true }),
};

export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") sp.set(key, String(value));
  });
  const text = sp.toString();
  return text ? `?${text}` : "";
}

/** Télécharge un fichier protégé (PDF de certificat…) avec le jeton, puis déclenche l'enregistrement. */
export async function downloadBlob(path: string, filename: string) {
  const blob = await api.blob(path);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Erreurs par champ renvoyées par l'API (ex. { email: "…", password: "…" }). */
export function fieldErrors(error: unknown): Record<string, string> {
  if (error instanceof ApiError && error.data && typeof error.data === "object" && !Array.isArray(error.data)) {
    return Object.fromEntries(
      Object.entries(error.data as Record<string, unknown>)
        .filter(([key]) => key !== "detail" && key !== "code")
        .map(([key, value]) => [key, flatten(value).join(" ")])
    );
  }
  return {};
}
