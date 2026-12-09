import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import RichText from "../components/RichText";
import { Alert, Badge, Container, QueryBoundary } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDuration, formatPrice, levelLabel } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { CourseDetail as Detail, LessonNode } from "../lib/types";

const LESSON_ICON: Record<LessonNode["lesson_type"], string> = { VIDEO: "▶️", TEXT: "📄", DOCUMENT: "📎" };

export default function CourseDetail() {
  const { slug = "" } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["course", slug, !!user], queryFn: () => api.get<Detail>(`/api/catalog/courses/${slug}/`, { auth: !!user }) });
  useDocumentTitle(query.data?.title);

  const enroll = useMutation({
    mutationFn: () => api.post(`/api/catalog/courses/${slug}/enroll/`),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["course", slug] });
      navigate(`/formations/${slug}/apprendre`);
    },
  });
  const favorite = useMutation({
    mutationFn: (isFavorite: boolean) => (isFavorite ? api.del(`/api/catalog/courses/${slug}/favorite/`) : api.post(`/api/catalog/courses/${slug}/favorite/`)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["course", slug] }),
  });
  const loginUrl = `/connexion?next=${encodeURIComponent(location.pathname)}`;

  return (
    <QueryBoundary query={query}>
      {(course) => (
        <>
          <section className="bg-slate-900 text-white">
            <Container className="grid gap-6 py-8 md:grid-cols-3">
              <div className="md:col-span-2">
                <div className="mb-3 flex flex-wrap gap-2">
                  <Badge tone={course.is_premium ? "purple" : "green"}>{course.is_premium ? "Premium" : "Gratuit"}</Badge>
                  <Badge>{levelLabel(course.level)}</Badge>
                  <Badge>{course.school.name}</Badge>
                </div>
                <h1 className="text-2xl font-extrabold sm:text-4xl">{course.title}</h1>
                <p className="mt-3 text-slate-200">{course.summary}</p>
                <p className="mt-4 text-sm text-slate-300">
                  Par <span className="font-semibold text-white">{course.instructor.full_name}</span> · {course.lessons_count} leçons
                  {course.duration_minutes ? ` · ${formatDuration(course.duration_minutes)}` : ""}
                </p>
              </div>
              <div className="card self-start p-5 text-slate-900">
                {course.cover && <img src={course.cover} alt="" className="mb-4 aspect-video w-full rounded-lg object-cover" />}
                {course.is_premium && !course.has_full_access && <p className="mb-3 text-2xl font-extrabold">{formatPrice(course.price, course.currency)}</p>}
                <div className="space-y-2">
                  {!user ? (
                    <>
                      <Link to={loginUrl} className="btn-primary w-full">Se connecter pour commencer</Link>
                      <Link to="/inscription" className="btn-secondary w-full">Créer un compte gratuit</Link>
                    </>
                  ) : course.has_full_access ? (
                    <Link to={`/formations/${slug}/apprendre`} className="btn-primary w-full">{course.is_enrolled ? "Continuer la formation" : "Commencer"}</Link>
                  ) : course.is_premium ? (
                    <>
                      <Link to={`/paiement/formation/${slug}`} className="btn-primary w-full">Débloquer cette formation</Link>
                      <Link to="/tarifs" className="btn-secondary w-full">Voir les abonnements</Link>
                    </>
                  ) : (
                    <button className="btn-primary w-full" onClick={() => enroll.mutate()} disabled={enroll.isPending}>
                      {enroll.isPending ? "Inscription…" : "S'inscrire gratuitement"}
                    </button>
                  )}
                  {user && (
                    <button className="btn-ghost w-full" onClick={() => favorite.mutate(course.is_favorite)} disabled={favorite.isPending}>
                      {course.is_favorite ? "★ Retirer des favoris" : "☆ Ajouter aux favoris"}
                    </button>
                  )}
                </div>
                {enroll.isError && <div className="mt-3"><Alert kind="error">{errorMessage(enroll.error)}</Alert></div>}
              </div>
            </Container>
          </section>

          <Container className="grid gap-8 py-8 md:grid-cols-3">
            <div className="space-y-8 md:col-span-2">
              {course.disclaimer && <Alert kind="warning" title="À savoir">{course.disclaimer}</Alert>}
              {course.description && <div><h2 className="mb-3 text-xl font-bold">Présentation</h2><RichText text={course.description} /></div>}
              {course.objectives && <div><h2 className="mb-3 text-xl font-bold">Objectifs pédagogiques</h2><RichText text={course.objectives} /></div>}
              {course.skills && <div><h2 className="mb-3 text-xl font-bold">Compétences visées</h2><RichText text={course.skills} /></div>}
              {course.prerequisites && <div><h2 className="mb-3 text-xl font-bold">Niveau requis</h2><RichText text={course.prerequisites} /></div>}
              {course.success_criteria && <div><h2 className="mb-3 text-xl font-bold">Critères de réussite</h2><RichText text={course.success_criteria} /></div>}
            </div>

            <aside>
              <h2 className="mb-3 text-xl font-bold">Programme</h2>
              <div className="space-y-3">
                {course.modules.map((module, index) => (
                  <details key={module.id} className="card overflow-hidden" open={index === 0}>
                    <summary className="cursor-pointer select-none px-4 py-3 font-semibold">
                      {module.title}
                      {module.is_free_preview && <span className="ml-2"><Badge tone="green">Aperçu gratuit</Badge></span>}
                    </summary>
                    <div className="border-t border-slate-100 px-4 py-2">
                      {module.chapters.map((chapter) => (
                        <div key={chapter.id} className="py-2">
                          <p className="text-sm font-medium text-slate-700">{chapter.title}</p>
                          <ul className="mt-1 space-y-1">
                            {chapter.lessons.map((lesson) => (
                              <li key={lesson.id} className="flex items-center justify-between gap-2 text-sm text-slate-600">
                                <span className="min-w-0 truncate">
                                  <span aria-hidden>{lesson.accessible ? LESSON_ICON[lesson.lesson_type] : "🔒"}</span>{" "}
                                  {user && lesson.accessible ? <Link className="hover:underline" to={`/formations/${slug}/apprendre/${lesson.id}`}>{lesson.title}</Link> : lesson.title}
                                </span>
                                <span className="shrink-0 text-xs text-slate-400">{lesson.is_free && !course.has_full_access ? "Gratuit" : formatDuration(lesson.duration_minutes)}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  </details>
                ))}
              </div>
            </aside>
          </Container>
        </>
      )}
    </QueryBoundary>
  );
}
