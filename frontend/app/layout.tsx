import type { Metadata, Viewport } from "next";
import { Instrument_Serif, Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const instrumentSerif = Instrument_Serif({
  weight: "400",
  style: ["normal", "italic"],
  subsets: ["latin"],
  variable: "--font-instrument-serif",
});

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
});

const FAVICON_SVG =
  "data:image/svg+xml," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#FAF9F6" stroke="#E7E4DD" stroke-width="1.5"/><path d="M16 7v18M7 16h18" stroke="#1E3A5F" stroke-width="3.2" stroke-linecap="round"/></svg>'
  );

export const metadata: Metadata = {
  title: "MediCheck — Cross-Model Medicine Interaction Checker",
  description:
    "A medicine interaction checker you can trust, because it shows you when AI models disagree.",
  icons: {
    icon: [{ url: FAVICON_SVG, type: "image/svg+xml" }],
  },
};

export const viewport: Viewport = {
  themeColor: "#FAF9F6",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${instrumentSerif.variable} ${inter.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col bg-bg text-ink font-sans">
        {children}
      </body>
    </html>
  );
}
