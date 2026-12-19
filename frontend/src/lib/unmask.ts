/**
 * Подстановка реальных значений вместо меток — только в браузере.
 * Таблица соответствий живёт в sessionStorage этой вкладки и никуда не отправляется.
 */
export type Mapping = Record<string, string>;
export type Secrets = { name: string; mapping: Mapping };

/** Метка обезличивания: [ФИО_1], [ИИН_2]… */
export const LABEL = /\[[^[\]\n]+_\d+\]/g;

const key = (documentId: string) => `smartdocument:${documentId}`;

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

export function removeSecrets(documentId: string): void {
  try {
    sessionStorage.removeItem(key(documentId));
  } catch {
    // Нечего удалять.
  }
}
