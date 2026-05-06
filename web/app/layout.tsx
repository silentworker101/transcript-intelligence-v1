import "./globals.css";
import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Transcript Intelligence",
  description: "Insights across 100 call transcripts.",
};

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/by-type", label: "By call type" },
  { href: "/customers", label: "Customers" },
  { href: "/topics", label: "Topics" },
  { href: "/insights", label: "Insights" },
];

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">
        <div className="min-h-screen flex flex-col">
          <header className="border-b border-line bg-paper sticky top-0 z-10 backdrop-blur">
            <div className="max-w-7xl mx-auto px-6 py-4 flex items-center gap-8">
              <Link href="/" className="font-semibold tracking-tight text-ink no-underline">
                Transcript Intelligence
              </Link>
              <nav className="flex items-center gap-5 text-sm text-muted">
                {NAV.map((item) => (
                  <Link key={item.href} href={item.href} className="hover:text-ink no-underline">
                    {item.label}
                  </Link>
                ))}
              </nav>
              <div className="ml-auto text-xs text-muted">
                100 meetings · Feb–Apr 2026
              </div>
            </div>
          </header>
          <main className="max-w-7xl mx-auto px-6 py-8 w-full flex-1">
            {children}
          </main>
          <footer className="border-t border-line text-xs text-muted">
            <div className="max-w-7xl mx-auto px-6 py-4 flex justify-between">
              <span>Take-home assignment · pipeline + Vercel-ready dashboard</span>
              <span>Built with Next.js · OpenAI · Recharts</span>
            </div>
          </footer>
        </div>
      </body>
    </html>
  );
}
