"use client";

import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ColourThemePicker, ThemeToggle } from "@/components/theme";
import {
  DeveloperCredit,
  Logo,
  primaryButtonClass,
  secondaryButtonClass,
} from "@/components/ui";

// Plain list, not cards. Each line is something the product actually does.
const DOES = [
  {
    title: "Sales files and stock files",
    text: "Upload orders from a CSV, Excel, or PDF table. Or upload a warehouse stock sheet with product, quantity on hand, store, and reorder level. The platform works out which kind of file it is from the column names.",
  },
  {
    title: "Revenue counted properly",
    text: "Cancelled, refunded, and pending orders do not count as revenue. Discounts and refunds come off the total. The dashboard lists what was excluded, so you can argue with the number if it looks wrong.",
  },
  {
    title: "Ask, in your own words",
    text: "“Which products did not sell this month?” “How much stock is in the Lahore warehouse?” “What should I reorder?” With an LLM key added, the assistant also handles follow-ups and business advice. Either way, Python counts the numbers. The model never makes them up.",
  },
  {
    title: "Demand and stock cover",
    text: "For each product: how many sell in a typical month, whether demand is rising or falling, and roughly how many days the current stock will last. Reorder suggestions are labelled as suggestions, not orders.",
  },
  {
    title: "Reports you can take with you",
    text: "Save a sales, revenue, customer, product, or forecast report and download it as PDF, Excel, or CSV. The file matches what was on screen when you made it.",
  },
  {
    title: "Forecasts with the error shown",
    text: "Next months are estimated from your history, with the method, a backtest error, and an uncertainty range. It is an estimate. The page says so, every time.",
  },
  {
    title: "Your workspace stays yours",
    text: "Admins, analysts, and managers only ever see their own organization's files. One company cannot open another company's data.",
  },
];

