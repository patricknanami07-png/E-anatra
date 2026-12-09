import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";

import { Alert, Badge, Container, QueryBoundary } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { formatDate } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { Attempt, AssessmentInfo } from "../lib/types";

const KIND = { QUIZ: "Quiz", EXERCISE: "Exercice", EXAM: "Examen" } as const;
const POLICY: Record<string, string> = {
  NONE: "Les corrections ne sont pas affichées.",
  AFTER_SUBMIT: "Les corrections sont affichées dès que l'évaluation est corrigée.",
  AFTER_PASS: "Les corrections sont affichées seulement si vous réussissez.",
};

export default function Assessment() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const query = useQuery({ queryKey: ["assessment", id], queryFn: () => api.get<AssessmentInfo>(`/api/learn/assessments/${id}/`), retry: false });
  useDocumentTitle(query.data?.title);
  const start = useMutation({
    mutationFn: () => api.post<Attempt>(`/api/learn/assessments/${id}/start/`),
    onSuccess: (attempt) => navigate(`/evaluations/tentatives/${attempt.id}`),
  });

  return (
    <Container className="max-w-2xl py-6">
      <QueryBoundary query={query}>
        {(a) => (
          <div className="card space-y-4 p-6">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="brand">{KIND[a.kind]}</Badge>
              {a.is_required && <Badge tone="amber">Obligatoire</Badge>}
              {a.passed && <Badge tone="green">Réussi</Badge>}
            </div>
            <h1 className="text-2xl font-bold">{a.title}</h1>
            {a.instructions && <p className="whitespace-pre-line text-slate-700">{a.instructions}</p>}
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">Questions</dt><dd className="font-semibold">{a.questions_count} ({a.total_points} pts)</dd></div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">Note pour réussir</dt><dd className="font-semibold">{a.pass_score} %</dd></div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">Durée</dt><dd className="font-semibold">{a.time_limit_minutes ? `${a.time_limit_minutes} min (chronométré)` : "Sans limite"}</dd></div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">Tentatives</dt><dd className="font-semibold">{a.attempts_used}{a.max_attempts ? ` / ${a.max_attempts}` : ""}</dd></div>
              {a.best_percent !== null && <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">Meilleur résultat</dt><dd className="font-semibold">{a.best_percent} %</dd></div>}
              {a.retake_delay_hours > 0 && <div className="rounded-lg bg-slate-50 p-3"><dt className="text-slate-500">Délai avant de repasser</dt><dd className="font-semibold">{a.retake_delay_hours} h</dd></div>}
            </dl>
            <p className="text-xs text-slate-500">{POLICY[a.correction_policy]}</p>
            {a.time_limit_minutes && <Alert kind="warning">Le chronomètre démarre dès que vous commencez et ne s'arrête pas si vous quittez la page.</Alert>}

            {a.pending_grading && <Alert kind="info">Votre dernière tentative est en attente de correction par le formateur.</Alert>}
            {a.blocked_reason && !a.pending_grading && (
              <Alert kind="warning">
                {a.blocked_reason.detail}
                {a.blocked_reason.available_at && <> Disponible le {formatDate(a.blocked_reason.available_at, true)}.</>}
              </Alert>
            )}
            {start.isError && <Alert kind="error">{errorMessage(start.error)}</Alert>}

            <div className="flex flex-wrap gap-3">
              {a.in_progress_attempt_id ? (
                <Link className="btn-primary" to={`/evaluations/tentatives/${a.in_progress_attempt_id}`}>Reprendre ma tentative</Link>
              ) : (
                <button className="btn-primary" onClick={() => start.mutate()} disabled={!a.can_start || start.isPending}>
                  {start.isPending ? "Démarrage…" : a.attempts_used ? "Repasser" : "Commencer"}
                </button>
              )}
              <Link className="btn-secondary" to="/profil/evaluations">Mes tentatives</Link>
            </div>
          </div>
        )}
      </QueryBoundary>
    </Container>
  );
}
