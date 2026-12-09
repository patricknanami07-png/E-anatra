const LEVELS: Record<string, string> = {
  DEBUTANT: "Débutant",
  INTERMEDIAIRE: "Intermédiaire",
  AVANCE: "Avancé",
  PROFESSIONNEL: "Professionnel",
};
export const levelLabel = (level: string) => LEVELS[level] ?? level;

export function formatPrice(amount: string | number, currency = "MGA"): string {
  const value = Number(amount);
  if (!Number.isFinite(value)) return String(amount);
  const unit = currency === "MGA" ? "Ar" : currency;
  return `${new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(value)} ${unit}`;
}

export function formatDuration(minutes: number): string {
  if (!minutes) return "";
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${String(m).padStart(2, "0")}` : `${h} h`;
}

export function formatDate(value: string | null | undefined, withTime = false): string {
  if (!value) return "";
  const date = new Date(value);
  return new Intl.DateTimeFormat("fr-FR", withTime ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "long" }).format(date);
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} o`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} Ko`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`;
}

export function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(sec).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function hexToRgbTriplet(hex: string): string | null {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return null;
  const n = parseInt(match[1], 16);
  return `${(n >> 16) & 255} ${(n >> 8) & 255} ${n & 255}`;
}

export function darken(hex: string, factor = 0.75): string | null {
  const triplet = hexToRgbTriplet(hex);
  if (!triplet) return null;
  return triplet.split(" ").map((v) => Math.round(Number(v) * factor)).join(" ");
}

export const SCHOOL_ICONS: Record<string, string> = {
  "trending-up": "📈",
  briefcase: "💼",
  globe: "🌍",
  laptop: "💻",
  monitor: "🖥️",
};
export const schoolIcon = (icon: string) => SCHOOL_ICONS[icon] ?? "🎓";
