"use client";

import { useState } from "react";
import { Tooltip } from "@/components/ui/tooltip";
import { number } from "@/lib/format";

export function ExactValue({ value }: { value: number }) {
  const [expanded, setExpanded] = useState(false);
  const exact = String(value);
  if (Number(value.toFixed(6)) === value) return <span className="tabular-nums">{number(value, 6)}</span>;
  return <Tooltip label={"Valor exacto · " + exact}>
    <button type="button" aria-pressed={expanded}
      aria-label={(expanded ? "Redondear " : "Ver valor exacto de ") + (expanded ? exact : number(value, 6))}
      className="max-w-full break-all text-left tabular-nums underline decoration-dotted underline-offset-4 aria-pressed:text-base!"
      onClick={() => setExpanded(current => !current)}>
      {expanded ? exact : number(value, 6)}
    </button>
  </Tooltip>;
}
