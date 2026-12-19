import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { saveSecrets } from "@/lib/unmask";

import type { components } from "./schema";

type Schemas = components["schemas"];
export type Analysis = Schemas["Analysis"];
export type Clause = Schemas["ClauseOut"];
export type Risk = Schemas["Risk"];
export type DocumentSummary = Schemas["DocumentSummary"];
export type DocumentDetail = Schemas["DocumentDetail"];
type UploadResponse = Schemas["UploadResponse"];

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("Сервер недоступен", 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : `Ошибка сервера (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return response;
}

const keys = {
  list: ["documents"] as const,
  document: (id: string) => ["document", id] as const,
};

export function useDocuments() {
  return useQuery({
    queryKey: keys.list,
    queryFn: async () => (await request("/documents")).json() as Promise<DocumentSummary[]>,
  });
}

export function useDocument(id: string | null) {
  return useQuery({
    queryKey: keys.document(id ?? ""),
    queryFn: async () => (await request(`/documents/${id}`)).json() as Promise<DocumentDetail>,
    enabled: id !== null,
    staleTime: 60_000,
  });
}

/** Согласие проверяет и сервер: без consent=true он ответит 400. */
export function useUpload() {
  const client = useQueryClient();
  return useMutation({
    gcTime: 0,
    mutationFn: async ({ file, consent }: { file: File; consent: boolean }) => {
      const form = new FormData();
      form.append("file", file);
      form.append("consent", String(consent));
      const response = await request("/documents", { method: "POST", body: form });
      const { mapping, ...document } = (await response.json()) as UploadResponse;
      // Настоящее имя файла и таблица остаются только в этой вкладке.
      saveSecrets(document.id, { name: file.name, mapping });
      client.setQueryData(keys.document(document.id), document);
      void client.invalidateQueries({ queryKey: keys.list });
      return document;
    },
  });
}

export function useDeleteDocument() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      try {
        await request(`/documents/${id}`, { method: "DELETE" });
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) throw error;
      }
    },
    onSuccess: (_, id) => {
      client.removeQueries({ queryKey: keys.document(id) });
      client.setQueryData<DocumentSummary[]>(keys.list, (list) => list?.filter((d) => d.id !== id));
    },
  });
}
