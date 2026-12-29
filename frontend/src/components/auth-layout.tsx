"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { ColourThemePicker, ThemeToggle } from "./theme";
import { Logo } from "./ui";

export function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <div className="min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <Link href="/" aria-label="AI Business Intelligence & Data Analytics Platform home">
          <Logo />
        </Link>
        <ColourThemePicker />
        <ThemeToggle />
      </header>
      <main className="mx-auto max-w-md px-4 pb-16 pt-6 sm:pt-10">
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 shadow-[var(--shadow)] sm:p-8">
          <p className="mb-3 text-[13px] font-semibold leading-snug text-[var(--accent-strong)]">
            AI Business Intelligence & Data Analytics Platform
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--text)]">
            {title}
          </h1>
          <p className="mt-2 leading-relaxed text-[var(--muted)]">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
      </main>
    </div>
  );
}
