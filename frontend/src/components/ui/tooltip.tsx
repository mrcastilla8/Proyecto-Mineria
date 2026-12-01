"use client";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
export function Tooltip({ label, children }: { label: string; children: React.ReactNode }) {
  return <TooltipPrimitive.Provider delayDuration={250}><TooltipPrimitive.Root><TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger><TooltipPrimitive.Portal><TooltipPrimitive.Content sideOffset={8} className="max-w-80 rounded border border-border bg-elevated px-3 py-2 text-sm text-foreground shadow-xl">{label}<TooltipPrimitive.Arrow className="fill-elevated" /></TooltipPrimitive.Content></TooltipPrimitive.Portal></TooltipPrimitive.Root></TooltipPrimitive.Provider>;
}
