import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "WakeLine",
  description: "Temporal-backed AI workflow for wakeful order monitoring.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="font-[var(--font-body)] text-ink antialiased">{children}</body>
    </html>
  );
}
