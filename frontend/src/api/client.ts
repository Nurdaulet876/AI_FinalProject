import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { loadChatMapping, loadSecrets, mask, removeAllSecrets, saveChatMapping, saveSecrets } from "@/lib/unmask";

import type { components } from "./schema";

type Schemas = components["schemas"];
export type Analysis = Schemas["Analysis"];
export type Clause = Schemas["ClauseOut"];
export type Risk = Schemas["Risk"];
export type DocumentSummary = Schemas["DocumentSummary"];
export type DocumentDetail = Schemas["DocumentDetail"];
export type ChatMessage = Schemas["ChatMessage"];
export type EvalReport = Schemas["EvalReport"];
export type User = Schemas["UserRead"];
export type Settings = Schemas["Settings"];
export type RetentionDays = Schemas["SettingsUpdate"]["retention_days"];
export type Comparison = Schemas["CompareResponse"];
export type RiskChange = Schemas["RiskChange"];
export type ClauseChange = Schemas["ClauseChange"];
type ChatResponse = Schemas["ChatResponse"];
type UploadResponse = Schemas["UploadResponse"];

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

const AUTH_ERRORS: Record<string, string> = {
  LOGIN_BAD_CREDENTIALS: "Неверный email или пароль",
  REGISTER_USER_ALREADY_EXISTS: "Пользователь с таким email уже есть",
};

function errorText(status: number, detail: unknown): string {
  if (status === 401) return "Нужно войти";
  if (typeof detail === "string") return AUTH_ERRORS[detail] ?? detail;
  // Отказ из проверки пароля: причина уже на русском.
  const reason = (detail as { reason?: unknown } | null | undefined)?.reason;
  if (typeof reason === "string") return reason;
  return status === 422 ? "Проверьте введённые данные" : `Ошибка сервера (${status})`;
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
    throw new ApiError(errorText(response.status, body?.detail), response.status);
  }
  return response;
}

export const ME_KEY = ["me"] as const;

const keys = {
  list: ["documents"] as const,
  document: (id: string) => ["document", id] as const,
  chat: (id: string) => ["chat", id] as const,
};

/** null — не вошли. */
export function useMe() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: async (): Promise<User | null> => {
      try {
        return (await (await request("/users/me")).json()) as User;
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 401)) throw error;
        // Вход мог истечь, пока вкладка была открыта: таблицы соответствий стираются и тут.
        removeAllSecrets();
        return null;
      }
    },
    staleTime: Infinity,
  });
}

type Credentials = { email: string; password: string };

// Вход по правилам OAuth2: форма с полем username.
const signIn = ({ email, password }: Credentials) =>
  request("/auth/login", { method: "POST", body: new URLSearchParams({ username: email, password }) });

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    gcTime: 0,
    mutationFn: async (credentials: Credentials) => {
      await signIn(credentials);
      await client.resetQueries({ queryKey: ME_KEY });
    },
  });
}

export function useRegister() {
  const client = useQueryClient();
  return useMutation({
    gcTime: 0,
    mutationFn: async (credentials: Credentials) => {
      await request("/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(credentials),
      });
      await signIn(credentials);
      await client.resetQueries({ queryKey: ME_KEY });
    },
  });
}

export function useLogout() {
  return useMutation({
    mutationFn: async () => {
      try {
        await request("/auth/logout", { method: "POST" });
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 401)) throw error;
      }
    },
  });
}

export function useDocuments() {
  return useQuery({
    queryKey: keys.list,
    queryFn: async () => (await request("/documents")).json() as Promise<DocumentSummary[]>,
  });
}

export function useEvalReport() {
  return useQuery({
    queryKey: ["eval"],
    queryFn: async () => (await request("/eval/latest")).json() as Promise<EvalReport>,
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

/** Результат с таблицей соответствий живёт только в памяти страницы: сервер его не хранит. */
export function useCompare() {
  return useMutation({
    gcTime: 0,
    mutationFn: async ({ oldFile, newFile, consent }: { oldFile: File; newFile: File; consent: boolean }) => {
      const form = new FormData();
      form.append("old_file", oldFile);
      form.append("new_file", newFile);
      form.append("consent", String(consent));
      return (await request("/compare", { method: "POST", body: form })).json() as Promise<Comparison>;
    },
  });
}

export function useSettings() {
  return useQuery({
    queryKey: ["settings"],
    queryFn: async () => (await request("/settings")).json() as Promise<Settings>,
  });
}

export function useSaveRetention() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (days: RetentionDays) => {
      const response = await request("/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ retention_days: days }),
      });
      return (await response.json()) as Settings;
    },
    onSuccess: (settings) => {
      client.setQueryData(["settings"], settings);
      // Сроки изменились, часть документов могла удалиться.
      client.removeQueries({ queryKey: ["document"] });
      client.removeQueries({ queryKey: keys.list });
    },
  });
}

/** Сохраняет на диск всё, что сервер хранит о пользователе. */
export function useExport() {
  return useMutation({
    gcTime: 0,
    mutationFn: async () => {
      const blob = await (await request("/export")).blob();
      const link = window.document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "smartdocument-export.json";
      link.click();
      URL.revokeObjectURL(link.href);
    },
  });
}

export function useDeleteAccount() {
  return useMutation({
    gcTime: 0,
    mutationFn: async (password: string) => {
      await request("/account", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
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
      client.removeQueries({ queryKey: keys.chat(id) });
      client.setQueryData<DocumentSummary[]>(keys.list, (list) => list?.filter((d) => d.id !== id));
    },
  });
}

export function useChat(id: string) {
  return useQuery({
    queryKey: keys.chat(id),
    queryFn: async () => (await request(`/documents/${id}/chat`)).json() as Promise<ChatMessage[]>,
  });
}

export function useAsk(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (question: string) => {
      const known = { ...loadSecrets(id)?.mapping, ...loadChatMapping(id) };
      const response = await request(`/documents/${id}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: mask(question, known) }),
      });
      saveChatMapping(id, ((await response.json()) as ChatResponse).mapping);
    },
    // Ожидание, чтобы индикатор набора не погас раньше, чем появится ответ.
    onSuccess: () => client.invalidateQueries({ queryKey: keys.chat(id) }),
  });
}
