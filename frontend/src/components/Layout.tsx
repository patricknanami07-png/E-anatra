import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useBranding, useSettings } from "../lib/hooks";
import type { AppNotification, Paginated } from "../lib/types";
import { Alert, Avatar, Container } from "./ui";

const NAV = [
  { to: "/formations", label: "Formations" },
  { to: "/tarifs", label: "Tarifs" },
  { to: "/formateurs", label: "Formateurs" },
  { to: "/faq", label: "FAQ" },
  { to: "/contact", label: "Contact" },
];

function Brand() {
  const { data } = useSettings();
  return (
    <Link to="/" className="flex items-center gap-2 text-lg font-bold text-slate-900">
      {data?.logo ? (
        <img src={data.logo} alt="" className="h-9 w-auto" />
      ) : (
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white" aria-hidden>
          A
        </span>
      )}
      <span className="truncate">{data?.academy_name ?? "Académie"}</span>
    </Link>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const unread = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => api.get<Paginated<AppNotification>>("/api/me/notifications/?unread=1"),
    enabled: !!user,
    refetchInterval: 60_000,
  });
  if (!user) return null;
  const count = unread.data?.unread_count ?? 0;
  const items = [
    ["/tableau-de-bord", "Tableau de bord"],
    ["/mes-formations", "Mes formations"],
    ["/profil/progression", "Progression et badges"],
    ["/profil/certificats", "Mes certificats"],
    ["/profil/evaluations", "Mes évaluations"],
    ["/profil/paiements", "Paiements et abonnements"],
    ["/profil", "Mon profil"],
  ];
  return (
    <div className="relative flex items-center gap-1">
      <Link to="/notifications" className="relative rounded-full p-2 text-xl hover:bg-slate-100" aria-label={`Notifications${count ? ` (${count} non lues)` : ""}`}>
        🔔
        {count > 0 && <span className="absolute right-0 top-0 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[11px] font-bold text-white">{count > 99 ? "99+" : count}</span>}
      </Link>
      <button onClick={() => setOpen((v) => !v)} className="rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-brand" aria-haspopup="menu" aria-expanded={open} aria-label="Menu du compte">
        <Avatar src={user.avatar} name={`${user.first_name} ${user.last_name}`} />
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-30" onClick={() => setOpen(false)} aria-hidden />
          <div className="absolute right-0 top-12 z-40 w-64 rounded-xl border border-slate-200 bg-white py-2 shadow-lg" role="menu">
            <div className="border-b border-slate-100 px-4 pb-2">
              <p className="truncate font-semibold">{user.first_name} {user.last_name}</p>
              <p className="truncate text-xs text-slate-500">{user.email}</p>
            </div>
            {items.map(([to, label]) => (
              <Link key={to} to={to} onClick={() => setOpen(false)} className="block px-4 py-2 text-sm hover:bg-slate-50" role="menuitem">
                {label}
              </Link>
            ))}
            <button
              className="block w-full px-4 py-2 text-left text-sm text-red-600 hover:bg-red-50"
              onClick={async () => {
                setOpen(false);
                await logout();
                navigate("/");
              }}
              role="menuitem"
            >
              Se déconnecter
            </button>
          </div>
        </>
      )}
    </div>
  );
}

function Header() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur" style={{ paddingTop: "env(safe-area-inset-top)" }}>
      <Container className="flex h-16 items-center justify-between gap-3">
        <Brand />
        <nav className="hidden items-center gap-1 md:flex" aria-label="Navigation principale">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} className={({ isActive }) => `rounded-lg px-3 py-2 text-sm font-medium ${isActive ? "bg-brand/10 text-brand" : "text-slate-600 hover:bg-slate-100"}`}>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          {user ? (
            <UserMenu />
          ) : (
            <>
              <Link to="/connexion" className="btn-ghost hidden sm:inline-flex">Connexion</Link>
              <Link to="/inscription" className="btn-primary">S'inscrire</Link>
            </>
          )}
          <button className="rounded-lg p-2 text-2xl md:hidden" onClick={() => setOpen((v) => !v)} aria-label="Ouvrir le menu" aria-expanded={open}>
            {open ? "✕" : "☰"}
          </button>
        </div>
      </Container>
      {open && (
        <nav className="border-t border-slate-100 bg-white px-4 py-2 md:hidden" aria-label="Menu mobile">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} onClick={() => setOpen(false)} className="block rounded-lg px-3 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50">
              {item.label}
            </NavLink>
          ))}
          {!user && <NavLink to="/connexion" onClick={() => setOpen(false)} className="block rounded-lg px-3 py-3 text-sm font-medium text-brand">Connexion</NavLink>}
        </nav>
      )}
    </header>
  );
}

