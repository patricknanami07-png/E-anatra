import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";

import RichText from "../components/RichText";
import { Alert, Badge, Container, ProgressBar, QueryBoundary, Spinner } from "../components/ui";
import { ApiError, api, errorMessage } from "../lib/api";
import { formatDuration, formatSize } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { AssessmentInfo, CourseDetail, Eligibility, Lesson, LessonNode, Progress, Resource } from "../lib/types";

function flatLessons(course: CourseDetail): LessonNode[] {
  return course.modules.flatMap((m) => m.chapters.flatMap((c) => c.lessons));
}

function ResourceItem({ resource }: { resource: Resource }) {
  const media = resource.kind === "VIDEO" || resource.kind === "IMAGE";
  const link = useQuery({
    queryKey: ["resource-link", resource.id],
    queryFn: () => api.get<{ url: string }>(`/api/learn/resources/${resource.id}/link/`),
    enabled: media,
    staleTime: 3 * 3600_000,
  });
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const open = async () => {
    setOpening(true);
    setError(null);
    try {
      const data = await api.get<{ url: string }>(`/api/learn/resources/${resource.id}/link/`);
      window.open(data.url, "_blank", "noopener");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setOpening(false);
    }
  };
  if (resource.kind === "VIDEO") {
    return (
      <div>
        <p className="mb-2 text-sm font-medium">{resource.title}</p>
        {link.isLoading ? <Spinner /> : link.data ? (
          <video className="aspect-video w-full rounded-xl bg-black" controls preload="metadata" playsInline src={link.data.url} />
        ) : <Alert kind="error">{errorMessage(link.error)}</Alert>}
      </div>
    );
  }
  if (resource.kind === "IMAGE") {
    return (
      <figure>
        {link.data ? <img src={link.data.url} alt={resource.title} className="max-h-[70vh] w-full rounded-xl object-contain" loading="lazy" /> : <Spinner />}
        <figcaption className="mt-1 text-sm text-slate-500">{resource.title}</figcaption>
      </figure>
    );
  }
  return (
    <div className="card flex items-center justify-between gap-3 p-4">
      <div className="min-w-0">
        <p className="truncate font-medium">{resource.kind === "PDF" ? "📕" : "📎"} {resource.title}</p>
        <p className="truncate text-xs text-slate-500">{resource.original_name} · {formatSize(resource.size_bytes)}</p>
        {error && <p className="text-xs text-red-600">{error}</p>}
      </div>
      <button className="btn-secondary shrink-0" onClick={open} disabled={opening}>{resource.kind === "PDF" ? "Ouvrir" : "Télécharger"}</button>
    </div>
  );
}

