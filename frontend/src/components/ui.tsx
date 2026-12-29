"use client";

import { useState, type InputHTMLAttributes, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AlertCircle, Eye, EyeOff, Loader2, MessageCircle } from "lucide-react";

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg
        width="32"
        height="32"
        viewBox="0 0 32 32"
        role="img"
        aria-label="AI Business Intelligence & Data Analytics Platform logo"
        className="shrink-0"
      >
        <rect width="32" height="32" rx="8" fill="#ffffff" stroke="var(--border)" />
        <rect x="5" y="18" width="4" height="7" rx="1.2" fill="#0d9488" />
        <rect x="11" y="14" width="4" height="11" rx="1.2" fill="#ea580c" />
        <rect x="17" y="10" width="4" height="15" rx="1.2" fill="#f59e0b" />
        <rect x="23" y="6" width="4" height="19" rx="1.2" fill="#115e59" />
      </svg>
      {!compact && (
        <span className="min-w-0 leading-tight">
          <span className="block text-[13px] font-bold tracking-tight text-[var(--text)] sm:text-base">
            <span className="text-[#ea580c]">AI</span> Business Intelligence
          </span>
          <span className="block text-[11px] font-semibold leading-snug text-[var(--text)] sm:text-[13px]">
            &amp; Data Analytics{" "}
            <span className="underline decoration-[#0d9488] decoration-2 underline-offset-2">
              Platform
            </span>
          </span>
        </span>
      )}
    </span>
  );
}

export const inputClass =
  "w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2.5 text-[15px] text-[var(--text)] placeholder:text-[var(--muted)] focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[var(--accent)] disabled:opacity-60";

export const labelClass =
  "mb-1.5 block text-sm font-medium text-[var(--text)]";

export const primaryButtonClass =
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg bg-[var(--accent)] px-5 py-2.5 text-[15px] font-semibold text-[var(--on-accent)] transition hover:bg-[var(--accent-hover)] hover:text-[var(--on-accent-hover)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] disabled:cursor-not-allowed disabled:opacity-60";

export const secondaryButtonClass =
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg border border-[var(--secondary)] bg-[var(--surface)] px-5 py-2.5 text-[15px] font-semibold text-[var(--secondary-strong)] transition hover:bg-[var(--secondary-soft)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--secondary)] disabled:cursor-not-allowed disabled:opacity-60";

export function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="mt-1.5 text-sm text-[var(--danger)]">
      {message}
    </p>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-lg border border-[var(--danger-border)] bg-[var(--danger-bg)] px-4 py-3 text-sm text-[var(--danger)]"
    >
      <AlertCircle size={18} className="mt-0.5 shrink-0" aria-hidden />
      <span>{message}</span>
    </div>
  );
}

export function PasswordInput(
  props: Omit<InputHTMLAttributes<HTMLInputElement>, "type">,
) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="relative">
      <input
        {...props}
        type={visible ? "text" : "password"}
        className={`${inputClass} pr-11`}
      />
      <button
        type="button"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? "Hide password" : "Show password"}
        className="absolute right-1.5 top-1/2 inline-flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-md text-[var(--muted)] transition hover:bg-[var(--surface-muted)] hover:text-[var(--text)] focus-visible:outline-2 focus-visible:outline-[var(--accent)]"
      >
        {visible ? (
          <EyeOff size={18} aria-hidden />
        ) : (
          <Eye size={18} aria-hidden />
        )}
      </button>
    </div>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <div
      role="status"
      className="flex items-center justify-center gap-3 py-14 text-[var(--muted)]"
    >
      <Loader2 size={22} className="animate-spin" aria-hidden />
      <span>{label}</span>
    </div>
  );
}

export function Card({
  title,
  children,
  action,
}: {
  title?: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 sm:p-6">
      {title && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-[var(--text)]">
            {title}
          </h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function DeveloperCredit({ className = "" }: { className?: string }) {
  return (
    <p className={`text-sm text-[var(--muted)] ${className}`}>
      Built by{" "}
      <span className="font-semibold text-[var(--text)]">Muhammad Akhtar</span>
      , AI Engineer.{" "}
      <a
        href="https://github.com/muhammadakhtar-ai"
        target="_blank"
        rel="noreferrer"
        className="font-medium text-[var(--accent-strong)] underline-offset-2 hover:underline"
      >
        GitHub
      </a>{" "}
      ·{" "}
      <a
        href="https://www.linkedin.com/in/ai-engineer-muhammad-akhtar"
        target="_blank"
        rel="noreferrer"
        className="font-medium text-[var(--accent-strong)] underline-offset-2 hover:underline"
      >
        LinkedIn
      </a>{" "}
      ·{" "}
      <a
        href="https://muhammad-akhtar-portfolio.vercel.app"
        target="_blank"
        rel="noreferrer"
        className="font-medium text-[var(--accent-strong)] underline-offset-2 hover:underline"
      >
        Portfolio
      </a>
    </p>
  );
}

// Floating chat button, bottom-right on every page. It opens the AI
// analyst, so a question is always one tap away. Hidden on the analyst
// page itself and on the sign-in screens.
export function AnalystFab() {
  const pathname = usePathname();
  if (
    pathname === "/ai-analyst" ||
    pathname === "/login" ||
    pathname === "/register"
  ) {
    return null;
  }
  return (
    <Link
      href="/ai-analyst"
      aria-label="Ask AI analyst"
      title="Ask AI analyst"
      className="group fixed bottom-4 right-4 z-50 inline-flex h-14 w-14 items-center justify-center rounded-full bg-[var(--accent)] text-[var(--on-accent)] shadow-[var(--shadow)] transition hover:bg-[var(--accent-hover)] hover:text-[var(--on-accent-hover)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] sm:bottom-6 sm:right-6"
    >
      <MessageCircle size={26} aria-hidden />
      <span className="pointer-events-none absolute right-full mr-3 hidden whitespace-nowrap rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-sm font-medium text-[var(--text)] opacity-0 shadow-[var(--shadow)] transition group-hover:opacity-100 group-focus-visible:opacity-100 sm:block">
        Ask AI analyst
      </span>
    </Link>
  );
}
