import { FileCheck2, Moon, Plus } from "lucide-react";

import { Button } from "@/components/ui/button";

type Props = {
  documents: { id: string; name: string }[];
  currentId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onToggleTheme: () => void;
};

export function TopBar({ documents, currentId, onSelect, onNew, onToggleTheme }: Props) {
  return (
    <header className="sticky top-0 z-20 border-b bg-background/70 backdrop-blur-lg backdrop-saturate-150">
      <div className="mx-auto flex h-[62px] max-w-[1400px] items-center gap-3.5 px-7 max-sm:px-4">
        <button className="flex items-center gap-2.5 font-semibold tracking-tight" onClick={onNew}>
          <span className="bg-grad grid size-[30px] place-items-center rounded-[9px] text-white">
            <FileCheck2 className="size-4" />
          </span>
          <span className="max-sm:hidden">
            SmartDocument<span className="font-medium text-ink3">AI</span>
          </span>
        </button>
        <div className="flex-1" />
        <nav aria-label="Документы" className="flex max-w-[48vw] gap-1.5 overflow-auto [scrollbar-width:none] max-[980px]:hidden">
          {documents.map((d) => (
            <button
              key={d.id}
              title={d.name}
              aria-current={d.id === currentId}
              onClick={() => onSelect(d.id)}
              className="max-w-56 shrink-0 truncate rounded-full border bg-surface px-3 py-1.5 text-xs whitespace-nowrap text-ink2 transition hover:border-line-hi hover:text-ink aria-[current=true]:border-a1 aria-[current=true]:text-ink"
            >
              {d.name}
            </button>
          ))}
        </nav>
        <Button variant="outline" size="lg" onClick={onNew}>
          <Plus /> Документ
        </Button>
        <Button variant="outline" size="icon-lg" title="Сменить тему" aria-label="Сменить тему" onClick={onToggleTheme}>
          <Moon />
        </Button>
      </div>
    </header>
  );
}
