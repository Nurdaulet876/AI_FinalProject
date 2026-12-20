import { FileCheck2, LogOut, Moon, Settings, User } from "lucide-react";
import { DropdownMenu } from "radix-ui";
import { Link, NavLink } from "react-router";

import { Button } from "@/components/ui/button";

type Props = { email: string | null; onLogout: () => void; onToggleTheme: () => void };

const link =
  "shrink-0 rounded-full px-3 py-1.5 text-[13px] whitespace-nowrap text-ink2 transition hover:text-ink aria-[current=page]:bg-raised aria-[current=page]:text-ink";

export function TopBar({ email, onLogout, onToggleTheme }: Props) {
  const items = email
    ? [["/", "Новый"], ["/documents", "Документы"], ["/compare", "Сравнить"], ["/quality", "Качество"], ["/privacy", "Приватность"]]
    : [["/privacy", "Приватность"], ["/login", "Войти"]];

  return (
    <header className="sticky top-0 z-20 border-b bg-background/70 backdrop-blur-lg backdrop-saturate-150">
      <div className="mx-auto flex min-h-[62px] max-w-[1400px] flex-wrap items-center gap-3.5 px-7 max-sm:gap-2 max-sm:px-4 max-sm:py-2">
        <Link className="flex items-center gap-2.5 font-semibold tracking-tight" to="/" aria-label="SmartDocument AI">
          <span className="bg-grad grid size-[30px] place-items-center rounded-[9px] text-white">
            <FileCheck2 className="size-4" />
          </span>
          <span className="max-sm:hidden">
            SmartDocument<span className="font-medium text-ink3">AI</span>
          </span>
        </Link>
        <div className="flex-1" />
        <nav aria-label="Разделы" className="flex min-w-0 gap-1 overflow-auto [scrollbar-width:none] max-sm:order-last max-sm:w-full max-sm:flex-wrap">
          {items.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={link}>
              {label}
            </NavLink>
          ))}
        </nav>
        <Button variant="outline" size="icon-lg" title="Сменить тему" aria-label="Сменить тему" onClick={onToggleTheme}>
          <Moon />
        </Button>
        {email && (
          <DropdownMenu.Root>
            <DropdownMenu.Trigger asChild>
              <Button variant="outline" size="icon-lg" aria-label="Меню пользователя">
                <User />
              </Button>
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content align="end" sideOffset={6} className="z-30 min-w-52 rounded-xl border border-line-hi bg-solid p-1.5 text-[13px] shadow-glow">
                <DropdownMenu.Label className="max-w-64 truncate px-2.5 py-1.5 text-ink3">{email}</DropdownMenu.Label>
                <DropdownMenu.Item asChild>
                  <Link to="/settings" className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 outline-none data-[highlighted]:bg-raised">
                    <Settings className="size-4" /> Настройки
                  </Link>
                </DropdownMenu.Item>
                <DropdownMenu.Item
                  onSelect={onLogout}
                  className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 outline-none data-[highlighted]:bg-raised"
                >
                  <LogOut className="size-4" /> Выйти
                </DropdownMenu.Item>
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        )}
      </div>
    </header>
  );
}
