import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { Alert, Badge, Container, Empty, Field, Pagination, QueryBoundary, Section, Spinner } from "../components/ui";
import { ApiError, api, errorMessage, fieldErrors, qs } from "../lib/api";
import { formatDate, formatPrice } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { CourseDetail, Paginated, PaymentMethod, Plan, Subscription, Transaction } from "../lib/types";

const STATUS: Record<Transaction["status"], [string, "amber" | "green" | "red" | "gray"]> = {
  PENDING: ["En attente de vérification", "amber"],
  CONFIRMED: ["Confirmé", "green"],
  REFUSED: ["Refusé", "red"],
  REFUNDED: ["Remboursé", "gray"],
  CANCELED: ["Annulé", "gray"],
};

export function Checkout() {
  const { type = "", ref = "" } = useParams();
  const isCourse = type === "formation";
  useDocumentTitle("Paiement");
  const queryClient = useQueryClient();
  const course = useQuery({ queryKey: ["course", ref, true], enabled: isCourse, queryFn: () => api.get<CourseDetail>(`/api/catalog/courses/${ref}/`) });
  const plans = useQuery({ queryKey: ["plans"], enabled: !isCourse, queryFn: () => api.get<Plan[]>("/api/payments/plans/", { auth: false }) });
  const methods = useQuery({ queryKey: ["payment-methods"], queryFn: () => api.get<PaymentMethod[]>("/api/payments/methods/") });
  const plan = plans.data?.find((p) => String(p.id) === ref);

  const [form, setForm] = useState({ method: "", reference: "", payer_name: "", payer_phone: "", note: "" });
  const [proof, setProof] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const submit = useMutation({
    mutationFn: () => {
      const data = new FormData();
      if (isCourse && course.data) data.append("course", String(course.data.id));
      else if (plan) data.append("plan", String(plan.id));
      data.append("method", form.method);
      (["reference", "payer_name", "payer_phone", "note"] as const).forEach((k) => form[k] && data.append(k, form[k]));
      if (proof) data.append("proof", proof);
      return api.post<Transaction>("/api/payments/transactions/", data);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["transactions"] });
    },
    onError: (e) => setErrors(fieldErrors(e)),
  });

  const target = isCourse ? course.data && { title: course.data.title, price: course.data.price, currency: course.data.currency } : plan && { title: `Abonnement « ${plan.name} » (${plan.duration_days} jours)`, price: plan.price, currency: plan.currency };
  const loading = isCourse ? course.isLoading : plans.isLoading;
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setErrors({});
    if (!form.method) return setErrors({ method: "Choisissez un moyen de paiement." });
    submit.mutate();
  };

  if (loading || methods.isLoading) return <Container className="py-10"><Spinner /></Container>;
  if (!target) return <Container className="max-w-2xl py-10"><Alert kind="error">Achat introuvable.</Alert></Container>;
  if (isCourse && course.data && (course.data.has_full_access || !course.data.is_premium)) {
    return <Container className="max-w-2xl py-10"><Alert kind="success" title="Aucun paiement nécessaire">Vous avez déjà accès à cette formation.</Alert><Link className="btn-primary mt-4" to={`/formations/${ref}/apprendre`}>Aller à la formation</Link></Container>;
  }
  const conflict = submit.error instanceof ApiError && submit.error.status === 409;

  if (submit.isSuccess) {
    return (
      <Container className="max-w-2xl py-10">
        <Alert kind="success" title="Paiement déclaré ✔">
          Merci ! Notre équipe vérifie votre paiement. Votre accès sera activé dès la confirmation — vous serez notifié.
        </Alert>
        <Link className="btn-primary mt-4" to="/profil/paiements">Suivre mon paiement</Link>
      </Container>
    );
  }

  return (
    <Container className="max-w-3xl py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Finaliser votre achat</h1>
      <div className="card mt-4 flex items-center justify-between gap-3 p-4">
        <p className="font-semibold">{target.title}</p>
        <p className="text-xl font-extrabold">{formatPrice(target.price, target.currency)}</p>
      </div>

      <form onSubmit={onSubmit} className="mt-6 space-y-6">
        <Section title="1. Choisissez un moyen de paiement" subtitle="Effectuez le paiement avec l'un des moyens ci-dessous, puis renseignez la référence.">
          {methods.data && methods.data.length === 0 && <Alert kind="warning">Aucun moyen de paiement n'est disponible pour le moment.</Alert>}
          <div className="space-y-3">
            {methods.data?.map((m) => (
              <label key={m.id} className={`card block cursor-pointer p-4 ${form.method === String(m.id) ? "border-brand ring-2 ring-brand/30" : ""}`}>
                <div className="flex items-start gap-3">
                  <input type="radio" name="method" className="mt-1" checked={form.method === String(m.id)} onChange={() => setForm({ ...form, method: String(m.id) })} />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">{m.name}</p>
                    {m.beneficiary_name && <p className="text-sm">Bénéficiaire : <strong>{m.beneficiary_name}</strong></p>}
                    {m.account_number && <p className="text-sm">Numéro / compte : <strong className="font-mono">{m.account_number}</strong></p>}
                    {m.instructions && <p className="mt-2 whitespace-pre-line text-sm text-slate-600">{m.instructions}</p>}
                    {m.extra_info && <p className="mt-1 whitespace-pre-line text-xs text-slate-500">{m.extra_info}</p>}
                  </div>
                  {m.image && <img src={m.image} alt="" className="h-24 w-24 rounded-lg object-contain" loading="lazy" />}
                </div>
              </label>
            ))}
          </div>
          {errors.method && <p className="mt-2 text-sm text-red-600">{errors.method}</p>}
        </Section>

        <Section title="2. Déclarez votre paiement">
          <div className="card space-y-4 p-5">
            {submit.isError && !Object.keys(errors).length && <Alert kind="error">{errorMessage(submit.error)}</Alert>}
            {conflict && <Alert kind="warning">{errorMessage(submit.error)} <Link className="underline" to="/profil/paiements">Voir mes paiements</Link></Alert>}
            <Field label="Référence de la transaction" error={errors.reference} hint="Ex. numéro de transaction MVola / Orange Money, ou référence du virement."><input className="input" value={form.reference} onChange={set("reference")} maxLength={120} /></Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Nom du payeur"><input className="input" value={form.payer_name} onChange={set("payer_name")} maxLength={150} /></Field>
              <Field label="Numéro utilisé pour payer"><input className="input" inputMode="tel" value={form.payer_phone} onChange={set("payer_phone")} maxLength={40} /></Field>
            </div>
            <Field label="Preuve de paiement (capture d'écran ou PDF)" error={errors.proof} hint="Facultatif si vous avez indiqué la référence. 5 Mo maximum.">
              <input type="file" accept=".jpg,.jpeg,.png,.webp,.pdf" className="block w-full text-sm" onChange={(e) => setProof(e.target.files?.[0] ?? null)} />
            </Field>
            <Field label="Message (facultatif)"><textarea className="input min-h-20" value={form.note} onChange={set("note")} maxLength={2000} /></Field>
            <button className="btn-primary w-full" disabled={submit.isPending || !methods.data?.length}>{submit.isPending ? "Envoi…" : "J'ai payé — envoyer pour vérification"}</button>
            <p className="text-xs text-slate-500">Votre accès Premium est activé uniquement après confirmation du paiement par l'équipe.</p>
          </div>
        </Section>
      </form>
    </Container>
  );
}

