import React, { useState } from "react";
import { Copy, Check } from "lucide-react";

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="rounded-md border border-dashed border-slate-800 p-8 text-center text-sm text-slate-500">
      {message}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-md border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-200">
      {message}
    </div>
  );
}

export function CopyableId({ id, uuid }: { id: string; uuid?: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    void navigator.clipboard?.writeText(id);
    setCopied(true);
    setTimeout(() => setCopied(false), 1200);
  };
  return (
    <span title={uuid ? `UUID: ${uuid}` : id} className="inline-flex items-center gap-1 font-mono text-xs text-cyan-300">
      {id}
      <button onClick={handleCopy} className="text-slate-500 hover:text-slate-200" aria-label={`Copy ${id}`}>
        {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
      </button>
    </span>
  );
}
