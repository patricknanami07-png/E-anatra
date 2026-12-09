import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Alert, Badge, Container, ProgressBar, QueryBoundary } from "../components/ui";
import { ApiError, api, errorMessage } from "../lib/api";
import { formatClock } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { Attempt, AttemptQuestion } from "../lib/types";

type AnswerState = { choices: number[]; text: string; file: { answer_id: number; original_name: string } | null };

function initialAnswers(attempt: Attempt): Record<number, AnswerState> {
  const state: Record<number, AnswerState> = {};
  for (const q of attempt.questions) state[q.id] = { choices: q.answer?.choices ?? [], text: q.answer?.text ?? "", file: q.answer?.file ?? null };
  return state;
}

function TakeAttempt({ attempt }: { attempt: Attempt }) {
  const queryClient = useQueryClient();
  const [answers, setAnswers] = useState<Record<number, AnswerState>>(() => initialAnswers(attempt));
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<"idle" | "saving" | "saved">("idle");
  const endAt = useRef<number | null>(attempt.seconds_remaining !== null ? Date.now() + attempt.seconds_remaining * 1000 : null);
  const [left, setLeft] = useState<number | null>(attempt.seconds_remaining);
  const timer = useRef<number | undefined>(undefined);
  const latest = useRef(answers);
  latest.current = answers;
  const submitted = useRef(false);

  const payload = useCallback(() => ({
    answers: attempt.questions
      .filter((q) => q.kind !== "FILE")
      .map((q) => {
        const a = latest.current[q.id];
        return q.kind === "SINGLE" || q.kind === "MULTIPLE" ? { question: q.id, choices: a.choices } : { question: q.id, text: a.text };
      }),
  }), [attempt.questions]);

  const save = useCallback(async () => {
    setSaved("saving");
    try {
      await api.put(`/api/learn/attempts/${attempt.id}/answers/`, payload());
      setSaved("saved");
    } catch (e) {
      setSaved("idle");
      if (e instanceof ApiError && e.code === "attempt_closed") await queryClient.invalidateQueries({ queryKey: ["attempt", String(attempt.id)] });
      else setError(errorMessage(e));
    }
  }, [attempt.id, payload, queryClient]);

  const schedule = () => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(save, 800);
  };

  const submit = useMutation({
    mutationFn: async () => {
      window.clearTimeout(timer.current);
      await api.put(`/api/learn/attempts/${attempt.id}/answers/`, payload());
      return api.post<Attempt>(`/api/learn/attempts/${attempt.id}/submit/`);
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["attempt", String(attempt.id)], data);
      for (const key of ["assessment", "assessments", "dashboard", "progress", "eligibility", "notifications", "my-attempts"]) queryClient.invalidateQueries({ queryKey: [key] });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.code === "attempt_closed") queryClient.invalidateQueries({ queryKey: ["attempt", String(attempt.id)] });
      else setError(errorMessage(e));
    },
  });

  useEffect(() => {
    if (endAt.current === null) return;
    const tick = window.setInterval(() => {
      const remaining = Math.max(0, Math.round((endAt.current! - Date.now()) / 1000));
      setLeft(remaining);
      if (remaining <= 0 && !submitted.current) {
        submitted.current = true;
        submit.mutate();
      }
    }, 1000);
    return () => window.clearInterval(tick);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const set = (id: number, change: Partial<AnswerState>) => {
    setAnswers((prev) => ({ ...prev, [id]: { ...prev[id], ...change } }));
    schedule();
  };

  const upload = async (q: AttemptQuestion, file: File) => {
    setError(null);
    const form = new FormData();
    form.append("question", String(q.id));
    form.append("file", file);
    try {
      const res = await api.post<{ answer_id: number; original_name: string }>(`/api/learn/attempts/${attempt.id}/files/`, form);
      setAnswers((prev) => ({ ...prev, [q.id]: { ...prev[q.id], file: res } }));
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const confirmSubmit = () => {
    if (window.confirm("Soumettre définitivement cette tentative ?")) {
      submitted.current = true;
      submit.mutate();
    }
  };

  return (
    <div className="space-y-6">
      <div className="sticky top-16 z-10 -mx-4 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur sm:mx-0 sm:rounded-xl sm:border">
        <div>
          <p className="font-semibold">{attempt.assessment.title}</p>
          <p className="text-xs text-slate-500">Tentative n° {attempt.number} · {saved === "saving" ? "Enregistrement…" : saved === "saved" ? "Réponses enregistrées ✔" : "Enregistrement automatique"}</p>
        </div>
        {left !== null && <span className={`rounded-lg px-3 py-1.5 font-mono text-lg font-bold ${left < 60 ? "bg-red-100 text-red-700" : "bg-slate-100"}`} role="timer">{formatClock(left)}</span>}
      </div>

      {error && <Alert kind="error">{error}</Alert>}

      {attempt.questions.map((q, index) => {
        const a = answers[q.id];
        return (
          <fieldset key={q.id} className="card p-5">
            <legend className="sr-only">Question {index + 1}</legend>
            <p className="text-xs font-semibold text-slate-500">Question {index + 1} · {q.points} point{q.points > 1 ? "s" : ""}</p>
            <p className="mt-1 whitespace-pre-line font-medium text-slate-900">{q.prompt}</p>
            <div className="mt-3 space-y-2">
              {q.kind === "SINGLE" && q.choices.map((c) => (
                <label key={c.id} className="flex cursor-pointer items-center gap-3 rounded-lg border border-slate-200 px-3 py-2.5 text-sm hover:bg-slate-50">
                  <input type="radio" name={`q${q.id}`} checked={a.choices.includes(c.id)} onChange={() => set(q.id, { choices: [c.id] })} /> {c.text}
                </label>
              ))}
              {q.kind === "MULTIPLE" && (
                <>
                  <p className="text-xs text-slate-500">Plusieurs réponses possibles.</p>
                  {q.choices.map((c) => (
                    <label key={c.id} className="flex cursor-pointer items-center gap-3 rounded-lg border border-slate-200 px-3 py-2.5 text-sm hover:bg-slate-50">
                      <input type="checkbox" checked={a.choices.includes(c.id)} onChange={(e) => set(q.id, { choices: e.target.checked ? [...a.choices, c.id] : a.choices.filter((x) => x !== c.id) })} /> {c.text}
                    </label>
                  ))}
                </>
              )}
              {q.kind === "TEXT" && <input className="input" value={a.text} onChange={(e) => set(q.id, { text: e.target.value })} placeholder="Votre réponse" maxLength={10000} />}
              {q.kind === "OPEN" && <textarea className="input min-h-32" value={a.text} onChange={(e) => set(q.id, { text: e.target.value })} placeholder="Rédigez votre réponse" maxLength={10000} />}
              {q.kind === "FILE" && (
                <div>
                  <input type="file" className="block w-full text-sm" accept=".pdf,.jpg,.jpeg,.png,.webp,.docx,.xlsx,.pptx,.csv,.txt,.zip" onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(q, f); }} />
                  {a.file && <p className="mt-2 text-sm text-green-700">📎 Fichier envoyé : {a.file.original_name}</p>}
                  <p className="mt-1 text-xs text-slate-500">PDF, image, Word, Excel, PowerPoint, CSV, TXT ou ZIP.</p>
                </div>
              )}
            </div>
          </fieldset>
        );
      })}

      <div className="flex justify-end">
        <button className="btn-primary" onClick={confirmSubmit} disabled={submit.isPending}>{submit.isPending ? "Envoi…" : "Soumettre mes réponses"}</button>
      </div>
    </div>
  );
}

function Result({ attempt }: { attempt: Attempt }) {
  const graded = attempt.status === "GRADED";
  const percent = Number(attempt.score_percent ?? 0);
  return (
    <div className="space-y-6">
      <div className="card p-6 text-center">
        <p className="text-sm text-slate-500">{attempt.assessment.title} · tentative n° {attempt.number}</p>
        {graded ? (
          <>
            <p className="mt-2 text-5xl font-extrabold">{percent.toLocaleString("fr-FR")} %</p>
            <p className="mt-2">{attempt.passed ? <Badge tone="green">Réussi</Badge> : <Badge tone="red">Non réussi (minimum {attempt.assessment.pass_score} %)</Badge>}</p>
            <div className="mx-auto mt-4 max-w-xs"><ProgressBar value={percent} label="Résultat" /></div>
            <p className="mt-2 text-sm text-slate-500">{attempt.score} / {attempt.total_points} points</p>
          </>
        ) : (
          <>
            <p className="mt-2 text-4xl" aria-hidden>⏳</p>
            <p className="mt-2 font-semibold">Soumis — en attente de correction</p>
            <p className="text-sm text-slate-500">Vous serez notifié dès que votre formateur aura corrigé votre travail.</p>
          </>
        )}
        {attempt.feedback && <p className="mx-auto mt-4 max-w-xl rounded-lg bg-slate-50 p-3 text-left text-sm"><span className="font-semibold">Commentaire du formateur : </span>{attempt.feedback}</p>}
      </div>

      {graded && attempt.questions.map((q, i) => (
        <div key={q.id} className="card p-5">
          <div className="flex items-start justify-between gap-3">
            <p className="font-medium">{i + 1}. {q.prompt}</p>
            <span className="shrink-0 text-sm font-semibold">{q.points_awarded ?? 0} / {q.points}</span>
          </div>
          {(q.kind === "SINGLE" || q.kind === "MULTIPLE") && (
            <ul className="mt-3 space-y-1.5 text-sm">
              {q.choices.map((c) => {
                const mine = q.answer?.choices.includes(c.id);
                const correct = c.is_correct;
                return (
                  <li key={c.id} className={`rounded-lg border px-3 py-2 ${correct ? "border-green-300 bg-green-50" : mine ? "border-red-300 bg-red-50" : "border-slate-200"}`}>
                    {mine ? "● " : "○ "}{c.text}{correct ? " ✔" : ""}
                  </li>
                );
              })}
            </ul>
          )}
          {(q.kind === "TEXT" || q.kind === "OPEN") && <p className="mt-3 whitespace-pre-line rounded-lg bg-slate-50 p-3 text-sm">{q.answer?.text || <em className="text-slate-400">Pas de réponse</em>}</p>}
          {q.kind === "FILE" && <p className="mt-3 text-sm">{q.answer?.file ? `📎 ${q.answer.file.original_name}` : <em className="text-slate-400">Aucun fichier</em>}</p>}
          {q.accepted_answers && q.accepted_answers.length > 0 && <p className="mt-2 text-xs text-slate-500">Réponse attendue : {q.accepted_answers.join(" / ")}</p>}
          {q.feedback && <p className="mt-3 rounded-lg bg-blue-50 p-3 text-sm text-blue-900"><span className="font-semibold">Formateur : </span>{q.feedback}</p>}
          {q.explanation && <p className="mt-3 text-sm text-slate-600"><span className="font-semibold">Explication : </span>{q.explanation}</p>}
        </div>
      ))}
      {graded && !attempt.corrections_visible && <Alert kind="info">Les bonnes réponses ne sont pas affichées pour cette évaluation.</Alert>}

      <div className="flex flex-wrap gap-3">
        <Link className="btn-primary" to={`/evaluations/${attempt.assessment.id}`}>Retour à l'évaluation</Link>
        <Link className="btn-secondary" to="/profil/evaluations">Mes tentatives</Link>
      </div>
    </div>
  );
}

export default function AttemptPage() {
  const { id = "" } = useParams();
  const query = useQuery({ queryKey: ["attempt", id], queryFn: () => api.get<Attempt>(`/api/learn/attempts/${id}/`), staleTime: 0, refetchOnMount: "always" });
  useDocumentTitle(query.data?.assessment.title);
  return (
    <Container className="max-w-3xl py-4">
      <QueryBoundary query={query}>
        {(attempt) => (attempt.status === "IN_PROGRESS" ? <TakeAttempt key={attempt.id} attempt={attempt} /> : <Result attempt={attempt} />)}
      </QueryBoundary>
    </Container>
  );
}
