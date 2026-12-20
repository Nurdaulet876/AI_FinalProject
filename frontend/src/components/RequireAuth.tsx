import { Navigate, Outlet, useLocation } from "react-router";

import { useMe } from "@/api/client";
import { ErrorState } from "@/components/ErrorState";

/** Пускает дальше только вошедших; сервер всё равно проверяет каждый запрос сам. */
export function RequireAuth() {
  const me = useMe();
  const location = useLocation();

  if (me.data) return <Outlet />;
  if (me.data === null) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (me.error) return <ErrorState message={me.error.message} onRetry={() => void me.refetch()} />;
  return <p className="py-20 text-center text-ink3">Проверяю вход…</p>;
}
