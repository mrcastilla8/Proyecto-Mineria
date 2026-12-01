import { CircleDashed, TriangleAlert, Inbox, Unplug } from "lucide-react";
export type StateKind = "loading" | "error" | "empty" | "unavailable";
export function State({ kind, title, description, action }: { kind: StateKind; title: string; description: string; action?: React.ReactNode }) {
  const Icon = { loading: CircleDashed, error: TriangleAlert, empty: Inbox, unavailable: Unplug }[kind];
  return <div className="state" role={kind === "error" ? "alert" : "status"} aria-busy={kind === "loading"}><Icon className="state-icon" size={24} aria-hidden /><h2>{title}</h2><p>{description}</p>{action}</div>;
}
