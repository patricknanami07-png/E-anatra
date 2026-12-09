import { Navigate, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../lib/auth";
import { PageLoader } from "./ui";

export default function RequireAuth() {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <PageLoader />;
  if (!user) return <Navigate to={`/connexion?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  return <Outlet />;
}
