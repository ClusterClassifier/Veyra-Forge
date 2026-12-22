export function fmtNumber(val: number | null | undefined, decimals = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toFixed(decimals);
}

export function fmtVoltage(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${v.toFixed(1)} V`;
}

export function fmtCurrent(a: number | null | undefined): string {
  return a === null || a === undefined ? "—" : `${a.toFixed(2)} A`;
}

export function fmtPower(w: number | null | undefined): string {
  if (w === null || w === undefined) return "—";
  if (Math.abs(w) >= 1000) return `${(w / 1000).toFixed(2)} kW`;
  return `${w.toFixed(1)} W`;
}

export function fmtTemp(c: number | null | undefined): string {
  return c === null || c === undefined ? "—" : `${c.toFixed(1)} °C`;
}

export function fmtTick(tick: number | null | undefined): string {
  if (tick === null || tick === undefined) return "—";
  return String(tick).padStart(6, "0");
}
