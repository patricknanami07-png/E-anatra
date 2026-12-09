import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import CourseCard from "../components/CourseCard";
import { Alert, Container, ProgressBar, QueryBoundary, Section } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { Dashboard as DashboardData, Restriction } from "../lib/types";

export default function Dashboard() {
  useDocumentTitle("Tableau de bord");
  const { user } = useAuth();
  const query = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<DashboardData>("/api/me/dashboard/") });
  const restrictions = useQuery({ queryKey: ["restrictions"], queryFn: () => api.get<{ restrictions: Restriction[]; warnings: number }>("/api/me/restrictions/") });
  const staff = user && user.role !== "ETUDIANT";

  return (
    <Container className="py-6">
      <QueryBoundary query={query}>
        {(d) => (
          <>
            <h1 className="text-2xl font-bold sm:text-3xl">Bonjour {d.greeting_name} 👋</h1>

            <div className="mt-4 space-y-3">
              {staff && (
                <Alert kind="info" title="Compte de l'équipe">
                  Les outils de formateur et d'administration passent pour l'instant par l'API et l'administration Django (<code>/admin/</code>).
                </Alert>
              )}
              {restrictions.data?.restrictions.map((r) => (
                <Alert key={r.code + r.scope} kind="warning" title="Restriction en cours">
                  {r.detail} Motif : {r.reason}. <Link className="underline" to="/profil/sanctions">Détails</Link>
                </Alert>
              ))}
            </div>

            {d.continue && (
              <Link to={`/formations/${d.continue.course_slug}/apprendre/${d.continue.lesson_id}`} className="card mt-4 flex items-center justify-between gap-3 bg-brand p-5 text-white hover:bg-brand-dark">
                <div>
                  <p className="text-sm text-white/80">Reprendre là où vous vous étiez arrêté</p>
                  <p className="text-lg font-bold">{d.continue.course_title}</p>
                </div>
                <span className="btn bg-white text-brand">Continuer →</span>
              </Link>
            )}

            <div className="mt-4 grid gap-4 md:grid-cols-3">
              <div className="card p-5 md:col-span-1">
                <p className="text-sm text-slate-500">Niveau</p>
                <p className="text-3xl font-extrabold">{d.xp.level}</p>
                <div className="mt-3"><ProgressBar value={d.xp.percent_to_next} label="Progression vers le niveau suivant" /></div>
                <p className="mt-2 text-xs text-slate-500">{d.xp.total} XP · prochain niveau à {d.xp.next_level_at} XP</p>
                <Link to="/profil/progression" className="link mt-3 inline-block text-sm">Badges et classement →</Link>
              </div>
              <div className="grid grid-cols-2 gap-3 md:col-span-2 md:grid-cols-4">
                {[
                  ["Inscrit", d.courses_enrolled, "formations"],
                  ["Terminées", d.courses_completed, "formations"],
                  ["Modules", d.modules_completed, "terminés"],
                  ["Leçons", d.lessons_completed, "terminées"],
                  ["Badges", d.badges_count, "obtenus"],
                  ["Certificats", d.certificates_count, "obtenus"],
                  ["Notifications", d.notifications_unread, "non lues"],
                ].map(([label, value, unit]) => (
                  <div key={String(label)} className="card p-4">
                    <p className="text-xs text-slate-500">{label}</p>
                    <p className="text-2xl font-bold">{value}</p>
                    <p className="text-xs text-slate-400">{unit}</p>
                  </div>
                ))}
              </div>
            </div>

            <Section title="Formations en cours" action={<Link to="/mes-formations" className="link text-sm">Tout voir →</Link>}>
              {d.in_progress.length === 0 ? (
                <p className="text-sm text-slate-500">Aucune formation en cours. <Link className="link" to="/formations">Parcourir le catalogue</Link></p>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  {d.in_progress.map((c) => (
                    <Link key={c.id} to={`/formations/${c.slug}/apprendre${c.next_lesson_id ? `/${c.next_lesson_id}` : ""}`} className="card p-4 hover:shadow-md">
                      <p className="font-semibold">{c.title}</p>
                      <div className="mt-3"><ProgressBar value={c.percent} label={`Progression ${c.title}`} /></div>
                      <p className="mt-1 text-xs text-slate-500">{c.percent} % terminé</p>
                    </Link>
                  ))}
                </div>
              )}
              {d.last_lesson && <p className="mt-3 text-xs text-slate-500">Dernière leçon consultée : « {d.last_lesson.title} » le {formatDate(d.last_lesson.viewed_at, true)}</p>}
            </Section>

            {d.recommended.length > 0 && (
              <Section title="Recommandé pour vous">
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {d.recommended.map((c) => <CourseCard key={c.id} course={c} />)}
                </div>
              </Section>
            )}
          </>
        )}
      </QueryBoundary>
    </Container>
  );
}
