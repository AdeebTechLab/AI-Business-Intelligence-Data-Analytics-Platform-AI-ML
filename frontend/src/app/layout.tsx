import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AuthProvider } from "@/lib/auth";
import { AnalystFab } from "@/components/ui";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Business Intelligence & Data Analytics Platform",
  description:
    "AI Business Intelligence & Data Analytics Platform. Upload your business data, see verified KPIs on a dashboard, and understand exactly how every number was calculated.",
};

const themeScript = `
try {
  var saved = window.localStorage.getItem("boardwise_theme");
  var colour = window.localStorage.getItem("boardwise_colour");
  if (colour === "teal") {
    document.documentElement.setAttribute("data-color-theme", "teal");
  }
  if (saved === "dark" || (!saved && window.matchMedia("(prefers-color-scheme: dark)").matches)) {
    document.documentElement.classList.add("dark");
  }
} catch (e) {}
`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <AuthProvider>
          {children}
          <AnalystFab />
        </AuthProvider>
      </body>
    </html>
  );
}
