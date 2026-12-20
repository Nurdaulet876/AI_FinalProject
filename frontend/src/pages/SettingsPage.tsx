import { useQueryClient } from "@tanstack/react-query";
import { Download, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";

import { type RetentionDays, useDeleteAccount, useExport, useSaveRetention, useSettings } from "@/api/client";
import { ErrorState } from "@/components/ErrorState";
import { useToast } from "@/components/toast";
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
import { endSession } from "@/lib/session";

const OPTIONS: [RetentionDays, string][] = [
  [1, "1 день"],
  [7, "7 дней"],
  [30, "30 дней"],
];

const card = "mb-4 rounded-[14px] border bg-surface p-5";

export function SettingsPage() {
  return (
    <section className="mx-auto max-w-[640px] py-8">
      <h1 className="mb-5 text-2xl font-semibold tracking-tight">Настройки</h1>
      <Retention />
      <ExportData />
      <DeleteAccount />
    </section>
  );
}

function Retention() {
  const settings = useSettings();
  const save = useSaveRetention();
  const toast = useToast();
  // Уменьшение срока удаляет документы, поэтому подтверждается отдельно.
  const [shorter, setShorter] = useState<RetentionDays | null>(null);

  if (settings.error) return <ErrorState message={settings.error.message} onRetry={() => void settings.refetch()} />;

  const data = settings.data;
  const current = data ? (data.retention_days ?? data.default_hours / 24) : null;
  const apply = (days: RetentionDays) =>
    save.mutate(days, {
      onSuccess: () => toast("Срок хранения сохранён"),
      onError: (error) => toast(error.message),
    });

  return (
    <div className={card}>
      <h2 className="mb-1 font-semibold">Срок хранения документов</h2>
      <p className="mb-3 text-[13px] text-ink2">Действует и на уже загруженные документы.</p>
      <div role="radiogroup" aria-label="Срок хранения" className="flex flex-wrap gap-2">
        {OPTIONS.map(([days, label]) => (
          <Button
            key={days}
            role="radio"
            aria-checked={current === days}
            variant="outline"
            className="aria-checked:border-a1! aria-checked:bg-raised!"
            disabled={current === null || save.isPending}
            onClick={() => {
              if (current === null || days === current) return;
              if (days < current) setShorter(days);
              else apply(days);
            }}
          >
            {label}
          </Button>
        ))}
      </div>
      <AlertDialog open={shorter !== null} onOpenChange={(open) => !open && setShorter(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Уменьшить срок хранения?</AlertDialogTitle>
            <AlertDialogDescription>
              Документы старше нового срока будут удалены сразу, без возможности восстановления.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={() => shorter && apply(shorter)}>
              Уменьшить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

function ExportData() {
  const download = useExport();
  return (
    <div className={card}>
      <h2 className="mb-1 font-semibold">Экспорт данных</h2>
      <p className="mb-3 text-[13px] text-ink2">
        Всё, что хранит сервер: email, настройки, обезличенные документы, анализы и чаты. Вместо персональных данных из
        договоров там метки.
      </p>
      <Button variant="outline" disabled={download.isPending} onClick={() => download.mutate()}>
        <Download /> Скачать JSON
      </Button>
      {download.error && (
        <p role="alert" className="mt-2 text-[13px] text-bad">
          {download.error.message}
        </p>
      )}
    </div>
  );
}

function DeleteAccount() {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const remove = useDeleteAccount();
  const client = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();

  const toggle = (next: boolean) => {
    setOpen(next);
    setPassword("");
    remove.reset();
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    remove.mutate(password, {
      onSuccess: () => {
        endSession(client);
        toast("Аккаунт и все данные удалены");
        void navigate("/login", { replace: true });
      },
    });
  };

  return (
    <div className={`${card} border-bad/40`}>
      <h2 className="mb-1 font-semibold">Удаление аккаунта</h2>
      <p className="mb-3 text-[13px] text-ink2">Удаляются аккаунт, документы, чаты и поисковые индексы. Отменить нельзя.</p>
      <AlertDialog open={open} onOpenChange={toggle}>
        <AlertDialogTrigger asChild>
          <Button variant="destructive">
            <Trash2 /> Удалить аккаунт и все данные
          </Button>
        </AlertDialogTrigger>
        <AlertDialogContent>
          {/* Обычная кнопка, а не AlertDialogAction: при неверном пароле окно не должно закрываться. */}
          <form onSubmit={submit} className="contents">
            <AlertDialogHeader>
              <AlertDialogTitle>Удалить аккаунт?</AlertDialogTitle>
              <AlertDialogDescription>Для подтверждения введите пароль.</AlertDialogDescription>
            </AlertDialogHeader>
            <label className="text-[13px] text-ink2">
              Пароль
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 h-10 w-full rounded-lg border bg-solid px-3 text-sm outline-none focus-visible:border-a1"
              />
            </label>
            {remove.error && (
              <p role="alert" className="text-[13px] text-bad">
                {remove.error.message}
              </p>
            )}
            <AlertDialogFooter>
              <AlertDialogCancel type="button">Отмена</AlertDialogCancel>
              <Button type="submit" variant="destructive" disabled={!password || remove.isPending}>
                Удалить навсегда
              </Button>
            </AlertDialogFooter>
          </form>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
