import React from "react";
import { Input } from "@/components/ui/primitives";
import { safeParseJson } from "@/utils/validation";

export function NumericUnitInput({
  label,
  unit,
  value,
  onChange,
  step = "any",
}: {
  label: string;
  unit: string;
  value: number | string;
  onChange: (val: string) => void;
  step?: string;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-300">
        {label} <span className="text-slate-500">({unit})</span>
      </span>
      <Input type="number" step={step} value={value} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export function JsonParamsEditor({
  label = "Parameters (JSON)",
  value,
  onChange,
}: {
  label?: string;
  value: string;
  onChange: (val: string) => void;
}) {
  const check = safeParseJson(value);
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-300">{label}</span>
      <textarea
        rows={3}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-md border border-slate-700 bg-slate-950 p-2 font-mono text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
      />
      {!check.ok && <div className="text-xs text-rose-400">{check.error}</div>}
    </label>
  );
}
