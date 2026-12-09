import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { Alert, Container, Field } from "../components/ui";
import { api, errorMessage, fieldErrors } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useDocumentTitle, useSettings } from "../lib/hooks";

function safeNext(value: string | null): string {
  // Évite les redirections vers un autre site : uniquement des chemins internes.
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/tableau-de-bord";
}

function AuthCard({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <Container className="max-w-md py-10">
      <div className="card p-6 sm:p-8">
        <h1 className="text-2xl font-bold">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}
        <div className="mt-6">{children}</div>
      </div>
    </Container>
  );
}

export function Login() {
  useDocumentTitle("Connexion");
  const { login, notice } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const mutation = useMutation({
    mutationFn: () => login(email.trim(), password),
    onSuccess: () => navigate(safeNext(params.get("next")), { replace: true }),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    mutation.mutate();
  };
  return (
    <AuthCard title="Connexion" subtitle="Heureux de vous revoir.">
      <form onSubmit={submit} className="space-y-4">
        {notice && <Alert kind="warning">{notice}</Alert>}
        {mutation.isError && <Alert kind="error">{errorMessage(mutation.error)}</Alert>}
        <Field label="Adresse e-mail"><input className="input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus /></Field>
        <Field label="Mot de passe"><input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></Field>
        <button className="btn-primary w-full" disabled={mutation.isPending}>{mutation.isPending ? "Connexion…" : "Se connecter"}</button>
        <p className="text-center text-sm"><Link className="link" to="/mot-de-passe-oublie">Mot de passe oublié ?</Link></p>
      </form>
      <p className="mt-6 border-t border-slate-100 pt-4 text-center text-sm text-slate-600">
        Pas encore de compte ? <Link className="link" to="/inscription">Créer un compte</Link>
      </p>
    </AuthCard>
  );
}

export function Register() {
  useDocumentTitle("Inscription");
  const { register, login } = useAuth();
  const { data: settings } = useSettings();
  const navigate = useNavigate();
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", password: "", confirm: "", accept: false });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const mutation = useMutation({
    mutationFn: async () => {
      await register({ email: form.email.trim(), first_name: form.first_name.trim(), last_name: form.last_name.trim(), password: form.password, accept_terms: form.accept });
      await login(form.email.trim(), form.password);
    },
    onSuccess: () => navigate("/tableau-de-bord", { replace: true }),
    onError: (e) => setErrors(fieldErrors(e)),
  });
  const set = (key: "first_name" | "last_name" | "email" | "password" | "confirm") => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setErrors({});
    if (form.password !== form.confirm) return setErrors({ confirm: "Les mots de passe ne correspondent pas." });
    if (!form.accept) return setErrors({ accept_terms: "Vous devez accepter les conditions générales." });
    mutation.mutate();
  };
  if (settings && !settings.registrations_open) {
    return <AuthCard title="Inscription"><Alert kind="warning">Les inscriptions sont temporairement fermées. Revenez bientôt !</Alert></AuthCard>;
  }
  return (
    <AuthCard title="Créer un compte" subtitle="Gratuit. Quelques secondes suffisent.">
      <form onSubmit={submit} className="space-y-4">
        {mutation.isError && !Object.keys(errors).length && <Alert kind="error">{errorMessage(mutation.error)}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Prénom" error={errors.first_name}><input className="input" autoComplete="given-name" value={form.first_name} onChange={set("first_name")} required /></Field>
          <Field label="Nom" error={errors.last_name}><input className="input" autoComplete="family-name" value={form.last_name} onChange={set("last_name")} required /></Field>
        </div>
        <Field label="Adresse e-mail" error={errors.email}><input className="input" type="email" autoComplete="email" value={form.email} onChange={set("email")} required /></Field>
        <Field label="Mot de passe" error={errors.password} hint="10 caractères minimum, pas trop courant."><input className="input" type="password" autoComplete="new-password" value={form.password} onChange={set("password")} required minLength={10} /></Field>
        <Field label="Confirmer le mot de passe" error={errors.confirm}><input className="input" type="password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} required /></Field>
        <div>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={form.accept} onChange={(e) => setForm({ ...form, accept: e.target.checked })} />
            <span>J'accepte les <Link className="link" to="/conditions-generales" target="_blank">conditions générales</Link> et la <Link className="link" to="/confidentialite" target="_blank">politique de confidentialité</Link>.</span>
          </label>
          {errors.accept_terms && <p className="mt-1 text-xs text-red-600">{errors.accept_terms}</p>}
        </div>
        <button className="btn-primary w-full" disabled={mutation.isPending}>{mutation.isPending ? "Création…" : "Créer mon compte"}</button>
      </form>
      <p className="mt-6 border-t border-slate-100 pt-4 text-center text-sm text-slate-600">Déjà inscrit ? <Link className="link" to="/connexion">Se connecter</Link></p>
    </AuthCard>
  );
}

export function ForgotPassword() {
  useDocumentTitle("Mot de passe oublié");
  const [email, setEmail] = useState("");
  const mutation = useMutation({ mutationFn: () => api.post("/api/auth/password-reset/", { email: email.trim() }, { auth: false }) });
  return (
    <AuthCard title="Mot de passe oublié" subtitle="Nous vous envoyons un lien de réinitialisation valable 1 heure.">
      {mutation.isSuccess ? (
        <Alert kind="success" title="Vérifiez votre boîte mail">Si un compte existe pour cette adresse, un e-mail vient d'être envoyé.</Alert>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); mutation.mutate(); }} className="space-y-4">
          {mutation.isError && <Alert kind="error">{errorMessage(mutation.error)}</Alert>}
          <Field label="Adresse e-mail"><input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>
          <button className="btn-primary w-full" disabled={mutation.isPending}>Envoyer le lien</button>
        </form>
      )}
      <p className="mt-6 text-center text-sm"><Link className="link" to="/connexion">← Retour à la connexion</Link></p>
    </AuthCard>
  );
}

export function ResetPassword() {
  useDocumentTitle("Nouveau mot de passe");
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const mutation = useMutation({
    mutationFn: () => api.post("/api/auth/password-reset/confirm/", { uid: params.get("uid"), token: params.get("token"), new_password: password }, { auth: false }),
    onSuccess: () => setTimeout(() => navigate("/connexion"), 1800),
    onError: (e) => setErrors(fieldErrors(e)),
  });
  return (
    <AuthCard title="Nouveau mot de passe">
      {mutation.isSuccess ? (
        <Alert kind="success">Mot de passe modifié. Redirection vers la connexion…</Alert>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); setErrors({}); mutation.mutate(); }} className="space-y-4">
          {mutation.isError && <Alert kind="error">{errorMessage(mutation.error)}</Alert>}
          <Field label="Nouveau mot de passe" error={errors.new_password} hint="10 caractères minimum."><input className="input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={10} /></Field>
          <button className="btn-primary w-full" disabled={mutation.isPending}>Enregistrer</button>
        </form>
      )}
    </AuthCard>
  );
}