function TransactionRow({ tx }: { tx: Transaction }) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["transactions"] });
  const cancel = useMutation({ mutationFn: () => api.post(`/api/payments/transactions/${tx.id}/cancel/`), onSuccess: refresh, onError: (e) => setError(errorMessage(e)) });
  const addProof = useMutation({
    mutationFn: (file: File) => {
      const data = new FormData();
      data.append("proof", file);
      return api.post(`/api/payments/transactions/${tx.id}/proof/`, data);
    },
    onSuccess: refresh,
    onError: (e) => setError(errorMessage(e)),
  });
  const [label, tone] = STATUS[tx.status];
  return (
    <li className="card p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">{tx.course ? tx.course.title : `Abonnement « ${tx.plan?.name} »`}</p>
          <p className="text-sm text-slate-500">{formatPrice(tx.amount, tx.currency)} · {tx.method.name} · {formatDate(tx.created_at, true)}</p>
          {tx.reference && <p className="font-mono text-xs text-slate-500">Réf. {tx.reference}</p>}
        </div>
        <Badge tone={tone}>{label}</Badge>
      </div>
      {tx.status === "REFUSED" && tx.refusal_reason && <p className="mt-2 rounded-lg bg-red-50 p-2 text-sm text-red-800">Motif du refus : {tx.refusal_reason}</p>}
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
      {tx.status === "PENDING" && (
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
          <label className="btn-secondary cursor-pointer">
            {tx.has_proof ? "Remplacer la preuve" : "Ajouter une preuve"}
            <input type="file" className="hidden" accept=".jpg,.jpeg,.png,.webp,.pdf" onChange={(e) => { const f = e.target.files?.[0]; if (f) addProof.mutate(f); }} />
          </label>
          <button className="btn-ghost text-red-600" onClick={() => window.confirm("Annuler ce paiement ?") && cancel.mutate()} disabled={cancel.isPending}>Annuler</button>
        </div>
      )}
      {tx.status === "CONFIRMED" && tx.course && <Link className="link mt-2 inline-block text-sm" to={`/formations/${tx.course.slug}/apprendre`}>Aller à la formation →</Link>}
    </li>
  );
}

