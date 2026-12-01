"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { MotionConfig } from "motion/react";
import { routes } from "@/lib/navigation";

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [online, setOnline] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/v1/health", { signal: controller.signal }).then(async r => {
      const data: unknown = await r.json();
      setOnline(r.ok && typeof data === "object" && data !== null && "status" in data && data.status === "ok");
    }).catch(() => setOnline(false));
    return () => controller.abort();
  }, [pathname]);
  return <MotionConfig reducedMotion="user"><a className="skip-link" href="#contenido">Saltar al contenido</a><div className="shell"><aside className="sidebar"><Link className="brand" href="/" aria-label="H&M Fashion Intelligence, inicio"><span className="brand-mark">H&M</span><p>Fashion<br />Intelligence</p></Link><p className="nav-label">Explorar el estudio</p><nav aria-label="Navegación principal">{routes.map(route => <Link key={route.id} className="nav-item" href={route.href} aria-current={pathname === route.href ? "page" : undefined}><span className="nav-number">{route.number}</span><span>{route.label}</span></Link>)}</nav><div className="sidebar-footer"><strong>Grupo 2 · Minería de datos</strong>Estudio académico independiente<br />Datos históricos · 2018–2020</div></aside><div className="workspace"><header className="topbar"><p>{routes.find(r => r.href === pathname)?.label ?? "Fashion Intelligence"} / Estudio H&M</p><span className="api-status" role="status"><span className={`status-dot ${online ? "online" : ""}`} />{online ? "API conectada" : "API sin conexión"}</span></header><main id="contenido" tabIndex={-1}>{children}</main></div></div></MotionConfig>;
}
