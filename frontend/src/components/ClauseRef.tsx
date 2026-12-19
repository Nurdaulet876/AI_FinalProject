export type Jump = (clauseId: string, quote: string) => void;

/** Ссылка «п. 4.2»: прокручивает документ к пункту и подсвечивает цитату. */
export function ClauseRef({ clauseId, quote, onJump }: { clauseId: string; quote: string; onJump: Jump }) {
  return (
    <button
      type="button"
      onClick={() => onJump(clauseId, quote)}
      className="rounded-md bg-a1/15 px-1.5 py-0.5 font-mono text-[11px] whitespace-nowrap text-a1 hover:bg-a1/25"
    >
      п. {clauseId}
    </button>
  );
}
