import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "NyayaAI — Your rights, in your hands",
  description:
    "Explore everyday Indian legal questions across shopping, renting, roads, safety, digital life and police rights, with clear answers and official sources.",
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