function Footer() {
  const { data } = useSettings();
  const social = Object.entries(data?.social_links ?? {});
  return (
    <footer className="mt-12 border-t border-slate-200 bg-white">
      <Container className="grid gap-8 py-10 sm:grid-cols-3">
        <div>
          <p className="text-lg font-bold">{data?.academy_name ?? "Académie"}</p>
          <p className="mt-2 text-sm text-slate-600">{data?.slogan}</p>
          <p className="mt-3 text-xs text-slate-500">Les certificats délivrés sont internes à l'académie, sans accréditation officielle externe.</p>
        </div>
        <div className="text-sm">
          <p className="font-semibold">Informations</p>
          <ul className="mt-2 space-y-1.5 text-slate-600">
            <li><Link className="hover:underline" to="/faq">Questions fréquentes</Link></li>
            <li><Link className="hover:underline" to="/contact">Nous contacter</Link></li>
            <li><Link className="hover:underline" to="/conditions-generales">Conditions générales</Link></li>
            <li><Link className="hover:underline" to="/confidentialite">Politique de confidentialité</Link></li>
            <li><Link className="hover:underline" to="/reglement">Règlement de la communauté</Link></li>
          </ul>
        </div>
        <div className="text-sm text-slate-600">
          <p className="font-semibold text-slate-900">Contact</p>
          {data?.contact_email && <p className="mt-2"><a className="hover:underline" href={`mailto:${data.contact_email}`}>{data.contact_email}</a></p>}
          {data?.contact_phone && <p>{data.contact_phone}</p>}
          {data?.address && <p className="whitespace-pre-line">{data.address}</p>}
          {social.length > 0 && (
            <p className="mt-3 flex flex-wrap gap-3">
              {social.map(([name, url]) => (
                <a key={name} href={url} target="_blank" rel="noopener noreferrer" className="capitalize text-brand hover:underline">{name}</a>
              ))}
            </p>
          )}
        </div>
      </Container>
    </footer>
  );
}

function BottomNav() {
  const { user } = useAuth();
  if (!user) return null;
  const tabs = [
    ["/tableau-de-bord", "🏠", "Accueil"],
    ["/formations", "📚", "Catalogue"],
    ["/mes-formations", "🎓", "Mes cours"],
    ["/profil", "👤", "Profil"],
  ];
  return (
    <nav className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-200 bg-white md:hidden" style={{ paddingBottom: "env(safe-area-inset-bottom)" }} aria-label="Navigation étudiant">
      <ul className="grid grid-cols-4">
        {tabs.map(([to, icon, label]) => (
          <li key={to}>
            <NavLink to={to} className={({ isActive }) => `flex flex-col items-center py-2 text-[11px] font-medium ${isActive ? "text-brand" : "text-slate-500"}`}>
              <span className="text-xl" aria-hidden>{icon}</span>
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

export default function Layout() {
  useBranding();
  const { notice, clearNotice, user } = useAuth();
  const location = useLocation();
  return (
    <div className={`flex min-h-screen flex-col ${user ? "pb-16 md:pb-0" : ""}`}>
      <Header />
      {notice && (
        <Container className="pt-4">
          <Alert kind="warning" title="Session fermée">
            <p>{notice}</p>
            <button className="mt-2 text-xs font-semibold underline" onClick={clearNotice}>Fermer</button>
          </Alert>
        </Container>
      )}
      <main className="flex-1" key={location.pathname}>
        <Outlet />
      </main>
      <Footer />
      <BottomNav />
    </div>
  );
}
