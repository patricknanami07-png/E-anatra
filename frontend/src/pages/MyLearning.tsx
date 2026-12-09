import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import CourseCard from "../components/CourseCard";
import { Container, Empty, Pagination, QueryBoundary } from "../components/ui";
import { api, qs } from "../lib/api";
import { useDocumentTitle } from "../lib/hooks";
import type { CourseCard as Course, Paginated } from "../lib/types";

export default function MyLearning() {
  useDocumentTitle("Mes formations");
  const [tab, setTab] = useState<"enrollments" | "favorites">("enrollments");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["my-courses", tab, page],
    queryFn: () => api.get<Paginated<Course>>(`/api/me/${tab}/${qs({ page })}`),
    placeholderData: (previous) => previous,
  });
  return (
    <Container className="py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Mes formations</h1>
      <div className="mt-4 inline-flex rounded-lg bg-slate-200 p-1 text-sm font-medium" role="tablist">
        {([["enrollments", "Mes inscriptions"], ["favorites", "Favoris"]] as const).map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => { setTab(key); setPage(1); }} className={`rounded-md px-4 py-2 ${tab === key ? "bg-white shadow" : "text-slate-600"}`}>{label}</button>
        ))}
      </div>
      <div className="mt-6">
        <QueryBoundary query={query}>
          {(data) => data.results.length === 0 ? (
            <Empty title={tab === "favorites" ? "Aucun favori pour le moment." : "Vous n'êtes inscrit à aucune formation."}>
              <Link className="link" to="/formations">Découvrir le catalogue</Link>
            </Empty>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{data.results.map((c) => <CourseCard key={c.id} course={c} />)}</div>
              <Pagination page={page} count={data.count} onChange={setPage} />
            </>
          )}
        </QueryBoundary>
      </div>
    </Container>
  );
}
