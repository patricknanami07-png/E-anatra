import { Suspense, lazy } from "react";
import { Navigate, Route, Routes, useParams } from "react-router-dom";

import Layout from "./components/Layout";
import RequireAuth from "./components/RequireAuth";
import { PageLoader } from "./components/ui";
import CourseDetail from "./pages/CourseDetail";
import Catalog from "./pages/Catalog";
import Home from "./pages/Home";
import { Contact, Faq, Instructors, Legal, NotFound, Pricing, VerifyCertificate } from "./pages/Info";
import { ForgotPassword, Login, Register, ResetPassword } from "./pages/Auth";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const MyLearning = lazy(() => import("./pages/MyLearning"));
const Learn = lazy(() => import("./pages/Learn"));
const Assessment = lazy(() => import("./pages/Assessment"));
const AttemptPage = lazy(() => import("./pages/AttemptPage"));
const Profile = lazy(() => import("./pages/Profile"));
const Community = lazy(() => import("./pages/Community"));
const Progress = lazy(() => import("./pages/Profile").then((m) => ({ default: m.Progress })));
const Checkout = lazy(() => import("./pages/Payments").then((m) => ({ default: m.Checkout })));
const MyPayments = lazy(() => import("./pages/Payments").then((m) => ({ default: m.MyPayments })));
const Notifications = lazy(() => import("./pages/Records").then((m) => ({ default: m.Notifications })));
const Certificates = lazy(() => import("./pages/Records").then((m) => ({ default: m.Certificates })));
const MyAttempts = lazy(() => import("./pages/Records").then((m) => ({ default: m.MyAttempts })));
const Sanctions = lazy(() => import("./pages/Records").then((m) => ({ default: m.Sanctions })));

function LearnRedirect() {
  const { slug } = useParams();
  return <Navigate to={`/formations/${slug}/apprendre`} replace />;
}

export default function App() {
  return (
    <Suspense fallback={<PageLoader />}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Home />} />
          <Route path="/formations" element={<Catalog />} />
          <Route path="/formations/:slug" element={<CourseDetail />} />
          <Route path="/tarifs" element={<Pricing />} />
          <Route path="/formateurs" element={<Instructors />} />
          <Route path="/faq" element={<Faq />} />
          <Route path="/contact" element={<Contact />} />
          <Route path="/conditions-generales" element={<Legal kind="terms" />} />
          <Route path="/confidentialite" element={<Legal kind="privacy" />} />
          <Route path="/reglement" element={<Legal kind="rules" />} />
          <Route path="/verifier" element={<VerifyCertificate />} />
          <Route path="/verifier/:identifier" element={<VerifyCertificate />} />
          <Route path="/communaute" element={<Community />} />
          <Route path="/connexion" element={<Login />} />
          <Route path="/inscription" element={<Register />} />
          <Route path="/mot-de-passe-oublie" element={<ForgotPassword />} />
          <Route path="/reinitialiser-mot-de-passe" element={<ResetPassword />} />

          <Route element={<RequireAuth />}>
            <Route path="/tableau-de-bord" element={<Dashboard />} />
            <Route path="/mes-formations" element={<MyLearning />} />
            <Route path="/formations/:slug/apprendre" element={<Learn />} />
            <Route path="/formations/:slug/apprendre/:lessonId" element={<Learn />} />
            <Route path="/formations/:slug/lecon" element={<LearnRedirect />} />
            <Route path="/evaluations/:id" element={<Assessment />} />
            <Route path="/evaluations/tentatives/:id" element={<AttemptPage />} />
            <Route path="/notifications" element={<Notifications />} />
            <Route path="/profil" element={<Profile />} />
            <Route path="/profil/progression" element={<Progress />} />
            <Route path="/profil/certificats" element={<Certificates />} />
            <Route path="/profil/evaluations" element={<MyAttempts />} />
            <Route path="/profil/paiements" element={<MyPayments />} />
            <Route path="/profil/sanctions" element={<Sanctions />} />
            <Route path="/paiement/:type/:ref" element={<Checkout />} />
          </Route>

          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
