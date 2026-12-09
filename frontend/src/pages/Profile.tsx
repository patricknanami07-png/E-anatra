import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Alert, Avatar, Badge, Container, ProgressBar, QueryBoundary, Section } from "../components/ui";
import { api, errorMessage, fieldErrors, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate } from "../lib/format";
import { useDocumentTitle, useSettings } from "../lib/hooks";
import type { Challenge, Gamification, Leaderboard, User } from "../lib/types";

const LANGS: Record<string, string> = { fr: "Français", en: "English", mg: "Malagasy" };

function Card({ title, children }: { title: string; children: ReactNode }) {
  return <section className="card p-5"><h2 className="mb-4 text-lg font-bold">{title}</h2>{children}</section>;
}

function Toggle({ label, checked, onChange, hint }: { label: string; checked: boolean; onChange: (v: boolean) => void; hint?: string }) {
  return (
    <label className="flex items-start gap-3 py-1.5 text-sm">
      <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span><span className="font-medium">{label}</span>{hint && <span className="block text-xs text-slate-500">{hint}</span>}</span>
    </label>
  );
}

function InfoForm() {
  const { user, setUser } = useAuth();
  const { data: settings } = useSettings();
  const [form, setForm] = useState({ first_name: user!.first_name, last_name: user!.last_name, bio: user!.bio ?? "", preferred_language: user!.preferred_language, show_in_leaderboard: user!.show_in_leaderboard });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useMutation({ mutationFn: () => api.patch<User>("/api/auth/me/", form), onSuccess: setUser, onError: (e) => setErrors(fieldErrors(e)) });
  const avatar = useMutation({
    mutationFn: (file: File) => {
      const data = new FormData();
      data.append("avatar", file);
      return api.patch<User>("/api/auth/me/", data);
    },
    onSuccess: setUser,
  });
  const languages = settings?.enabled_languages ?? ["fr"];
  return (
    <Card title="Mes informations">
      <div className="mb-4 flex items-center gap-4">
        <Avatar src={user!.avatar} name={`${user!.first_name} ${user!.last_name}`} size={64} />
        <label className="btn-secondary cursor-pointer">Changer la photo<input type="file" className="hidden" accept=".jpg,.jpeg,.png,.webp" onChange={(e) => { const f = e.target.files?.[0]; if (f) avatar.mutate(f); }} /></label>
      </div>
      {avatar.isError && <div className="mb-3"><Alert kind="error">{errorMessage(avatar.error)}</Alert></div>}
      <form className="space-y-4" onSubmit={(e: FormEvent) => { e.preventDefault(); setErrors({}); save.mutate(); }}>
        {save.isSuccess && <Alert kind="success">Informations enregistrées.</Alert>}
        {save.isError && !Object.keys(errors).length && <Alert kind="error">{errorMessage(save.error)}</Alert>}
        <p className="text-sm text-slate-500">E-mail : <strong>{user!.email}</strong></p>
        <div className="grid gap-4 sm:grid-cols-2">
          <div><label className="label">Prénom</label><input className="input" value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} required />{errors.first_name && <p className="mt-1 text-xs text-red-600">{errors.first_name}</p>}</div>
          <div><label className="label">Nom</label><input className="input" value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} required />{errors.last_name && <p className="mt-1 text-xs text-red-600">{errors.last_name}</p>}</div>
        </div>
        <div><label className="label">À propos de moi</label><textarea className="input min-h-20" value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} maxLength={1000} />{errors.bio && <p className="mt-1 text-xs text-red-600">{errors.bio}</p>}</div>
        <div><label className="label">Langue</label><select className="input" value={form.preferred_language} onChange={(e) => setForm({ ...form, preferred_language: e.target.value })}>{languages.map((l) => <option key={l} value={l}>{LANGS[l] ?? l}</option>)}</select></div>
        <Toggle label="Apparaître dans le classement des étudiants" hint="Votre prénom et l'initiale de votre nom seront visibles. Désactivé par défaut." checked={form.show_in_leaderboard} onChange={(v) => setForm({ ...form, show_in_leaderboard: v })} />
        <button className="btn-primary" disabled={save.isPending}>Enregistrer</button>
      </form>
    </Card>
  );
}

function PasswordForm() {
  const [form, setForm] = useState({ old_password: "", new_password: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { logout } = useAuth();
  const navigate = useNavigate();
  const change = useMutation({
    mutationFn: () => api.post("/api/auth/change-password/", form),
    onSuccess: async () => { await logout(); navigate("/connexion"); },
    onError: (e) => setErrors(fieldErrors(e)),
  });
  return (
    <Card title="Sécurité">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); setErrors({}); change.mutate(); }}>
        {change.isError && !Object.keys(errors).length && <Alert kind="error">{errorMessage(change.error)}</Alert>}
        <div><label className="label">Mot de passe actuel</label><input className="input" type="password" autoComplete="current-password" value={form.old_password} onChange={(e) => setForm({ ...form, old_password: e.target.value })} required />{errors.old_password && <p className="mt-1 text-xs text-red-600">{errors.old_password}</p>}</div>
        <div><label className="label">Nouveau mot de passe</label><input className="input" type="password" autoComplete="new-password" minLength={10} value={form.new_password} onChange={(e) => setForm({ ...form, new_password: e.target.value })} required />{errors.new_password && <p className="mt-1 text-xs text-red-600">{errors.new_password}</p>}</div>
        <p className="text-xs text-slate-500">Vous serez déconnecté après le changement.</p>
        <button className="btn-primary" disabled={change.isPending}>Changer le mot de passe</button>
      </form>
    </Card>
  );
}

