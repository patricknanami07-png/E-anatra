import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import RichText from "../components/RichText";
import { Alert, Avatar, Container, Empty, Field, QueryBoundary, Spinner } from "../components/ui";
import { api, errorMessage, fieldErrors } from "../lib/api";
import { formatDate, formatPrice } from "../lib/format";
import { useDocumentTitle, useSettings } from "../lib/hooks";
import type { FaqItem, Instructor, Legal as LegalData, Plan, VerifyResult } from "../lib/types";

export function Pricing() {
  useDocumentTitle("Tarifs et abonnements");
  const plans = useQuery({ queryKey: ["plans"], queryFn: () => api.get<Plan[]>("/api/payments/plans/", { auth: false }) });
  return (
    <Container className="py-8">
      <h1 className="text-2xl font-bold sm:text-3xl">Tarifs et abonnements</h1>
      <p className="mt-2 max-w-2xl text-slate-600">
        Commencez gratuitement : de nombreuses formations, leçons, quiz et la communauté publique sont accessibles sans payer.
        Passez Premium pour les formations avancées, les missions supplémentaires et les ressources exclusives.
      </p>
      <div className="mt-6">
        <QueryBoundary query={plans}>
          {(data) => data.length === 0 ? (
            <Empty title="Les offres d'abonnement seront bientôt disponibles.">
              <Link className="link" to="/formations?access=premium">Voir les formations Premium à l'unité</Link>
            </Empty>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {data.map((plan) => (
                <div key={plan.id} className="card flex flex-col p-6">
                  <h2 className="text-lg font-bold">{plan.name}</h2>
                  <p className="mt-3 text-3xl font-extrabold">{formatPrice(plan.price, plan.currency)}</p>
                  <p className="text-sm text-slate-500">pour {plan.duration_days} jours</p>
                  {plan.description && <p className="mt-3 text-sm text-slate-600">{plan.description}</p>}
                  <p className="mt-3 text-xs text-slate-500">
                    {plan.schools.length ? `Écoles incluses : ${plan.schools.map((s) => s.name).join(", ")}` : "Toutes les formations Premium"}
                  </p>
                  <Link to={`/paiement/offre/${plan.id}`} className="btn-primary mt-5">Choisir cette offre</Link>
                </div>
              ))}
            </div>
          )}
        </QueryBoundary>
      </div>
      <div className="card mt-8 p-5 text-sm text-slate-600">
        <p className="font-semibold text-slate-900">Comment payer ?</p>
        <p className="mt-1">Payez par Mobile Money ou virement, puis indiquez la référence de votre paiement (et une capture si possible). Notre équipe vérifie et active votre accès.</p>
      </div>
    </Container>
  );
}

