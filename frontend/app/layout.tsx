import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "NyayaAI — Your rights, in your hands",
  description:
    "Understand everyday consumer rights with clear explanations and official Indian legal sources.",
};
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
