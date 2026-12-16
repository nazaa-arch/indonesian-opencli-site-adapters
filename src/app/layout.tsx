import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Indonesian OpenCLI Site Adapters | Safe Portal Automation",
  description:
    "Interactive catalog and safe execution planner for Indonesian OpenCLI and Browser-MCP site adapters.",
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
