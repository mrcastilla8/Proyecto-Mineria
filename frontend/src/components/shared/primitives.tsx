"use client";
import { useId } from "react";
import { motion } from "motion/react";
export function Panel({ title, children }: { title?: string; children: React.ReactNode }) {
  return <section className="panel">{title && <h2>{title}</h2>}{children}</section>;
}
export function Field({ label, hint, error, ...input }: React.ComponentProps<"input"> & { label: string; hint?: string; error?: string }) {
  const generated = useId(); const id = input.id ?? generated;
  return <div className="field"><label htmlFor={id}>{label}</label><input {...input} id={id} aria-invalid={!!error} aria-describedby={`${id}-help`} /><small id={`${id}-help`} role={error ? "alert" : undefined}>{error ?? hint}</small></div>;
}
export function Reveal({ children }: { children: React.ReactNode }) {
  return <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: .15 }}>{children}</motion.div>;
}
