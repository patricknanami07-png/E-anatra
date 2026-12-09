import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Alert, Badge, Container, Empty, Pagination, QueryBoundary, Section } from "../components/ui";
import { api, downloadBlob, errorMessage, qs } from "../lib/api";
import { formatDate } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { AppNotification, Certificate, MySanction, Paginated, Restriction } from "../lib/types";

// Les liens des notifications viennent du serveur : on les traduit vers les écrans qui existent.
function notificationTarget(link: string): string | null {
  if (!link || link.startsWith("/studio") || link.startsWith("/admin")) return null;
  if (link.startsWith("/certificats/")) return "/profil/certificats";
  if (link.startsWith("/communaute")) return "/communaute";
  if (link === "/defis" || link === "/profil/badges") return "/profil/progression";
  return link;
}

export function Notifications() {
  useDocumentTitle("Notifications");
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ["notifications", "list", page], queryFn: () => api.get<Paginated<AppNotification>>(`/api/me/notifications/${qs({ page })}`) });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const read = useMutation({ mutationFn: (id: number) => api.post(`/api/me/notifications/${id}/read/`), onSuccess: refresh });
  const readAll = useMutation({ mutationFn: () => api.post("/api/me/notifications/read-all/"), onSuccess: refresh });
  return (
    <Container className="max-w-3xl py-6">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-2xl font-bold sm:text-3xl">Notifications</h1>
        <button className="btn-secondary" onClick={() => readAll.mutate()} disabled={readAll.isPending || !(query.data?.unread_count)}>Tout marquer comme lu</button>
      </div>
      <div className="mt-4">
        <QueryBoundary query={query}>
          {(data) => data.results.length === 0 ? <Empty title="Aucune notification." /> : (
            <>
              <ul className="space-y-2">
                {data.results.map((n) => {
                  const target = notificationTarget(n.link);
                  return (
                    <li key={n.id}>
                      <button
                        className={`card w-full p-4 text-left ${n.is_read ? "" : "border-brand/40 bg-brand/5"}`}
                        onClick={() => { if (!n.is_read) read.mutate(n.id); if (target) navigate(target); }}
                      >
                        <div className="flex items-start justify-between gap-3">
                          <p className="font-semibold">{!n.is_read && <span className="mr-2 inline-block h-2 w-2 rounded-full bg-brand align-middle" />}{n.title}</p>
                          <span className="shrink-0 text-xs text-slate-400">{formatDate(n.created_at, true)}</span>
                        </div>
                        {n.message && <p className="mt-1 text-sm text-slate-600">{n.message}</p>}
                      </button>
                    </li>
                  );
                })}
              </ul>
              <Pagination page={page} count={data.count} onChange={setPage} />
            </>
          )}
        </QueryBoundary>
      </div>
    </Container>
  );
}

export function Certificates() {
  useDocumentTitle("Mes certificats");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const query = useQuery({ queryKey: ["certificates"], queryFn: () => api.get<Certificate[]>("/api/certificates/mine/") });
  const download = async (c: Certificate) => {
    setError(null);
    try {
      await downloadBlob(`/api/certificates/${c.identifier}/pdf/`, `certificat-${c.identifier}.pdf`);
    } catch (e) {
      setError(errorMessage(e));
    }
  };
  return (
    <Container className="max-w-3xl py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Mes certificats</h1>
      <p className="mt-1 text-sm text-slate-600">Certificats internes de l'académie, vérifiables en ligne grâce à leur identifiant et leur QR code.</p>
      {error && <div className="mt-4"><Alert kind="error">{error}</Alert></div>}
      <div className="mt-4 space-y-3">
        <QueryBoundary query={query}>
          {(data) => data.length === 0 ? <Empty title="Pas encore de certificat.">Terminez une formation qui délivre un certificat pour l'obtenir ici.</Empty> : (
            <>
              {data.map((c) => (
                <div key={c.identifier} className="card p-5">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-semibold">{c.course_title}</h2>
                    {c.status === "REVOKED" ? <Badge tone="red">Révoqué</Badge> : <Badge tone="green">Valide</Badge>}
                  </div>
                  <p className="mt-1 text-sm text-slate-600">Délivré le {formatDate(c.issued_at)} · {c.academy_name}</p>
                  <p className="mt-1 font-mono text-xs text-slate-500">{c.identifier}</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {c.status === "VALID" && <button className="btn-primary" onClick={() => download(c)}>Télécharger le PDF</button>}
                    <Link className="btn-secondary" to={`/verifier/${c.identifier}`}>Page de vérification</Link>
                    <button className="btn-ghost" onClick={async () => { await navigator.clipboard?.writeText(c.verify_url).catch(() => undefined); setCopied(c.identifier); }}>
                      {copied === c.identifier ? "Lien copié ✔" : "Copier le lien"}
                    </button>
                  </div>
                </div>
              ))}
            </>
          )}
        </QueryBoundary>
      </div>
    </Container>
  );
}

