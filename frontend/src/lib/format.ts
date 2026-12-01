export function number(value: number, digits = 3) { return new Intl.NumberFormat("es-PE", { maximumFractionDigits: digits }).format(value); }
export function percentage(fraction: number) { return new Intl.NumberFormat("es-PE", { style: "percent", maximumFractionDigits: 2 }).format(fraction); }
export function isoDate(value: string) { return new Intl.DateTimeFormat("es-PE", { timeZone: "UTC", dateStyle: "medium" }).format(new Date(`${value}T00:00:00Z`)); }
