import { Upload } from "lucide-react";
import { useRef, useState } from "react";

type Props = { title: string; hint: string; disabled: boolean; onFile: (file: File) => void; className?: string };

/** Зона выбора и перетаскивания файла. */
export function DropZone({ title, hint, disabled, onFile, className = "" }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const take = (file: File | undefined) => {
    if (file && !disabled) onFile(file);
  };

  return (
    <>
      <button
        type="button"
        disabled={disabled}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          take(e.dataTransfer.files[0]);
        }}
        data-over={over && !disabled}
        className={`block w-full rounded-[20px] border-[1.5px] border-dashed border-line-hi bg-solid px-7 py-10 text-center transition enabled:hover:-translate-y-0.5 enabled:hover:border-a1 disabled:cursor-not-allowed disabled:opacity-60 data-[over=true]:-translate-y-0.5 data-[over=true]:border-a1 ${className}`}
      >
        <span className="mx-auto mb-3.5 grid size-[52px] place-items-center rounded-[14px] border bg-raised text-a1">
          <Upload />
        </span>
        <b className="mb-1 block text-base break-all">{title}</b>
        <small className="text-ink3">{hint}</small>
      </button>
      <input
        ref={input}
        type="file"
        accept=".pdf,.docx,.txt"
        hidden
        onChange={(e) => {
          take(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
    </>
  );
}