export function MyPayments() {
  useDocumentTitle("Paiements et abonnements");
  const [page, setPage] = useState(1);
  const subs = useQuery({ queryKey: ["subscriptions"], queryFn: () => api.get<Subscription[]>("/api/payments/subscriptions/") });
  const txs = useQuery({ queryKey: ["transactions", page], queryFn: () => api.get<Paginated<Transaction>>(`/api/payments/transactions/${qs({ page })}`) });
  return (
    <Container className="max-w-3xl py-6">
      <h1 className="text-2xl font-bold sm:text-3xl">Paiements et abonnements</h1>
      <Section title="Mes abonnements">
        <QueryBoundary query={subs}>
          {(data) => data.length === 0 ? <Empty title="Aucun abonnement."><Link className="link" to="/tarifs">Voir les offres</Link></Empty> : (
            <ul className="space-y-2">
              {data.map((s) => (
                <li key={s.id} className="card flex items-center justify-between gap-3 p-4">
                  <div><p className="font-semibold">{s.plan.name}</p><p className="text-sm text-slate-500">jusqu'au {formatDate(s.ends_at)}</p></div>
                  <Badge tone={s.is_active ? "green" : s.status === "SUSPENDED" ? "amber" : "gray"}>{s.is_active ? "Actif" : s.status === "SUSPENDED" ? "Suspendu" : "Terminé"}</Badge>
                </li>
              ))}
            </ul>
          )}
        </QueryBoundary>
      </Section>
      <Section title="Mes paiements">
        <QueryBoundary query={txs}>
          {(data) => data.results.length === 0 ? <Empty title="Aucun paiement pour le moment." /> : (
            <>
              <ul className="space-y-3">{data.results.map((t) => <TransactionRow key={t.id} tx={t} />)}</ul>
              <Pagination page={page} count={data.count} onChange={setPage} />
            </>
          )}
        </QueryBoundary>
      </Section>
    </Container>
  );
}
