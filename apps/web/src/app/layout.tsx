import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "IntelliArchive · A little more clarity",
  description:
    "A calmer place for your notes. Organize your subjects and find answers with sources you can follow.",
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