export default function LandingPage() {
  const { user, loading } = useAuth();

  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--border)] bg-[var(--surface)]">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <Logo />
          <div className="flex items-center gap-2 sm:gap-3">
            <ColourThemePicker />
            <ThemeToggle />
            {!loading && user ? (
              <Link href="/dashboard" className={primaryButtonClass}>
                Open dashboard
              </Link>
            ) : (
              <>
                <Link href="/login" className={`${secondaryButtonClass} max-sm:px-3`}>
                  Sign in
                </Link>
                <Link
                  href="/register"
                  className={`${primaryButtonClass} max-sm:hidden`}
                >
                  Create your workspace
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main>
        <section className="mx-auto max-w-6xl px-4 pb-12 pt-10 sm:px-6 sm:pt-12">
          <div className="grid items-start gap-10 lg:grid-cols-[1.1fr_0.9fr]">
            <div>
              <h1 className="text-[28px] font-bold leading-[1.2] tracking-tight text-[var(--text)] sm:text-[40px]">
                <span className="text-[#ea580c]">AI</span> Business
                Intelligence
                <span className="block">
                  &amp; Data Analytics{" "}
                  <span className="underline decoration-[#0d9488] decoration-[3px] underline-offset-[6px]">
                    Platform
                  </span>
                </span>
              </h1>
              <p className="mt-5 text-xl font-semibold leading-snug tracking-tight text-[var(--text)] sm:text-2xl">
                Your sales file in.
                <br />
                Numbers you can check out.
              </p>
              <p className="mt-4 max-w-xl text-base leading-relaxed text-[var(--muted)]">
                Most dashboards ask you to trust the chart. This platform shows
                its working: which rows counted, which orders were left
                out, and which columns it used. Upload a sales or stock
                file and ask it questions in plain English.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link href="/register" className={primaryButtonClass}>
                  Create your workspace
                </Link>
                <Link href="/login" className={secondaryButtonClass}>
                  Sign in
                </Link>
              </div>
              <ul className="mt-8 space-y-2 text-[15px] text-[var(--muted)]">
                {[
                  "Empty screens say they are empty. No filler numbers.",
                  "A cancelled order never quietly becomes revenue.",
                  "Stock questions get stock answers, but only from a stock file.",
                ].map((line) => (
                  <li key={line} className="flex items-start gap-2">
                    <CheckCircle2
                      size={18}
                      className="mt-0.5 shrink-0 text-[var(--accent)]"
                      aria-hidden
                    />
                    {line}
                  </li>
                ))}
              </ul>
            </div>

            {/* Reads like a receipt for one calculation, on purpose. */}
            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
              <p className="text-sm font-semibold text-[var(--text)]">
                How a total is counted
              </p>
              <dl className="mt-4 space-y-3 text-[15px]">
                {[
                  ["Rows in your file", "all of them, profiled first"],
                  ["Counted as revenue", "completed, paid, delivered, shipped"],
                  ["Left out, and listed", "cancelled, refunded, pending"],
                  ["Subtracted", "discount and refund columns"],
                  ["Shown under the chart", "rows counted, columns used"],
                ].map(([term, detail]) => (
                  <div
                    key={term}
                    className="flex items-baseline justify-between gap-4 border-b border-dashed border-[var(--border)] pb-3 last:border-0 last:pb-0"
                  >
                    <dt className="font-medium text-[var(--text)]">{term}</dt>
                    <dd className="text-right text-[var(--muted)]">{detail}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-5 text-sm leading-relaxed text-[var(--muted)]">
                If a column is missing, that number says it is not
                available and why. It does not guess.
              </p>
            </div>
          </div>
        </section>

        <section className="border-y border-[var(--border)] bg-[var(--surface)]">
          <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
            <h2 className="text-2xl font-bold tracking-tight text-[var(--text)]">
              Getting started takes one file
            </h2>
            <ol className="mt-8 grid gap-8 md:grid-cols-3">
              {[
                [
                  "Add your data",
                  "CSV, Excel, or a PDF with a table in it. Up to 10 MB and 50,000 rows. You get a column-by-column profile and a 20-row preview before anything is charted.",
                ],
                [
                  "Look at the dashboard",
                  "Revenue, orders, customers, average order value, monthly trend, top products. Stock files get units, stock value, and low-stock lists instead.",
                ],
                [
                  "Ask the awkward questions",
                  "Why did revenue drop? Which product is sitting in the warehouse? What runs out first? Answers come with the chart and the counting shown.",
                ],
              ].map(([title, text], index) => (
                <li key={title}>
                  <p className="text-sm font-bold text-[var(--accent)]">
                    Step {index + 1}
                  </p>
                  <h3 className="mt-1.5 text-lg font-semibold text-[var(--text)]">
                    {title}
                  </h3>
                  <p className="mt-2 leading-relaxed text-[var(--muted)]">
                    {text}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <h2 className="text-2xl font-bold tracking-tight text-[var(--text)]">
            What it does
          </h2>
          <div className="mt-6 divide-y divide-[var(--border)] border-y border-[var(--border)]">
            {DOES.map((item) => (
              <article
                key={item.title}
                className="grid gap-2 py-6 sm:grid-cols-[240px_1fr] sm:gap-8"
              >
                <h3 className="font-semibold text-[var(--text)]">
                  {item.title}
                </h3>
                <p className="max-w-2xl leading-relaxed text-[var(--muted)]">
                  {item.text}
                </p>
              </article>
            ))}
          </div>

          <div className="mt-12 flex flex-wrap items-center justify-between gap-5 rounded-xl bg-[var(--accent-soft)] px-6 py-8">
            <div>
              <h2 className="text-xl font-bold tracking-tight text-[var(--text)]">
                Start with the file you already have
              </h2>
              <p className="mt-1.5 max-w-xl leading-relaxed text-[var(--muted)]">
                Create a workspace, upload last month&apos;s sales, and see
                whether the total matches what you expected.
              </p>
            </div>
            <Link href="/register" className={primaryButtonClass}>
              Create your workspace
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-[var(--border)] bg-[var(--surface)]">
        <div className="mx-auto max-w-6xl px-4 pb-24 pt-8 sm:px-6 sm:pb-10">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <Logo />
            <nav aria-label="Footer" className="flex gap-5 text-sm font-medium">
              <Link
                href="/login"
                className="text-[var(--muted)] hover:text-[var(--text)]"
              >
                Sign in
              </Link>
              <Link
                href="/register"
                className="text-[var(--muted)] hover:text-[var(--text)]"
              >
                Create your workspace
              </Link>
            </nav>
          </div>
          <DeveloperCredit className="mt-5" />
        </div>
      </footer>
    </div>
  );
}
