import type { Metadata } from "next";
import "./globals.css";
import { Shell } from "@/components/shared/shell";
export const metadata: Metadata = { title: "H&M Fashion Intelligence", description: "Plataforma académica local de minería de datos" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="es"><body><Shell>{children}</Shell></body></html>;
}
