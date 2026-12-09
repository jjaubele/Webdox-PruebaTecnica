import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";
import { Nav, NavFallback } from "@/components/nav";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "Reuniones comerciales · Webdox", template: "%s · Webdox" },
  description:
    "Clasificación de reuniones de venta con un LLM y su relación con el cierre, para decidir dónde enfocarse.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="es" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="min-h-full font-sans">
        <div className="mx-auto flex min-h-screen max-w-[1400px] flex-col lg:flex-row">
          <aside className="border-hairline lg:sticky lg:top-0 lg:h-screen lg:w-60 lg:shrink-0 lg:border-r">
            <div className="px-5 pt-6 pb-4">
              <p className="text-xs font-medium tracking-wide text-ink-2 uppercase">Webdox · Preventa</p>
              <p className="mt-1 text-lg leading-tight font-semibold">Reuniones comerciales</p>
            </div>
            <Suspense fallback={<NavFallback />}>
              <Nav />
            </Suspense>
          </aside>
          <main className="min-w-0 flex-1 px-5 py-6 lg:px-10 lg:py-8">{children}</main>
        </div>
      </body>
    </html>
  );
}
