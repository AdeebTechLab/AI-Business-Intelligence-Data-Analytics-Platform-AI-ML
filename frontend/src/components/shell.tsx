"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Building2, ChartLine, Database, FileText, LayoutDashboard, LogOut, Sparkles } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ROLE_LABELS } from "@/lib/types";
import { ColourThemePicker, ThemeToggle } from "./theme";
import { DeveloperCredit, Logo, Spinner } from "./ui";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/data-sources", label: "Data sources", icon: Database },
  { href: "/ai-analyst", label: "AI analyst", icon: Sparkles },
  { href: "/advanced-analytics", label: "Advanced analytics", icon: ChartLine },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/organization", label: "Organization", icon: Building2 },
];

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  const { user, loading, signOut } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-10">
        <Spinner label="Checking your session…" />
      </main>
    );
  }

  async function handleSignOut() {
    await signOut();
    router.replace("/");
  }

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="border-b border-[var(--border)] bg-[var(--surface)] lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-3 px-4 py-4 sm:px-5">
          <Link href="/dashboard" aria-label="AI Business Intelligence & Data Analytics Platform dashboard">
            <Logo />
          </Link>
          <div className="flex items-center gap-2 lg:hidden">
            <ColourThemePicker />
            <ThemeToggle />
          </div>
        </div>
        <nav aria-label="Main" className="px-3 pb-4 lg:flex-1">
          <ul className="flex gap-1 overflow-x-auto lg:flex-col lg:overflow-visible">
            {NAV.map((item) => {
              const active = pathname === item.href;
              const Icon = item.icon;
              return (
                <li key={item.href} className="shrink-0">
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-[15px] font-medium transition focus-visible:outline-2 focus-visible:outline-[var(--accent)] ${
                      active
                        ? "bg-[var(--accent-soft)] text-[var(--text)]"
                        : "text-[var(--muted)] hover:bg-[var(--surface-muted)] hover:text-[var(--text)]"
                    }`}
                  >
                    <Icon size={18} aria-hidden />
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className="hidden border-t border-[var(--border)] p-4 lg:block">
          <div className="flex items-center gap-2.5">
            <span
              aria-hidden
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] text-sm font-bold text-[var(--accent-strong)]"
            >
              {user.name
                .split(" ")
                .map((part) => part[0])
                .slice(0, 2)
                .join("")
                .toUpperCase()}
            </span>
            <p className="truncate text-sm font-semibold text-[var(--text)]">
              {user.name}
            </p>
          </div>
          <p className="truncate text-sm text-[var(--muted)]">{user.email}</p>
          {user.organization && (
            <p className="mt-1 truncate text-sm text-[var(--muted)]">
              {user.organization.name}
              {user.role ? ` · ${ROLE_LABELS[user.role]}` : ""}
            </p>
          )}
          <div className="mt-3 flex items-center gap-2">
            <button
              type="button"
              onClick={handleSignOut}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-[var(--border)] px-3 py-2 text-sm font-semibold text-[var(--text)] transition hover:bg-[var(--surface-muted)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
            >
              <LogOut size={16} aria-hidden /> Sign out
            </button>
            <ThemeToggle />
          </div>
          <div className="mt-2">
            <ColourThemePicker fullWidth />
          </div>
          <DeveloperCredit className="mt-4 text-[13px] leading-relaxed" />
        </div>
      </aside>

      <div className="min-w-0">
        <header className="border-b border-[var(--border)] bg-[var(--surface)] px-4 py-5 sm:px-6 lg:px-8">
          <div className="mx-auto flex max-w-6xl flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-[var(--text)]">
                {title}
              </h1>
              {subtitle && (
                <p className="mt-1 text-[15px] text-[var(--muted)]">
                  {subtitle}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={handleSignOut}
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] px-3 py-2 text-sm font-semibold text-[var(--text)] transition hover:bg-[var(--surface-muted)] focus-visible:outline-2 focus-visible:outline-[var(--accent)] lg:hidden"
            >
              <LogOut size={16} aria-hidden /> Sign out
            </button>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
