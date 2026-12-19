import { ShieldCheck, Trash2 } from "lucide-react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";

type Props = { expiresAt: string; hasMapping: boolean; deleting: boolean; onDelete: () => void };

export function PrivacyNotice({ expiresAt, hasMapping, deleting, onDelete }: Props) {
  const expires = new Date(expiresAt).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" });
  return (
    <aside className="mb-4 flex flex-wrap items-center gap-3 rounded-[14px] border bg-surface px-4 py-3 text-[12.5px] text-ink2">
      <ShieldCheck className="size-4 flex-none text-good" />
      <p className="min-w-60 flex-1">
        {hasMapping
          ? "Персональные данные заменены метками до анализа. Реальные значения подставляются только в этой вкладке."
          : "В этой вкладке нет таблицы соответствий, поэтому вместо персональных данных показаны метки."}{" "}
        Срок хранения обезличенного текста — до {expires}. Обезличивание может что-то пропустить; анализ — подсказка,
        а не юридическое заключение.
      </p>
      <AlertDialog>
        <AlertDialogTrigger asChild>
          <Button variant="destructive" disabled={deleting}>
            <Trash2 /> Удалить документ
          </Button>
        </AlertDialogTrigger>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить документ?</AlertDialogTitle>
            <AlertDialogDescription>Текст и результаты анализа будут удалены с сервера без возможности восстановления.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={onDelete}>
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </aside>
  );
}
