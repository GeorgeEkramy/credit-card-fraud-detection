import { Activity, FileUp, History, LayoutDashboard, LogOut, ScanSearch, ShieldCheck, Siren, Users } from "lucide-react";
import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { useAuth } from "../lib/auth";
import { Button, cx, ThemeToggle } from "./ui";

const PAGES = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/score", label: "Score", icon: ScanSearch },
  { to: "/guard", label: "Guard", icon: Siren },
  { to: "/batch", label: "Batch", icon: FileUp },
  { to: "/history", label: "History", icon: History },
  { to: "/monitoring", label: "Monitoring", icon: Activity },
  { to: "/admin", label: "Admin", icon: Users, adminOnly: true },
];

export function Layout() {
  const { session, signOut } = useAuth();
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);

  // Screen reader and keyboard users should land on the new page, not stay in the menu.
  useEffect(() => {
    document.title = `${PAGES.find((page) => page.to === pathname)?.label ?? "Console"} · Sentinel`;
    if (first.current) first.current = false;
    else main.current?.focus();
  }, [pathname]);

  const pages = PAGES.filter((page) => !page.adminOnly || session?.role === "admin");

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_1fr]">
      <a href="#main" className="sr-only z-50 rounded bg-brand text-brand-ink focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:flex focus:min-h-11 focus:items-center focus:px-4">
        Skip to content
      </a>
      <aside className="border-b border-line bg-surface lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:border-r lg:border-b-0">
        <div className="flex items-center justify-between gap-3 px-4 py-3">
          <span className="flex items-center gap-2 text-lg font-semibold">
            <ShieldCheck aria-hidden className="size-6 text-brand" />
            Sentinel
          </span>
          <div className="flex gap-2 lg:hidden">
            <ThemeToggle />
            <Button aria-label="Sign out" className="min-w-11 px-0" onClick={() => void signOut()}>
              <LogOut aria-hidden className="size-4" />
            </Button>
          </div>
        </div>
        <nav aria-label="Main" className="px-2 pb-2 lg:flex-1">
          <ul className="grid grid-cols-3 gap-1 lg:flex lg:flex-col">
            {pages.map(({ to, label, icon: Icon }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end={to === "/"}
                  className={({ isActive }) =>
                    cx(
                      "flex min-h-11 items-center justify-center gap-2 rounded-lg px-2 text-sm font-medium whitespace-nowrap transition-colors lg:justify-start lg:gap-2.5 lg:px-3",
                      isActive ? "bg-brand text-brand-ink" : "text-ink-soft hover:bg-raised hover:text-ink",
                    )
                  }
                >
                  <Icon aria-hidden className="size-4 shrink-0" />
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="hidden items-center gap-2 border-t border-line p-3 lg:flex">
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{session?.username}</p>
            <p className="text-xs text-ink-soft capitalize">{session?.role}</p>
          </div>
          <ThemeToggle />
          <Button aria-label="Sign out" title="Sign out" className="min-w-11 px-0" onClick={() => void signOut()}>
            <LogOut aria-hidden className="size-4" />
          </Button>
        </div>
      </aside>
      <main id="main" ref={main} tabIndex={-1} className="mx-auto w-full max-w-6xl min-w-0 p-4 outline-none sm:p-6 lg:p-8">
        <Outlet />
      </main>
    </div>
  );
}
