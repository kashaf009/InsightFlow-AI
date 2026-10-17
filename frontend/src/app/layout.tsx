import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "InsightFlow AI | Business intelligence with evidence",
  description: "A foundation for turning business data into clear, traceable decisions.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
