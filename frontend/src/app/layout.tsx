import type { Metadata, Viewport } from "next";
import "@fontsource-variable/cormorant-garamond";
import "@fontsource-variable/figtree";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: { default: "Taupe Atelier", template: "%s | Taupe Atelier" },
  description: "Ready-made and made-to-order clothing, with virtual try-on and personal color recommendations.",
};
export const viewport: Viewport = { themeColor: "#f1ece6" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body><Providers>{children}</Providers></body>
    </html>
  );
}
