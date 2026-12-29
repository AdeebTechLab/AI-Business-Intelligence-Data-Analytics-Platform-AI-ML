"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

export function ThemeToggle() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    setDark(document.documentElement.classList.contains("dark"));
  }, []);

  function toggle() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    try {
      window.localStorage.setItem("boardwise_theme", next ? "dark" : "light");
    } catch {
      // Storage can be unavailable; the toggle still works for this visit.
    }
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
      className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--surface)] text-[var(--text)] transition hover:bg-[var(--surface-muted)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
    >
      {dark ? <Sun size={18} aria-hidden /> : <Moon size={18} aria-hidden />}
    </button>
  );
}

type ColourTheme = "orange" | "teal";

const COLOUR_OPTIONS: { value: ColourTheme; label: string; swatch: string }[] = [
  { value: "orange", label: "Warm Orange", swatch: "#ea580c" },
  { value: "teal", label: "Teal Ocean", swatch: "#0d9488" },
];

export function ColourThemePicker({ fullWidth = false }: { fullWidth?: boolean }) {
  const [colour, setColour] = useState<ColourTheme>("orange");

  useEffect(() => {
    setColour(
      document.documentElement.getAttribute("data-color-theme") === "teal"
        ? "teal"
        : "orange",
    );
  }, []);

  function pick(next: ColourTheme) {
    setColour(next);
    if (next === "teal") {
      document.documentElement.setAttribute("data-color-theme", "teal");
    } else {
      document.documentElement.removeAttribute("data-color-theme");
    }
    try {
      window.localStorage.setItem("boardwise_colour", next);
    } catch {
      // Storage can be unavailable; the picker still works for this visit.
    }
  }

  return (
    <div
      role="group"
      aria-label="Colour theme"
      className={`flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-1 ${fullWidth ? "w-full" : "w-auto shrink-0"}`}
    >
      {COLOUR_OPTIONS.map((option) => {
        const active = colour === option.value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={active}
            title={option.label}
            onClick={() => pick(option.value)}
            className={`inline-flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1.5 text-[13px] font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[var(--accent)] ${
              active
                ? "bg-[var(--accent-soft)] text-[var(--text)]"
                : "text-[var(--muted)] hover:bg-[var(--surface-muted)]"
            }`}
          >
            <span
              aria-hidden
              className="h-3.5 w-3.5 shrink-0 rounded-full border border-black/10"
              style={{ backgroundColor: option.swatch }}
            />
            <span className="hidden sm:inline">{option.label}</span>
            <span className="sr-only sm:hidden">{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}