function Preferences() {
  const queryClient = useQueryClient();
  const notif = useQuery({ queryKey: ["notif-settings"], queryFn: () => api.get<Record<string, boolean>>("/api/me/notification-settings/") });
  const privacy = useQuery({ queryKey: ["community-profile"], queryFn: () => api.get<Record<string, boolean>>("/api/community/me/profile/") });
  const patchNotif = useMutation({ mutationFn: (body: Record<string, boolean>) => api.patch<Record<string, boolean>>("/api/me/notification-settings/", body), onSuccess: (d) => queryClient.setQueryData(["notif-settings"], d) });
  const patchPrivacy = useMutation({ mutationFn: (body: Record<string, boolean>) => api.patch<Record<string, boolean>>("/api/community/me/profile/", body), onSuccess: (d) => queryClient.setQueryData(["community-profile"], d) });
  return (
    <>
      <Card title="Notifications">
        <QueryBoundary query={notif}>
          {(d) => (
            <div>
              <Toggle label="Résultats et corrections" checked={d.notify_grades} onChange={(v) => patchNotif.mutate({ notify_grades: v })} />
              <Toggle label="Badges, niveaux et défis" checked={d.notify_achievements} onChange={(v) => patchNotif.mutate({ notify_achievements: v })} />
              <Toggle label="Formations" checked={d.notify_courses} onChange={(v) => patchNotif.mutate({ notify_courses: v })} />
              <Toggle label="Communauté" checked={d.notify_community} onChange={(v) => patchNotif.mutate({ notify_community: v })} />
            </div>
          )}
        </QueryBoundary>
      </Card>
      <Card title="Confidentialité dans la communauté">
        <QueryBoundary query={privacy}>
          {(d) => (
            <div>
              <Toggle label="Afficher mon nom complet" hint="Sinon seul « Prénom N. » est visible." checked={d.show_full_name} onChange={(v) => patchPrivacy.mutate({ show_full_name: v })} />
              <Toggle label="Afficher ma présentation" checked={d.show_bio} onChange={(v) => patchPrivacy.mutate({ show_bio: v })} />
              <Toggle label="Afficher mes statistiques (XP, badges)" checked={d.show_stats} onChange={(v) => patchPrivacy.mutate({ show_stats: v })} />
            </div>
          )}
        </QueryBoundary>
      </Card>
    </>
  );
}

function MyData() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const exportData = async () => {
    setError(null);
    try {
      const data = await api.get<unknown>("/api/auth/me/export/");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "mes-donnees.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) {
      setError(errorMessage(e));
    }
  };
  const remove = useMutation({
    mutationFn: () => api.post("/api/auth/me/delete/", { password }),
    onSuccess: async () => { await logout(); navigate("/"); },
    onError: (e) => setError(errorMessage(e)),
  });
  return (
    <Card title="Mes données">
      {error && <div className="mb-3"><Alert kind="error">{error}</Alert></div>}
      <button className="btn-secondary" onClick={exportData}>Télécharger mes données</button>
      {user!.role === "ETUDIANT" && (
        <div className="mt-6 border-t border-slate-100 pt-4">
          <p className="font-semibold text-red-700">Supprimer mon compte</p>
          <p className="mt-1 text-sm text-slate-600">Vos informations personnelles sont effacées. Les paiements et certificats sont conservés sous forme anonymisée. Cette action est définitive.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <input className="input max-w-xs" type="password" placeholder="Votre mot de passe" value={password} onChange={(e) => setPassword(e.target.value)} />
            <button className="btn-danger" disabled={!password || remove.isPending} onClick={() => window.confirm("Supprimer définitivement votre compte ?") && remove.mutate()}>Supprimer</button>
          </div>
        </div>
      )}
    </Card>
  );
}

export default function Profile() {
  useDocumentTitle("Mon profil");
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <Container className="max-w-3xl space-y-5 py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Mon profil</h1>
      <div className="grid gap-2 text-sm sm:grid-cols-3">
        {[["/profil/certificats", "🎓 Mes certificats"], ["/profil/paiements", "💳 Paiements"], ["/profil/evaluations", "📝 Évaluations"], ["/profil/progression", "🏆 Progression"], ["/profil/sanctions", "⚖️ Sanctions"], ["/notifications", "🔔 Notifications"]].map(([to, label]) => (
          <Link key={to} to={to} className="card px-4 py-3 font-medium hover:shadow-md">{label}</Link>
        ))}
      </div>
      <InfoForm />
      <PasswordForm />
      <Preferences />
      <MyData />
      <button className="btn-secondary w-full sm:w-auto" onClick={async () => { await logout(); navigate("/"); }}>Se déconnecter</button>
    </Container>
  );
}

