import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pulse OS",
  description: "Information Context Engine",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <nav className="bg-white border-b px-6 py-3 flex gap-6 text-sm font-medium">
          <a href="/" className="text-blue-600 hover:underline">Entities</a>
          <a href="/workflows" className="text-blue-600 hover:underline">Workflows</a>
        </nav>
        <main className="container">{children}</main>
      </body>
    </html>
  );
}
