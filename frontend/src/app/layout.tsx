import type { Metadata } from "next";

import { AuthProvider } from "@/features/auth/AuthProvider";
import { ReduxProvider } from "@/store/Provider";

import "./globals.css";
import "@/features/blog/blog-ui.css";
import "@/features/auth/auth-ui.css";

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
    <html data-scroll-behavior="smooth" lang="en">
      <body>
        <ReduxProvider>
          <AuthProvider>{children}</AuthProvider>
        </ReduxProvider>
      </body>
    </html>
  );
}