function LessonView({ slug, lessonId, course, progress }: { slug: string; lessonId: number; course: CourseDetail; progress: Progress | undefined }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const lesson = useQuery({ queryKey: ["lesson", lessonId], queryFn: () => api.get<Lesson>(`/api/learn/lessons/${lessonId}/`), retry: false });
  useDocumentTitle(lesson.data?.title);
  const done = !!progress?.completed_lesson_ids.includes(lessonId);
  const lessons = flatLessons(course).filter((l) => l.accessible);
  const index = lessons.findIndex((l) => l.id === lessonId);
  const next = index >= 0 ? lessons[index + 1] : undefined;

  const toggle = useMutation({
    mutationFn: () => (done ? api.del(`/api/learn/lessons/${lessonId}/complete/`) : api.post(`/api/learn/lessons/${lessonId}/complete/`)),
    onSuccess: () => {
      for (const key of ["progress", "dashboard", "assessments", "eligibility", "notifications"]) queryClient.invalidateQueries({ queryKey: [key] });
    },
  });

  if (lesson.isLoading) return <Spinner />;
  if (lesson.isError) {
    const err = lesson.error as ApiError;
    const code = err.code;
    return (
      <div className="space-y-4">
        <Alert kind="warning" title="Accès à cette leçon impossible">{errorMessage(err)}</Alert>
        {code === "premium_required" && <Link className="btn-primary" to={`/paiement/formation/${slug}`}>Débloquer la formation</Link>}
        {code === "enrollment_required" && <Link className="btn-primary" to={`/formations/${slug}`}>S'inscrire à la formation</Link>}
      </div>
    );
  }
  const data = lesson.data!;
  return (
    <article className="space-y-6">
      <header>
        <p className="text-sm text-slate-500">{course.title}</p>
        <h1 className="text-2xl font-bold">{data.title}</h1>
        <p className="mt-1 text-xs text-slate-500">{formatDuration(data.duration_minutes)}</p>
      </header>
      {data.resources.length > 0 && <div className="space-y-4">{data.resources.map((r) => <ResourceItem key={r.id} resource={r} />)}</div>}
      {data.content && <RichText text={data.content} />}
      {toggle.isError && <Alert kind="error">{errorMessage(toggle.error)}</Alert>}
      <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 pt-4">
        <button className={done ? "btn-secondary" : "btn-primary"} onClick={() => toggle.mutate()} disabled={toggle.isPending}>
          {done ? "✔ Terminée (annuler)" : "Marquer comme terminée"}
        </button>
        {next && <button className="btn-secondary" onClick={() => navigate(`/formations/${slug}/apprendre/${next.id}`)}>Leçon suivante →</button>}
      </div>
    </article>
  );
}

function Sidebar({ slug, course, progress, current }: { slug: string; course: CourseDetail; progress?: Progress; current: number }) {
  const queryClient = useQueryClient();
  const assessments = useQuery({ queryKey: ["assessments", slug], queryFn: () => api.get<AssessmentInfo[]>(`/api/learn/courses/${slug}/assessments/`) });
  const eligibility = useQuery({ queryKey: ["eligibility", slug], queryFn: () => api.get<Eligibility>(`/api/certificates/eligibility/${slug}/`) });
  const claim = useMutation({
    mutationFn: () => api.post(`/api/certificates/claim/${slug}/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["eligibility", slug] });
      queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
  });
  const done = new Set(progress?.completed_lesson_ids ?? []);
  return (
    <div className="space-y-4">
      <div className="card p-4">
        <p className="font-semibold">{course.title}</p>
        <div className="mt-3"><ProgressBar value={progress?.percent ?? 0} label="Progression de la formation" /></div>
        <p className="mt-1 text-xs text-slate-500">{progress?.completed_lessons ?? 0} / {progress?.total_lessons ?? 0} leçons · {progress?.percent ?? 0} %</p>
      </div>

      {course.modules.map((m) => (
        <div key={m.id} className="card overflow-hidden">
          <p className="border-b border-slate-100 bg-slate-50 px-4 py-2 text-sm font-semibold">{m.title}</p>
          <ul className="divide-y divide-slate-100">
            {m.chapters.flatMap((c) => c.lessons).map((l) => (
              <li key={l.id}>
                {l.accessible ? (
                  <Link to={`/formations/${slug}/apprendre/${l.id}`} className={`flex items-center gap-2 px-4 py-2.5 text-sm ${l.id === current ? "bg-brand/10 font-semibold text-brand" : "hover:bg-slate-50"}`}>
                    <span aria-hidden>{done.has(l.id) ? "✅" : "⚪"}</span>
                    <span className="min-w-0 flex-1 truncate">{l.title}</span>
                  </Link>
                ) : (
                  <span className="flex items-center gap-2 px-4 py-2.5 text-sm text-slate-400"><span aria-hidden>🔒</span><span className="truncate">{l.title}</span></span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}

      {assessments.data && assessments.data.length > 0 && (
        <div className="card p-4">
          <p className="mb-2 font-semibold">Évaluations</p>
          <ul className="space-y-2">
            {assessments.data.map((a) => (
              <li key={a.id}>
                <Link to={`/evaluations/${a.id}`} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50">
                  <span className="min-w-0 truncate">{a.locked ? "🔒 " : ""}{a.title}</span>
                  {a.passed ? <Badge tone="green">Réussi</Badge> : a.is_required ? <Badge tone="amber">Obligatoire</Badge> : <Badge>{a.kind === "EXAM" ? "Examen" : a.kind === "EXERCISE" ? "Exercice" : "Quiz"}</Badge>}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {eligibility.data?.available && (
        <div className="card p-4">
          <p className="mb-2 font-semibold">Certificat</p>
          {eligibility.data.certificate ? (
            <p className="text-sm">🎓 Obtenu ! <Link className="link" to="/profil/certificats">Voir mes certificats</Link></p>
          ) : (
            <>
              <ul className="space-y-1 text-sm">
                {eligibility.data.criteria.map((c) => (
                  <li key={c.code} className={c.met ? "text-green-700" : "text-slate-600"}>{c.met ? "✔" : "○"} {c.label} <span className="text-xs text-slate-400">({c.detail})</span></li>
                ))}
              </ul>
              {eligibility.data.eligible && <button className="btn-primary mt-3 w-full" onClick={() => claim.mutate()} disabled={claim.isPending}>Obtenir mon certificat</button>}
              {claim.isError && <p className="mt-2 text-xs text-red-600">{errorMessage(claim.error)}</p>}
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default function Learn() {
  const { slug = "", lessonId } = useParams();
  const [showMenu, setShowMenu] = useState(false);
  const course = useQuery({ queryKey: ["course", slug, true], queryFn: () => api.get<CourseDetail>(`/api/catalog/courses/${slug}/`) });
  const progress = useQuery({ queryKey: ["progress", slug], queryFn: () => api.get<Progress>(`/api/learn/courses/${slug}/progress/`) });

  return (
    <QueryBoundary query={course}>
      {(c) => {
        const lessons = flatLessons(c).filter((l) => l.accessible);
        const fallback = progress.data?.next_lesson_id ?? lessons[0]?.id;
        if (!lessonId) {
          if (progress.isLoading) return <Spinner />;
          if (fallback) return <Navigate to={`/formations/${slug}/apprendre/${fallback}`} replace />;
          return <Container className="py-10"><Alert kind="info">Cette formation ne contient pas encore de leçon accessible.</Alert></Container>;
        }
        const current = Number(lessonId);
        return (
          <Container className="py-4">
            <div className="mb-3 flex items-center justify-between lg:hidden">
              <Link to={`/formations/${slug}`} className="link text-sm">← Présentation</Link>
              <button className="btn-secondary" onClick={() => setShowMenu((v) => !v)}>{showMenu ? "Fermer le sommaire" : "Sommaire"}</button>
            </div>
            <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
              <aside className={`${showMenu ? "block" : "hidden"} lg:block`}>
                <Sidebar slug={slug} course={c} progress={progress.data} current={current} />
              </aside>
              <div className="min-w-0">
                <LessonView key={current} slug={slug} lessonId={current} course={c} progress={progress.data} />
              </div>
            </div>
          </Container>
        );
      }}
    </QueryBoundary>
  );
}