export function MyAttempts() {
  useDocumentTitle("Mes évaluations");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["my-attempts", page],
    queryFn: () => api.get<Paginated<{ id: number; number: number; status: string; submitted_at: string | null; started_at: string; score_percent: string | null; passed: boolean | null; assessment: { id: number; title: string; kind: string }; course: { slug: string; title: string } }>>(`/api/me/attempts/${qs({ page })}`),
  });
  return (
    <Container className="max-w-3xl py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Mes évaluations</h1>
      <div className="mt-4">
        <QueryBoundary query={query}>
          {(data) => data.results.length === 0 ? <Empty title="Aucune tentative pour le moment." /> : (
            <>
              <ul className="space-y-2">
                {data.results.map((a) => (
                  <li key={a.id}>
                    <Link to={`/evaluations/tentatives/${a.id}`} className="card flex items-center justify-between gap-3 p-4 hover:shadow-md">
                      <div className="min-w-0">
                        <p className="truncate font-semibold">{a.assessment.title}</p>
                        <p className="truncate text-xs text-slate-500">{a.course.title} · tentative n° {a.number} · {formatDate(a.started_at, true)}</p>
                      </div>
                      {a.status === "GRADED" ? <Badge tone={a.passed ? "green" : "red"}>{a.score_percent} %</Badge> : a.status === "SUBMITTED" ? <Badge tone="amber">À corriger</Badge> : <Badge tone="brand">En cours</Badge>}
                    </Link>
                  </li>
                ))}
              </ul>
              <Pagination page={page} count={data.count} onChange={setPage} />
            </>
          )}
        </QueryBoundary>
      </div>
    </Container>
  );
}

export function Sanctions() {
  useDocumentTitle("Sanctions et restrictions");
  const restrictions = useQuery({ queryKey: ["restrictions"], queryFn: () => api.get<{ restrictions: Restriction[]; warnings: number }>("/api/me/restrictions/") });
  const history = useQuery({ queryKey: ["sanctions"], queryFn: () => api.get<Paginated<MySanction>>("/api/me/sanctions/") });
  return (
    <Container className="max-w-3xl py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Sanctions et restrictions</h1>
      <p className="mt-1 text-sm text-slate-600">Le règlement de la communauté s'applique à tous. En cas de désaccord, contactez l'équipe via la page <Link className="link" to="/contact">Contact</Link>.</p>
      <Section title="En cours">
        <QueryBoundary query={restrictions}>
          {(data) => data.restrictions.length === 0 ? <Alert kind="success">Aucune restriction en cours. {data.warnings > 0 && `Avertissements reçus : ${data.warnings}.`}</Alert> : (
            <div className="space-y-3">{data.restrictions.map((r, i) => <Alert key={i} kind="warning" title={r.detail}>Motif : {r.reason}</Alert>)}</div>
          )}
        </QueryBoundary>
      </Section>
      <Section title="Historique">
        <QueryBoundary query={history}>
          {(data) => data.results.length === 0 ? <Empty title="Aucune sanction enregistrée." /> : (
            <ul className="space-y-2">
              {data.results.map((s) => (
                <li key={s.id} className="card flex items-center justify-between gap-3 p-4 text-sm">
                  <div><p className="font-semibold">{s.level_label}</p><p className="text-slate-500">{s.reason_label} · {formatDate(s.created_at)}</p></div>
                  {s.lifted_at ? <Badge tone="green">Levée</Badge> : s.is_active ? <Badge tone="red">En cours</Badge> : <Badge>Terminée</Badge>}
                </li>
              ))}
            </ul>
          )}
        </QueryBoundary>
      </Section>
    </Container>
  );
}
