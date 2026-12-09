import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import CourseCard from "../components/CourseCard";
import { Container, Section, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatPrice, schoolIcon } from "../lib/format";
import { useSettings } from "../lib/hooks";
import type { CourseCard as Course, Paginated, Plan, School, Testimonial } from "../lib/types";

const STEPS = [
  ["1", "Créez votre compte", "Inscription gratuite en une minute, depuis votre téléphone."],
  ["2", "Apprenez à votre rythme", "Vidéos, documents, exercices et quiz, avec une progression enregistrée."],
  ["3", "Pratiquez et validez", "Missions pratiques, évaluations corrigées et certificat interne de l'académie."],
];

export default function Home() {
  const { data: settings } = useSettings();
  const { user } = useAuth();
  const schools = useQuery({ queryKey: ["schools"], queryFn: () => api.get<School[]>("/api/catalog/schools/", { auth: false }) });
  const courses = useQuery({
    queryKey: ["courses", "popular"],
    queryFn: () => api.get<Paginated<Course>>("/api/catalog/courses/?ordering=popular", { auth: !!user }),
  });
  const plans = useQuery({ queryKey: ["plans"], queryFn: () => api.get<Plan[]>("/api/payments/plans/", { auth: false }) });
  const testimonials = useQuery({ queryKey: ["testimonials"], queryFn: () => api.get<Testimonial[]>("/api/public/testimonials/", { auth: false }) });

  return (
    <>
      <section className="bg-gradient-to-br from-brand to-brand-dark text-white">
        <Container className="py-14 sm:py-20">
          <h1 className="max-w-3xl text-3xl font-extrabold leading-tight sm:text-5xl">{settings?.academy_name ?? "Académie"}</h1>
          <p className="mt-4 max-w-2xl text-lg text-white/90">{settings?.slogan}</p>
          <div className="mt-8 flex flex-wrap gap-3">
            {user ? (
              <Link to="/tableau-de-bord" className="btn bg-white text-brand hover:bg-slate-100">Mon tableau de bord</Link>
            ) : (
              <Link to="/inscription" className="btn bg-white text-brand hover:bg-slate-100">Commencer gratuitement</Link>
            )}
            <Link to="/formations" className="btn border border-white/60 text-white hover:bg-white/10">Découvrir les formations</Link>
          </div>
          <p className="mt-6 text-sm text-white/80">Formations gratuites et Premium · Certificats internes · Accessible sur téléphone, tablette et ordinateur</p>
        </Container>
      </section>

      <Container>
        <Section title="Nos cinq écoles" subtitle="Des parcours pour développer des compétences utiles, du débutant au professionnel.">
          {schools.isLoading ? <Spinner /> : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {schools.data?.map((school) => (
                <Link key={school.id} to={`/formations?school=${school.slug}`} className="card p-5 transition hover:-translate-y-0.5 hover:shadow-md">
                  <div className="text-3xl" aria-hidden>{schoolIcon(school.icon)}</div>
                  <h3 className="mt-3 font-semibold text-slate-900">{school.name}</h3>
                  <p className="mt-1 line-clamp-3 text-sm text-slate-600">{school.description}</p>
                  <p className="mt-3 text-xs text-slate-500">{school.categories.length} catégories</p>
                </Link>
              ))}
            </div>
          )}
        </Section>

        <Section title="Formations populaires" action={<Link to="/formations" className="link text-sm">Tout voir →</Link>}>
          {courses.isLoading ? <Spinner /> : courses.data && courses.data.results.length > 0 ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {courses.data.results.slice(0, 6).map((course) => <CourseCard key={course.id} course={course} />)}
            </div>
          ) : (
            <p className="text-sm text-slate-500">Les premières formations seront bientôt publiées.</p>
          )}
        </Section>

        <Section title="Comment ça marche ?">
          <div className="grid gap-4 sm:grid-cols-3">
            {STEPS.map(([n, title, text]) => (
              <div key={n} className="card p-5">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand text-sm font-bold text-white">{n}</span>
                <h3 className="mt-3 font-semibold">{title}</h3>
                <p className="mt-1 text-sm text-slate-600">{text}</p>
              </div>
            ))}
          </div>
        </Section>

        <Section title="Pourquoi apprendre ici ?">
          <ul className="grid gap-3 text-sm sm:grid-cols-2">
            {[
              "Des parcours pratiques : exercices, quiz, examens et missions.",
              "Votre progression, vos badges et vos points sont conservés.",
              "Des formateurs qui corrigent vos travaux et vous répondent.",
              "Une communauté d'entraide pour avancer ensemble.",
              "Paiement simple (Mobile Money, virement…) validé par l'équipe.",
              "Léger et rapide, même avec une connexion lente.",
            ].map((text) => (
              <li key={text} className="card flex gap-3 p-4"><span aria-hidden>✅</span>{text}</li>
            ))}
          </ul>
        </Section>

        {plans.data && plans.data.length > 0 && (
          <Section title="Gratuit ou Premium" subtitle="Commencez gratuitement, passez Premium quand vous êtes prêt." action={<Link to="/tarifs" className="link text-sm">Voir les tarifs →</Link>}>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {plans.data.slice(0, 3).map((plan) => (
                <div key={plan.id} className="card p-5">
                  <h3 className="font-semibold">{plan.name}</h3>
                  <p className="mt-2 text-2xl font-extrabold">{formatPrice(plan.price, plan.currency)}</p>
                  <p className="text-sm text-slate-500">pour {plan.duration_days} jours</p>
                </div>
              ))}
            </div>
          </Section>
        )}

        {testimonials.data && testimonials.data.length > 0 && (
          <Section title="Ils témoignent">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {testimonials.data.map((t) => (
                <figure key={t.id} className="card p-5">
                  <blockquote className="text-sm text-slate-700">« {t.text} »</blockquote>
                  <figcaption className="mt-3 text-sm font-semibold">{t.author_name}{t.author_role && <span className="font-normal text-slate-500"> · {t.author_role}</span>}</figcaption>
                </figure>
              ))}
            </div>
          </Section>
        )}
      </Container>
    </>
  );
}
