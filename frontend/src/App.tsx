import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Outlet, Route, Routes, useLocation, useNavigate } from "react-router";

import { useLogout, useMe } from "@/api/client";
import { RequireAuth } from "@/components/RequireAuth";
import { ToastProvider, useToast } from "@/components/toast";
import { TopBar } from "@/components/TopBar";
import { endSession } from "@/lib/session";
import { AuthPage } from "@/pages/AuthPage";
import { ComparePage } from "@/pages/ComparePage";
import { DocumentRoute } from "@/pages/DocumentRoute";
import { HistoryPage } from "@/pages/HistoryPage";
import { PrivacyPage } from "@/pages/PrivacyPage";
import { QualityPage } from "@/pages/QualityPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { UploadPage } from "@/pages/UploadPage";

function Layout() {
  const me = useMe();
  const logout = useLogout();
  const client = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();

  // Файл, брошенный мимо зоны загрузки, браузер не должен открывать вместо приложения.
  useEffect(() => {
    const ignore = (event: DragEvent) => event.preventDefault();
    window.addEventListener("dragover", ignore);
    window.addEventListener("drop", ignore);
    return () => {
      window.removeEventListener("dragover", ignore);
      window.removeEventListener("drop", ignore);
    };
  }, []);

  const signOut = () =>
    logout.mutate(undefined, {
      onSuccess: () => {
        endSession(client);
        // Без state: следующий пользователь не должен попасть на чужой адрес.
        void navigate("/login", { replace: true });
      },
      onError: (error) => toast(error.message),
    });

  return (
    <>
      <TopBar
        email={me.data?.email ?? null}
        onLogout={signOut}
        onToggleTheme={() => window.document.documentElement.classList.toggle("dark")}
      />
      <main className="mx-auto max-w-[1400px] px-7 max-sm:px-4">
        <Outlet />
      </main>
    </>
  );
}

/** «Новый» на самом экране загрузки начинает его заново. */
function Upload() {
  return <UploadPage key={useLocation().key} />;
}

export default function App() {
  return (
    <ToastProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route path="login" element={<AuthPage key="login" mode="login" />} />
          <Route path="register" element={<AuthPage key="register" mode="register" />} />
          <Route path="privacy" element={<PrivacyPage />} />
          <Route element={<RequireAuth />}>
            <Route index element={<Upload />} />
            <Route path="documents" element={<HistoryPage />} />
            <Route path="documents/:id" element={<DocumentRoute />} />
            <Route path="compare" element={<ComparePage />} />
            <Route path="quality" element={<QualityPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </ToastProvider>
  );
}
