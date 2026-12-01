import { notFound } from "next/navigation";
import { views } from "@/lib/views.generated";
import { routes } from "@/lib/navigation";
import { ModuleMount } from "@/components/shared/module-mount";
export function generateStaticParams() { return routes.map(r => ({ route: r.href === "/" ? [] : [r.href.slice(1)] })); }
export default async function Page({ params }: { params: Promise<{ route?: string[] }> }) {
  const { route = [] } = await params;
  const current = routes.find(r => r.href === `/${route.join("/")}`);
  if (!current) notFound();
  const View = views[current.id];
  return View ? <View /> : <ModuleMount module={current} />;
}
