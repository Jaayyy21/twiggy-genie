import type { Metadata, Viewport } from "next";
import { Mukta, Yatra_One } from "next/font/google";
import { Suspense } from "react";
import "./globals.css";
import { Header } from "./ui/header";

// Both cover Latin and Devanagari, because Genie also answers in Hindi. Yatra One is drawn after
// the hand-painted signs of Indian railway stations. It has one weight, so never make it bold.
// Only the logo and the page headlines use it: small text and prices read better in Mukta.
const yatra = Yatra_One({
  subsets: ["latin", "devanagari"],
  weight: "400",
  variable: "--font-yatra",
});
const mukta = Mukta({
  subsets: ["latin", "devanagari"],
  weight: ["400", "600"],
  variable: "--font-mukta",
});

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Order food by chatting. Safe for your diet, allergies and budget.",
};

export const viewport: Viewport = { themeColor: "#0f3020" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${yatra.variable} ${mukta.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <Suspense fallback={<div className="h-15 bg-leaf-900" />}>
          <Header />
        </Suspense>
        {children}
      </body>
    </html>
  );
}
