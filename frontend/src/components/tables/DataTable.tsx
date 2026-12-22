import React, { useMemo, useState } from "react";
import { Input } from "@/components/ui/primitives";

export interface ColumnDef<T> {
  key: string;
  header: string;
  render: (row: T) => React.ReactNode;
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  searchPlaceholder = "Filter...",
  filterFn,
  emptyMessage = "No records available.",
  onRowClick,
}: {
  rows: T[];
  columns: ColumnDef<T>[];
  rowKey: (row: T) => string;
  searchPlaceholder?: string;
  filterFn?: (row: T, query: string) => boolean;
  emptyMessage?: string;
  onRowClick?: (row: T) => void;
}) {
  const [query, setQuery] = useState("");
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q || !filterFn) return rows;
    return rows.filter((r) => filterFn(r, q));
  }, [rows, query, filterFn]);

  return (
    <div className="space-y-2.5">
      {filterFn && (
        <div className="max-w-xs">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={searchPlaceholder}
          />
        </div>
      )}
      <div className="overflow-x-auto rounded-md border border-slate-800">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="bg-slate-900/90 text-slate-400">
            <tr>
              {columns.map((c) => (
                <th key={c.key} className="border-b border-slate-800 px-3 py-2 font-medium uppercase tracking-wider">
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80 bg-slate-950/50">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="px-3 py-6 text-center text-slate-500">
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              filtered.map((row) => (
                <tr
                  key={rowKey(row)}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={onRowClick ? "cursor-pointer hover:bg-slate-800/50" : "hover:bg-slate-900/50"}
                >
                  {columns.map((c) => (
                    <td key={c.key} className="px-3 py-2 text-slate-200">
                      {c.render(row)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