export function Instructors() {
  useDocumentTitle("Nos formateurs");
  const query = useQuery({ queryKey: ["instructors"], queryFn: () => api.get<Instructor[]>("/api/catalog/instructors/", { auth: false }) });
  return (
    <Container className="py-8">
      <h1 className="text-2xl font-bold sm:text-3xl">Nos formateurs</h1>
      <div className="mt-6">
        <QueryBoundary query={query}>
          {(data) => data.length === 0 ? <Empty title="Les formateurs seront présentés dès la publication des premières formations." /> : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {data.map((i) => (
                <div key={i.id} className="card flex gap-4 p-5">
                  <Avatar src={i.avatar} name={i.full_name} size={56} />
                  <div>
                    <h2 className="font-semibold">{i.full_name}</h2>
                    <p className="text-xs text-slate-500">{i.courses_count} formation{i.courses_count > 1 ? "s" : ""}</p>
                    {i.bio && <p className="mt-2 text-sm text-slate-600">{i.bio}</p>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </QueryBoundary>
      </div>
    </Container>
  );
}

export function Faq() {
  useDocumentTitle("Questions fréquentes");
  const query = useQuery({ queryKey: ["faq"], queryFn: () => api.get<FaqItem[]>("/api/public/faq/", { auth: false }) });
  return (
    <Container className="max-w-3xl py-8">
      <h1 className="text-2xl font-bold sm:text-3xl">Questions fréquentes</h1>
      <div className="mt-6 space-y-3">
        <QueryBoundary query={query}>
          {(data) => data.length === 0 ? (
            <Empty title="Aucune question pour le moment.">Une question ? <Link className="link" to="/contact">Écrivez-nous</Link>.</Empty>
          ) : (
            <>
              {data.map((item) => (
                <details key={item.id} className="card px-4 py-3">
                  <summary className="cursor-pointer select-none font-semibold">{item.question}</summary>
                  <div className="mt-3"><RichText text={item.answer} /></div>
                </details>
              ))}
            </>
          )}
        </QueryBoundary>
      </div>
    </Container>
  );
}

export function Contact() {
  useDocumentTitle("Contact");
  const { data: settings } = useSettings();
  const [form, setForm] = useState({ name: "", email: "", subject: "", message: "", website: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const send = useMutation({
    mutationFn: () => api.post("/api/public/contact/", form, { auth: false }),
    onError: (e) => setErrors(fieldErrors(e)),
  });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setErrors({});
    send.mutate();
  };
  return (
    <Container className="max-w-2xl py-8">
      <h1 className="text-2xl font-bold sm:text-3xl">Nous contacter</h1>
      {settings && (settings.contact_email || settings.contact_phone) && (
        <p className="mt-2 text-sm text-slate-600">{[settings.contact_email, settings.contact_phone].filter(Boolean).join(" · ")}</p>
      )}
      {send.isSuccess ? (
        <div className="mt-6"><Alert kind="success" title="Message envoyé">Merci ! Nous vous répondrons dès que possible.</Alert></div>
      ) : (
        <form onSubmit={submit} className="card mt-6 space-y-4 p-5">
          {send.isError && !Object.keys(errors).length && <Alert kind="error">{errorMessage(send.error)}</Alert>}
          <Field label="Votre nom" error={errors.name}><input className="input" value={form.name} onChange={set("name")} required maxLength={120} /></Field>
          <Field label="Votre e-mail" error={errors.email}><input className="input" type="email" value={form.email} onChange={set("email")} required /></Field>
          <Field label="Objet" error={errors.subject}><input className="input" value={form.subject} onChange={set("subject")} required maxLength={200} /></Field>
          <Field label="Message" error={errors.message}><textarea className="input min-h-32" value={form.message} onChange={set("message")} required maxLength={5000} /></Field>
          <div className="hidden" aria-hidden>
            <label>Ne pas remplir<input tabIndex={-1} autoComplete="off" value={form.website} onChange={set("website")} /></label>
          </div>
          <button className="btn-primary w-full" disabled={send.isPending}>{send.isPending ? "Envoi…" : "Envoyer"}</button>
        </form>
      )}
    </Container>
  );
}

const LEGAL_TITLES = {
  terms: ["Conditions générales", "terms_of_service"],
  privacy: ["Politique de confidentialité", "privacy_policy"],
  rules: ["Règlement de la communauté", "community_rules"],
} as const;

export function Legal({ kind }: { kind: keyof typeof LEGAL_TITLES }) {
  const [title, field] = LEGAL_TITLES[kind];
  useDocumentTitle(title);
  const query = useQuery({ queryKey: ["legal"], queryFn: () => api.get<LegalData>("/api/public/legal/", { auth: false }), staleTime: 5 * 60_000 });
  return (
    <Container className="max-w-3xl py-8">
      <h1 className="text-2xl font-bold sm:text-3xl">{title}</h1>
      <div className="mt-6">
        <QueryBoundary query={query}>
          {(data) => (
            <>
              {data[field] ? <RichText text={data[field]} /> : <Empty title="Ce document sera publié prochainement." />}
              {data.legal_updated_at && <p className="mt-6 text-xs text-slate-500">Dernière mise à jour : {formatDate(data.legal_updated_at)}</p>}
            </>
          )}
        </QueryBoundary>
      </div>
    </Container>
  );
}

export function VerifyCertificate() {
  useDocumentTitle("Vérifier un certificat");
  const { identifier } = useParams();
  const navigate = useNavigate();
  const [input, setInput] = useState(identifier ?? "");
  const query = useQuery({
    queryKey: ["verify", identifier],
    enabled: !!identifier,
    retry: false,
    queryFn: async (): Promise<VerifyResult> => {
      try {
        return await api.get<VerifyResult>(`/api/certificates/verify/${encodeURIComponent(identifier!)}/`, { auth: false });
      } catch (e: any) {
        if (e?.status === 404 && e.data) return e.data as VerifyResult;
        throw e;
      }
    },
  });
  const result = query.data;
  return (
    <Container className="max-w-xl py-8">
      <h1 className="text-2xl font-bold sm:text-3xl">Vérifier un certificat</h1>
      <p className="mt-2 text-sm text-slate-600">Saisissez l'identifiant imprimé sur le certificat (ex. AC-XXXX-XXXX-XXXX) ou scannez son QR code.</p>
      <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (input.trim()) navigate(`/verifier/${input.trim().toUpperCase()}`); }}>
        <input className="input" value={input} onChange={(e) => setInput(e.target.value)} placeholder="AC-XXXX-XXXX-XXXX" aria-label="Identifiant du certificat" />
        <button className="btn-primary">Vérifier</button>
      </form>
      <div className="mt-6">
        {query.isLoading && identifier && <Spinner />}
        {query.isError && <Alert kind="error">{errorMessage(query.error)}</Alert>}
        {result && result.valid && (
          <div className="card border-green-300 p-6">
            <p className="text-lg font-bold text-green-700">✅ Certificat authentique</p>
            <dl className="mt-4 space-y-2 text-sm">
              <div><dt className="text-slate-500">Délivré à</dt><dd className="font-semibold">{result.student_name}</dd></div>
              <div><dt className="text-slate-500">Formation</dt><dd className="font-semibold">{result.course_title}</dd></div>
              <div><dt className="text-slate-500">Académie</dt><dd>{result.academy_name}</dd></div>
              <div><dt className="text-slate-500">Date de délivrance</dt><dd>{formatDate(result.issued_at)}</dd></div>
              <div><dt className="text-slate-500">Identifiant</dt><dd className="font-mono">{result.identifier}</dd></div>
            </dl>
            {result.notice && <p className="mt-4 text-xs text-slate-500">{result.notice}</p>}
          </div>
        )}
        {result && !result.valid && result.status === "REVOKED" && (
          <Alert kind="error" title="Certificat révoqué">Ce certificat n'est plus valide{result.revoked_at ? ` (révoqué le ${formatDate(result.revoked_at)})` : ""}.</Alert>
        )}
        {result && !result.valid && result.status !== "REVOKED" && <Alert kind="error" title="Certificat introuvable">{result.detail ?? "Aucun certificat ne correspond à cet identifiant."}</Alert>}
      </div>
    </Container>
  );
}

export function NotFound() {
  useDocumentTitle("Page introuvable");
  return (
    <Container className="py-20 text-center">
      <p className="text-5xl" aria-hidden>🧭</p>
      <h1 className="mt-4 text-2xl font-bold">Page introuvable</h1>
      <p className="mt-2 text-slate-600">Cette page n'existe pas ou a été déplacée.</p>
      <Link to="/" className="btn-primary mt-6">Retour à l'accueil</Link>
    </Container>
  );
}
