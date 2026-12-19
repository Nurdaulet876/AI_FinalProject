/** Поиск цитаты в обезличенном тексте пункта по тем же правилам, что app/grounding.py. */
import { LABEL } from "./unmask";

const QUOTES = /[«»“”„‟‘’‚‛'`]/g;
const WORD = /[\p{L}\p{N}_]/u;

/** Нормализованный текст и для каждого его символа — границы в исходном. */
function normalize(value: string) {
  let text = "";
  const from: number[] = [];
  const to: number[] = [];
  // Символ вместе с его диакритикой: «й» бывает записана двумя кодами.
  for (const match of value.matchAll(/\P{M}\p{M}*|\p{M}+/gu)) {
    const start = match.index;
    const end = start + match[0].length;
    const piece = match[0].normalize("NFKC").toLowerCase().replace(/ё/g, "е").replace(QUOTES, '"');
    for (const char of piece.split("")) {
      if (/\s/.test(char)) {
        if (text === "" || text.endsWith(" ")) continue;
        text += " ";
      } else {
        text += char;
      }
      from.push(start);
      to.push(end);
    }
  }
  return { text, from, to };
}

export function findQuote(clause: string, quote: string): [number, number] | null {
  const needle = normalize(quote).text.trim();
  if (!needle) return null;
  const hay = normalize(clause);
  for (let at = hay.text.indexOf(needle); at >= 0; at = hay.text.indexOf(needle, at + 1)) {
    const last = at + needle.length - 1;
    // Только целыми словами: «50 000» не находится внутри «250 000».
    if (WORD.test(needle[0]) && WORD.test(hay.text[at - 1] ?? "")) continue;
    if (WORD.test(needle[needle.length - 1]) && WORD.test(hay.text[last + 1] ?? "")) continue;
    let start = hay.from[at];
    let end = hay.to[last];
    // Метку нельзя разрезать, иначе она не заменится на значение.
    for (const label of clause.matchAll(LABEL)) {
      const labelEnd = label.index + label[0].length;
      if (label.index < end && labelEnd > start) {
        start = Math.min(start, label.index);
        end = Math.max(end, labelEnd);
      }
    }
    return [start, end];
  }
  return null;
}