export function Progress() {
  useDocumentTitle("Progression et badges");
  const [period, setPeriod] = useState<"all" | "week" | "month">("all");
  const game = useQuery({ queryKey: ["gamification"], queryFn: () => api.get<Gamification>("/api/me/gamification/") });
  const challenges = useQuery({ queryKey: ["challenges"], queryFn: () => api.get<Challenge[]>("/api/learn/challenges/") });
  const board = useQuery({ queryKey: ["leaderboard", period], queryFn: () => api.get<Leaderboard>(`/api/learn/leaderboard/${qs({ period })}`) });
  return (
    <Container className="max-w-4xl py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Progression et badges</h1>
      <QueryBoundary query={game}>
        {(g) => (
          <>
            <div className="card mt-4 p-5">
              <p className="text-sm text-slate-500">Niveau {g.xp.level}</p>
              <p className="text-3xl font-extrabold">{g.xp.total} XP</p>
              <div className="mt-3"><ProgressBar value={g.xp.percent_to_next} label="Vers le niveau suivant" /></div>
              <p className="mt-1 text-xs text-slate-500">Prochain niveau à {g.xp.next_level_at} XP</p>
            </div>
            <Section title="Badges">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {g.badges.map((b) => (
                  <div key={b.id} className={`card p-4 text-center ${b.earned ? "" : "opacity-50"}`}>
                    <p className="text-3xl" aria-hidden>{b.earned ? "🏅" : "🔒"}</p>
                    <p className="mt-1 text-sm font-semibold">{b.name}</p>
                    <p className="text-xs text-slate-500">{b.description}</p>
                    {b.earned && b.awarded_at && <p className="mt-1 text-[11px] text-slate-400">{formatDate(b.awarded_at)}</p>}
                  </div>
                ))}
              </div>
            </Section>
          </>
        )}
      </QueryBoundary>
      {challenges.data && challenges.data.length > 0 && (
        <Section title="Défis">
          <div className="space-y-3">
            {challenges.data.map((c) => (
              <div key={c.id} className="card p-4">
                <div className="flex items-center justify-between gap-2"><p className="font-semibold">{c.title}</p>{c.completed ? <Badge tone="green">Réussi</Badge> : <Badge>+{c.reward_xp} XP</Badge>}</div>
                {c.description && <p className="text-sm text-slate-600">{c.description}</p>}
                <div className="mt-2"><ProgressBar value={(c.progress / c.target) * 100} label={c.title} /></div>
                <p className="mt-1 text-xs text-slate-500">{c.progress} / {c.target} · jusqu'au {formatDate(c.ends_at)}</p>
              </div>
            ))}
          </div>
        </Section>
      )}
      <Section title="Classement">
        <div className="mb-3 inline-flex rounded-lg bg-slate-200 p-1 text-sm font-medium">
          {([["all", "Général"], ["month", "30 jours"], ["week", "7 jours"]] as const).map(([k, label]) => (
            <button key={k} onClick={() => setPeriod(k)} className={`rounded-md px-3 py-1.5 ${period === k ? "bg-white shadow" : "text-slate-600"}`}>{label}</button>
          ))}
        </div>
        <QueryBoundary query={board}>
          {(b) => (
            <>
              {!b.me.visible && <div className="mb-3"><Alert kind="info">Vous n'apparaissez pas dans le classement. Vous pouvez l'activer dans <Link className="underline" to="/profil">votre profil</Link>.</Alert></div>}
              {b.me.rank && <p className="mb-3 text-sm">Votre rang : <strong>#{b.me.rank}</strong> ({b.me.xp} XP)</p>}
              <ol className="card divide-y divide-slate-100">
                {b.entries.length === 0 && <li className="p-4 text-sm text-slate-500">Personne dans le classement pour cette période.</li>}
                {b.entries.map((e) => (
                  <li key={e.rank} className="flex items-center gap-3 px-4 py-3 text-sm">
                    <span className="w-8 text-center font-bold text-slate-500">{e.rank <= 3 ? ["🥇", "🥈", "🥉"][e.rank - 1] : e.rank}</span>
                    <Avatar src={e.avatar} name={e.display_name} size={32} />
                    <span className="flex-1 font-medium">{e.display_name}</span>
                    {e.level && <span className="text-xs text-slate-500">Niv. {e.level}</span>}
                    <span className="font-semibold">{e.xp} XP</span>
                  </li>
                ))}
              </ol>
            </>
          )}
        </QueryBoundary>
      </Section>
    </Container>
  );
}
