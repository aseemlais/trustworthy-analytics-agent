import "@fontsource-variable/dm-sans";
import "./style.css";
import type { ReactNode } from "react";

export const metadata = { title: "Trustworthy | Retail analytics" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
