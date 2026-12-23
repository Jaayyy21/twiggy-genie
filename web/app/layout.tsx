import type { Metadata } from "next";
import { Baloo_2, Mukta } from "next/font/google";
import { Suspense } from "react";
import "./globals.css";
import { Header } from "./ui/header";

// Both cover Latin and Devanagari, because Genie also answers in Hindi.
const baloo = Baloo_2({ subsets: ["latin", "devanagari"], variable: "--font-baloo" });
const mukta = Mukta({
  subsets: ["latin", "devanagari"],
  weight: ["400", "600"],
  variable: "--font-mukta",
});

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Order food by chatting. Safe for your diet, allergies and budget.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${baloo.variable} ${mukta.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <Suspense fallback={<div className="h-13 border-b border-leaf-200 bg-white" />}>
          <Header />
        </Suspense>
        {children}
      </body>
    </html>
  );
}
