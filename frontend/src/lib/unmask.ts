/**
 * Подстановка реальных значений вместо меток — только в браузере.
 * Таблица соответствий живёт в sessionStorage этой вкладки и никуда не отправляется.
 */
export type Mapping = Record<string, string>;
export type Secrets = { name: string; mapping: Mapping };

/** Метка обезличивания: [ФИО_1], [ИИН_2]… */
export const LABEL = /\[[^[\]\n]+_\d+\]/g;

const key = (documentId: string) => `smartdocument:${documentId}`;
// Метки из вопросов отдельно: по наличию таблицы документа интерфейс решает, что показывать.
const chatKey = (documentId: string) => `smartdocument-chat:${documentId}`;

/** Заменяет уже известные значения метками, чтобы они не уходили на сервер. */
export function mask(text: string, mapping: Mapping): string {
  const byLength = Object.entries(mapping).sort(([, a], [, b]) => b.length - a.length);
  return byLength.reduce((result, [label, value]) => {
    if (!value) return result;
    const pattern = value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    // Только целиком: «Ким» не заменяется внутри «Акима».
    return result.replace(new RegExp(`(?<![\\p{L}\\p{N}])${pattern}(?![\\p{L}\\p{N}])`, "giu"), () => label);
  }, text);
}

export function loadChatMapping(documentId: string): Mapping {
  try {
    return JSON.parse(sessionStorage.getItem(chatKey(documentId)) ?? "{}") as Mapping;
  } catch {
    return {};
  }
}

export function saveChatMapping(documentId: string, mapping: Mapping): void {
  try {
    sessionStorage.setItem(chatKey(documentId), JSON.stringify({ ...loadChatMapping(documentId), ...mapping }));
  } catch {
    // Вопросы будут показаны с метками.
  }
}

export function unmask(text: string, mapping: Mapping): string {
  return text.replace(LABEL, (label) => (Object.hasOwn(mapping, label) ? mapping[label] : label));
}

export function saveSecrets(documentId: string, secrets: Secrets): void {
  try {
    sessionStorage.setItem(key(documentId), JSON.stringify(secrets));
  } catch {
    // Хранилище недоступно или переполнено: документ будет показан с метками.
  }
}

export function loadSecrets(documentId: string): Secrets | null {
  try {
    const raw = sessionStorage.getItem(key(documentId));
    return raw ? (JSON.parse(raw) as Secrets) : null;
  } catch {
    return null;
  }
}

/** Выход из аккаунта: стираются таблицы всех документов этой вкладки. */
export function removeAllSecrets(): void {
  try {
    Object.keys(sessionStorage)
      .filter((name) => name.startsWith("smartdocument"))
      .forEach((name) => sessionStorage.removeItem(name));
  } catch {
    // Нечего удалять.
  }
}

export function removeSecrets(documentId: string): void {
  try {
    sessionStorage.removeItem(key(documentId));
    sessionStorage.removeItem(chatKey(documentId));
  } catch {
    // Нечего удалять.
  }
}
