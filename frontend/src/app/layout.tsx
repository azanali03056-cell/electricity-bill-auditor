import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Electricity Bill Auditor & Complaint Agent",
  description:
    "Independent consumer electricity bill auditing, deterministic reconciliation, and evidence-based complaint preparation.",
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
