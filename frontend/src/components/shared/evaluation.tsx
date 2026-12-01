"use client";
import { useId, useRef, useState } from "react";
export function EvaluationTabs({ demonstration, evaluation }: { demonstration: React.ReactNode; evaluation: React.ReactNode }) {
  const [active, setActive] = useState(0); const id = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  return <div><div className="flex gap-2 mb-6" role="tablist" aria-label="Vista del objetivo">{["Demostración", "Evaluación"].map((label, index) => <button className="px-4 py-2 rounded border border-border aria-selected:border-accent" key={label} ref={el => { refs.current[index] = el; }} role="tab" id={`${id}-tab-${index}`} aria-controls={`${id}-panel-${index}`} aria-selected={active === index} tabIndex={active === index ? 0 : -1} onClick={() => setActive(index)} onKeyDown={event => {
    if (["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) { event.preventDefault(); const next = event.key === "Home" ? 0 : event.key === "End" ? 1 : 1 - active; setActive(next); refs.current[next]?.focus(); }
  }}>{label}</button>)}</div>{[demonstration, evaluation].map((content, index) => <div key={index} role="tabpanel" id={`${id}-panel-${index}`} aria-labelledby={`${id}-tab-${index}`} hidden={active !== index} tabIndex={0}>{content}</div>)}</div>;
}
