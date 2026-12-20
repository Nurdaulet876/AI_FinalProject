import { useState } from "react";

import { DropZone } from "@/components/DropZone";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Textarea } from "@/components/ui/textarea";
import { SAMPLE_NAME, SAMPLE_TEXT } from "@/lib/sample";

type Props = {
  consent: boolean;
  onConsentChange: (value: boolean) => void;
  onFile: (file: File) => void;
};

const FEATURES = [
  ["01 · риски", "Невозвратные депозиты, автопролонгация, односторонние изменения, штрафы"],
  ["02 · цитаты", "Каждый вывод проверяется: цитата должна быть в указанном пункте"],
  ["03 · чат", "Вопросы на обычном языке, ответ только по тексту документа"],
];

const textFile = (text: string, name: string) => new File([text], name, { type: "text/plain" });

export function Hero({ consent, onConsentChange, onFile }: Props) {
  const [pasting, setPasting] = useState(false);
  const [text, setText] = useState("");

  const take = (file: File | undefined) => {
    if (file && consent) onFile(file);
  };

  return (
    <section className="grid min-h-[calc(100vh-62px)] place-items-center py-10 text-center">
      <div className="w-full">
        <span className="rounded-full border bg-surface px-2.5 py-0.5 text-[11.5px] text-ink2">
          PDF · DOCX · TXT · выводы со ссылками на пункты
        </span>
        <h1 className="mt-4 mb-3.5 text-[clamp(34px,5vw,58px)] leading-[1.05] font-bold tracking-[-.035em]">
          Поймите договор
          <br />
          <span className="text-grad">до того, как подпишете</span>
        </h1>
        <p className="mx-auto mb-8 max-w-[560px] text-[17px] text-ink2">
          Загрузите договор аренды, оказания услуг или счёт. SmartDocument найдёт рискованные пункты, сроки и скрытые
          платежи со ссылкой на конкретный пункт.
        </p>

        <label className="mx-auto mb-4 flex max-w-[620px] items-start gap-2.5 text-left text-[13px] text-ink2">
          <Checkbox className="mt-0.5" checked={consent} onCheckedChange={(v) => onConsentChange(v === true)} />
          <span>
            Понимаю, что обезличенный текст анализируется внешними ИИ-сервисами (Anthropic, Google). Я не загружаю документы, которые нельзя
            показывать третьим лицам.
          </span>
        </label>

        <DropZone
          title="Перетащите файл сюда"
          hint={consent ? "или нажмите, чтобы выбрать · PDF, DOCX, TXT · до 10 МБ" : "сначала отметьте согласие выше"}
          disabled={!consent}
          onFile={take}
          className="mx-auto max-w-[620px]"
        />

        <div className="mt-4 flex flex-wrap justify-center gap-2.5">
          <Button size="lg" className="bg-grad" disabled={!consent} onClick={() => take(textFile(SAMPLE_TEXT, SAMPLE_NAME))}>
            Попробовать на примере
          </Button>
          <Button size="lg" variant="outline" disabled={!consent} onClick={() => setPasting((v) => !v)}>
            Вставить текст
          </Button>
        </div>
        {pasting && (
          <div className="mx-auto mt-3.5 max-w-[620px]">
            <Textarea
              aria-label="Текст договора"
              className="max-h-72 min-h-32"
              placeholder={"1. Предмет договора\n1.1. ..."}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <Button className="mt-2" disabled={!consent || !text.trim()} onClick={() => take(textFile(text, "Вставленный текст.txt"))}>
              Анализировать
            </Button>
          </div>
        )}

        <div className="mx-auto mt-12 grid max-w-[820px] grid-cols-3 gap-3 text-left max-[980px]:grid-cols-1">
          {FEATURES.map(([title, body]) => (
            <div key={title} className="rounded-[14px] border bg-surface p-4">
              <div className="mb-1 font-mono text-xs font-semibold text-a1">{title}</div>
              <div className="text-[13px] text-ink2">{body}</div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
