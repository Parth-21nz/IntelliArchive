import type { Metadata } from "next";
import { ThemeProvider } from "@/components/theme-provider";
import { themeInitializationScript } from "@/lib/theme";
import "./globals.css";
import "./theme.css";

export const metadata: Metadata = {
  title: "IntelliArchive · A little more clarity",
  description:
    "A calmer place for your notes. Organize your subjects and find answers with sources you can follow.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{ __html: themeInitializationScript }}
        />
      </head>
      <body>
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
