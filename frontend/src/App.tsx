import { useEffect, useRef, useState } from "react";

import { ApiError, useDeleteDocument, useDocument, useDocuments, useUpload } from "@/api/client";
import { DocumentPage } from "@/components/DocumentPage";
import { ErrorState } from "@/components/ErrorState";
import { Hero } from "@/components/Hero";
import { ProcessingScreen } from "@/components/ProcessingScreen";
import { TopBar } from "@/components/TopBar";
import { loadSecrets, removeSecrets } from "@/lib/unmask";

type View = { kind: "hero" } | { kind: "processing"; name: string; token: number } | { kind: "document"; id: string };

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export default function App() {
  const [view, setView] = useState<View>({ kind: "hero" });
  const [consent, setConsent] = useState(false);
  const [toast, setToast] = useState("");
  const uploads = useRef(0);

  const list = useDocuments();
  const currentId = view.kind === "document" ? view.id : null;
  const current = useDocument(currentId);
  const upload = useUpload();
  const remove = useDeleteDocument();
  const { refetch } = list;

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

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

  // Документ удалён или истёк срок: стираем и то, что лежит в браузере.
  useEffect(() => {
    if (currentId && current.error instanceof ApiError && current.error.status === 404) {
      removeSecrets(currentId);
      setView({ kind: "hero" });
      setToast("Документ уже удалён");
      void refetch();
    }
  }, [currentId, current.error, refetch]);

  const start = async (file: File) => {
    const token = ++uploads.current;
    setView({ kind: "processing", name: file.name, token });
    // Если пользователь ушёл с экрана обработки, ответ не должен его возвращать.
    const finish = (next: View) => setView((v) => (v.kind === "processing" && v.token === token ? next : v));
    try {
      const [document] = await Promise.all([upload.mutateAsync({ file, consent }), sleep(1200)]);
      finish({ kind: "document", id: document.id });
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Не удалось загрузить документ");
      finish({ kind: "hero" });
    }
  };

  const deleteCurrent = (id: string) =>
    remove.mutate(id, {
      onSuccess: () => {
        removeSecrets(id);
        setView({ kind: "hero" });
        setToast("Документ удалён");
      },
      onError: (error) => setToast(error.message),
    });

  const names = (list.data ?? []).map((d) => ({ id: d.id, name: loadSecrets(d.id)?.name ?? d.name }));

  return (
    <>
      <TopBar
        documents={names}
        currentId={currentId}
        onSelect={(id) => setView({ kind: "document", id })}
        onNew={() => setView({ kind: "hero" })}
        onToggleTheme={() => window.document.documentElement.classList.toggle("dark")}
      />
      <main className="mx-auto max-w-[1400px] px-7 max-sm:px-4">
        {view.kind === "hero" && list.isError && (
          <ErrorState message={list.error.message} onRetry={() => void list.refetch()} />
        )}
        {view.kind === "hero" && <Hero consent={consent} onConsentChange={setConsent} onFile={start} />}
        {view.kind === "processing" && <ProcessingScreen name={view.name} />}
        {view.kind === "document" &&
          (current.data ? (
            <DocumentPage
              key={current.data.id}
              document={current.data}
              deleting={remove.isPending}
              onDelete={() => deleteCurrent(current.data.id)}
            />
          ) : current.error ? (
            <ErrorState message={current.error.message} onRetry={() => void current.refetch()} />
          ) : (
            <p className="py-20 text-center text-ink3">Загружаю документ…</p>
          ))}
      </main>
      {toast && (
        <div
          role="alert"
          className="animate-up fixed bottom-5 left-1/2 z-50 w-max max-w-[90vw] -translate-x-1/2 rounded-xl border border-line-hi bg-solid px-4 py-2.5 text-[13px] shadow-glow"
        >
          {toast}
        </div>
      )}
    </>
  );
}
