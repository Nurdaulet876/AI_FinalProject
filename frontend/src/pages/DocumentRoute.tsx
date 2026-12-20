import { useEffect } from "react";
import { useNavigate, useParams } from "react-router";

import { ApiError, useDeleteDocument, useDocument } from "@/api/client";
import { DocumentPage } from "@/components/DocumentPage";
import { ErrorState } from "@/components/ErrorState";
import { useToast } from "@/components/toast";
import { removeSecrets } from "@/lib/unmask";

export function DocumentRoute() {
  const { id = "" } = useParams();
  const current = useDocument(id);
  const remove = useDeleteDocument();
  const navigate = useNavigate();
  const toast = useToast();

  // Документ удалён, истёк срок или он чужой: стираем и то, что лежит в браузере.
  const gone = current.error instanceof ApiError && current.error.status === 404;
  useEffect(() => {
    if (!gone) return;
    removeSecrets(id);
    toast("Документ уже удалён");
    void navigate("/documents", { replace: true });
  }, [gone, id, navigate, toast]);

  const deleteCurrent = () =>
    remove.mutate(id, {
      onSuccess: () => {
        removeSecrets(id);
        toast("Документ удалён");
        void navigate("/documents", { replace: true });
      },
      onError: (error) => toast(error.message),
    });

  if (current.data) {
    return <DocumentPage key={id} document={current.data} deleting={remove.isPending} onDelete={deleteCurrent} />;
  }
  if (current.error) return <ErrorState message={current.error.message} onRetry={() => void current.refetch()} />;
  return <p className="py-20 text-center text-ink3">Загружаю документ…</p>;
}
