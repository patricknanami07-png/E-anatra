import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";

import CourseCard from "../components/CourseCard";
import { Container, Empty, Pagination, QueryBoundary, Spinner } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useDocumentTitle } from "../lib/hooks";
import type { CourseCard as Course, Paginated, School } from "../lib/types";

export default function Catalog() {
  useDocumentTitle("Formations");
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const get = (key: string) => params.get(key) ?? "";
  const page = Number(get("page") || 1);

  const schools = useQuery({ queryKey: ["schools"], queryFn: () => api.get<School[]>("/api/catalog/schools/", { auth: false }) });
  const filters = { q: get("q"), school: get("school"), category: get("category"), level: get("level"), access: get("access"), ordering: get("ordering"), page };
  const courses = useQuery({
    queryKey: ["courses", filters, !!user],
    queryFn: () => api.get<Paginated<Course>>(`/api/catalog/courses/${qs(filters)}`, { auth: !!user }),
    placeholderData: (previous) => previous,
  });

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([key, value]) => (value ? next.set(key, value) : next.delete(key)));
    if (!("page" in changes)) next.delete("page");
    if ("school" in changes) next.delete("category");
    setParams(next, { replace: true });
  };
  const categories = schools.data?.find((s) => s.slug === get("school"))?.categories ?? [];

  return (
    <Container className="py-8">
      <h1 className="text-2xl font-bold sm:text-3xl">Catalogue des formations</h1>
      <p className="mt-1 text-slate-600">Recherchez par thème, école, niveau ou type d'accès.</p>

      <div className="card mt-6 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <input className="input sm:col-span-2 lg:col-span-4" type="search" placeholder="Rechercher une formation, une compétence…" value={get("q")} onChange={(e) => update({ q: e.target.value })} aria-label="Rechercher" />
        <select className="input" value={get("school")} onChange={(e) => update({ school: e.target.value })} aria-label="École">
          <option value="">Toutes les écoles</option>
          {schools.data?.map((s) => <option key={s.id} value={s.slug}>{s.name}</option>)}
        </select>
        <select className="input" value={get("category")} onChange={(e) => update({ category: e.target.value })} disabled={!categories.length} aria-label="Catégorie">
          <option value="">Toutes les catégories</option>
          {categories.map((c) => <option key={c.id} value={c.slug}>{c.name} ({c.courses_count})</option>)}
        </select>
        <select className="input" value={get("level")} onChange={(e) => update({ level: e.target.value })} aria-label="Niveau">
          <option value="">Tous les niveaux</option>
          <option value="DEBUTANT">Débutant</option>
          <option value="INTERMEDIAIRE">Intermédiaire</option>
          <option value="AVANCE">Avancé</option>
          <option value="PROFESSIONNEL">Professionnel</option>
        </select>
        <select className="input" value={get("access")} onChange={(e) => update({ access: e.target.value })} aria-label="Accès">
          <option value="">Gratuit et Premium</option>
          <option value="free">Gratuit</option>
          <option value="premium">Premium</option>
        </select>
        <select className="input" value={get("ordering")} onChange={(e) => update({ ordering: e.target.value })} aria-label="Tri">
          <option value="">Plus récentes</option>
          <option value="popular">Plus populaires</option>
          <option value="title">Ordre alphabétique</option>
          <option value="price">Prix croissant</option>
          <option value="-price">Prix décroissant</option>
        </select>
      </div>

      <div className="mt-6">
        {courses.isLoading ? <Spinner /> : (
          <QueryBoundary query={courses}>
            {(data) => data.results.length === 0 ? (
              <Empty title="Aucune formation ne correspond à votre recherche.">Essayez d'enlever un filtre.</Empty>
            ) : (
              <>
                <p className="mb-3 text-sm text-slate-500">{data.count} formation{data.count > 1 ? "s" : ""}</p>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {data.results.map((course) => <CourseCard key={course.id} course={course} />)}
                </div>
                <Pagination page={page} count={data.count} onChange={(p) => update({ page: String(p) })} />
              </>
            )}
          </QueryBoundary>
        )}
      </div>
    </Container>
  );
}
