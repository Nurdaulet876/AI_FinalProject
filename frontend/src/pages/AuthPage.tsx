import { type FormEvent, useState } from "react";
import { Link, Navigate, useLocation } from "react-router";

import { useLogin, useMe, useRegister } from "@/api/client";
import { Button } from "@/components/ui/button";

const input =
  "mt-1 h-10 w-full rounded-lg border bg-solid px-3 text-sm outline-none focus-visible:border-a1 focus-visible:ring-3 focus-visible:ring-ring/50";

const TEXT = {
  login: { title: "Вход", submit: "Войти", question: "Нет аккаунта?", other: "/register", link: "Регистрация" },
  register: { title: "Регистрация", submit: "Создать аккаунт", question: "Уже есть аккаунт?", other: "/login", link: "Вход" },
};

export function AuthPage({ mode }: { mode: keyof typeof TEXT }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const me = useMe();
  const login = useLogin();
  const register = useRegister();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const action = mode === "login" ? login : register;
  const text = TEXT[mode];

  if (me.data) return <Navigate to={from} replace />;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    action.mutate({ email, password });
  };

  return (
    <section className="mx-auto max-w-[400px] py-16">
      <form onSubmit={submit} className="animate-up rounded-[20px] border bg-surface p-6 shadow-glow">
        <h1 className="mb-5 text-2xl font-semibold tracking-tight">{text.title}</h1>
        <label className="mb-3.5 block text-[13px] text-ink2">
          Email
          <input className={input} type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="mb-4 block text-[13px] text-ink2">
          Пароль
          <input
            className={input}
            type="password"
            required
            minLength={mode === "register" ? 8 : undefined}
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {mode === "register" && <p className="-mt-2.5 mb-4 text-xs text-ink3">Не короче 8 символов.</p>}
        {action.error && (
          <p role="alert" className="mb-3.5 text-[13px] text-bad">
            {action.error.message}
          </p>
        )}
        <Button type="submit" size="lg" className="bg-grad w-full" disabled={action.isPending}>
          {text.submit}
        </Button>
        <p className="mt-4 text-center text-[13px] text-ink2">
          {text.question}{" "}
          <Link className="text-a1 underline-offset-4 hover:underline" to={text.other} state={location.state}>
            {text.link}
          </Link>
        </p>
      </form>
    </section>
  );
}
