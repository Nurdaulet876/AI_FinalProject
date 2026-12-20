import { Send, Sparkles } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { ApiError, useAsk, useChat, type ChatMessage } from "@/api/client";
import { ClauseRef, type Jump } from "@/components/ClauseRef";
import { ErrorState } from "@/components/ErrorState";
import { GroundingBadge } from "@/components/GroundingBadge";
import { Button } from "@/components/ui/button";
import { loadChatMapping, unmask, type Mapping } from "@/lib/unmask";

const SAMPLE_SUGGESTIONS = [
  "Какая арендная плата в месяц?",
  "Возвращается ли депозит при расторжении?",
  "Может ли арендодатель расторгнуть договор без причин?",
  "Можно ли держать кошку?",
  "Какая пеня за просрочку оплаты?",
];
const SUGGESTIONS = ["Какие штрафы?", "Как расторгнуть договор?", "Когда платить?"];
// Временные сбои: сеть, лимит, ошибка или перегрузка сервиса. Остальное повтор не исправит.
const RETRYABLE = [0, 429, 500, 502, 503, 504];

type Props = { documentId: string; mapping: Mapping; sample: boolean; onJump: Jump };

function Bubble({ role, children }: { role: ChatMessage["role"]; children: ReactNode }) {
  return (
    <div
      className={`animate-up max-w-[86%] rounded-2xl px-3.5 py-2.5 text-[13.5px] break-words whitespace-pre-line ${
        role === "user" ? "bg-grad self-end rounded-br-[5px] text-white" : "self-start rounded-bl-[5px] border bg-raised"
      }`}
    >
      {children}
    </div>
  );
}

export function ChatTab({ documentId, mapping, sample, onJump }: Props) {
  const history = useChat(documentId);
  const ask = useAsk(documentId);
  const [input, setInput] = useState("");
  const log = useRef<HTMLDivElement>(null);
  const messages = history.data ?? [];
  const all = { ...mapping, ...loadChatMapping(documentId) };

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [messages.length, ask.isPending]);

  const send = (question: string) => {
    if (!question.trim() || ask.isPending) return;
    setInput("");
    // При ошибке вопрос возвращается в поле ввода.
    ask.mutate(question.trim(), { onError: () => setInput(question) });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    send(input);
  };
  const error = ask.error;
  const retryable = error instanceof ApiError && RETRYABLE.includes(error.status);

  return (
    <div className="flex h-[calc(100vh-380px)] min-h-[390px] flex-col">
      <div ref={log} role="log" className="flex flex-1 flex-col gap-2.5 overflow-auto px-0.5 pt-1 pb-2.5">
        {history.isError && <ErrorState message={history.error.message} onRetry={() => void history.refetch()} />}
        {messages.length === 0 && !ask.isPending && !history.isLoading && !history.isError && (
          <div className="m-auto max-w-80 text-center text-[13px] text-ink3">
            <span className="bg-grad mx-auto mb-2.5 grid size-11 place-items-center rounded-xl text-white">
              <Sparkles className="size-5" />
            </span>
            Спросите что угодно о договоре. Ответ строится только по тексту документа и всегда со ссылкой на пункт.
          </div>
        )}
        {messages.map((message, i) => (
          <Bubble key={i} role={message.role}>
            {unmask(message.text, all)}
            {message.citations && message.citations.length > 0 && (
              <div className="mt-2 border-t pt-2 text-[11.5px] text-ink3">
                Источники
                {message.citations.map((c, j) => (
                  <div key={j} className="mt-1.5 flex items-center gap-1.5">
                    <ClauseRef clauseId={c.clause_id} quote={c.quote} onJump={onJump} />
                    <span className="min-w-0 flex-1 truncate">«{unmask(c.quote, all)}»</span>
                    {!c.verified && <GroundingBadge ok={false} />}
                  </div>
                ))}
              </div>
            )}
          </Bubble>
        ))}
        {ask.isPending && (
          <>
            <Bubble role="user">{ask.variables}</Bubble>
            <Bubble role="bot">
              <span aria-label="Ответ готовится" className="inline-flex gap-1">
                {[0, 150, 300].map((delay) => (
                  <i key={delay} className="size-1.5 animate-bounce rounded-full bg-ink3" style={{ animationDelay: `${delay}ms` }} />
                ))}
              </span>
            </Bubble>
          </>
        )}
      </div>
      {error && (
        <div className="mb-1.5 flex items-center gap-2">
          <p role="alert" className="text-xs text-bad">
            {error.message}
          </p>
          {retryable && (
            <Button type="button" size="xs" variant="outline" onClick={() => send(ask.variables ?? "")}>
              Повторить
            </Button>
          )}
        </div>
      )}
      <div className="mb-2.5 flex flex-wrap gap-1.5">
        {(sample ? SAMPLE_SUGGESTIONS : SUGGESTIONS).map((question) => (
          <button
            key={question}
            type="button"
            disabled={ask.isPending}
            onClick={() => send(question)}
            className="rounded-full border bg-raised px-3 py-1.5 text-xs text-ink2 transition enabled:hover:border-a1 enabled:hover:text-ink disabled:opacity-50"
          >
            {question}
          </button>
        ))}
      </div>
      <form
        onSubmit={submit}
        className="flex gap-2 rounded-[14px] border border-line-hi bg-solid p-1.5 focus-within:border-a1 focus-within:ring-4 focus-within:ring-a1/15"
      >
        <input
          aria-label="Вопрос по договору"
          value={input}
          maxLength={1000}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Например: можно ли расторгнуть досрочно?"
          className="min-w-0 flex-1 bg-transparent px-2.5 py-2 text-ink outline-none"
        />
        <Button type="submit" size="icon-lg" className="bg-grad self-center" aria-label="Отправить" disabled={!input.trim() || ask.isPending}>
          <Send />
        </Button>
      </form>
    </div>
  );
}
