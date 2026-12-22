import React, { useEffect, useRef, useState } from "react";
import { apiClient, ApiClientError } from "@/services/http";
import type { CommandExecutionResponse } from "@/types";

interface TerminalEntry {
  id: string;
  input: string;
  timestamp: string;
  ok: boolean;
  status: string;
  commandKey?: string;
  tick?: number | null;
  message: string;
  data?: Record<string, unknown>;
}

const QUICK_COMMANDS = ["help", "sim status", "sim start", "sim pause", "sim step 1"];

export default function TerminalPage() {
  const [input, setInput] = useState("");
  const [running, setRunning] = useState(false);
  const [entries, setEntries] = useState<TerminalEntry[]>([
    {
      id: "welcome",
      input: "session",
      timestamp: new Date().toLocaleTimeString(),
      ok: true,
      status: "READY",
      message: "Connected to Veyra Forge live command API (/api/v1/commands/raw). Type 'help' to list commands.",
    },
  ]);
  const [history, setHistory] = useState<string[]>([]);
  const [historyIdx, setHistoryIdx] = useState<number>(-1);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [entries]);

  async function runCommand(rawLine: string) {
    const trimmed = rawLine.trim();
    if (!trimmed || running) return;

    if (trimmed.toLowerCase() === "clear" || trimmed.toLowerCase() === "cls") {
      setEntries([]);
      setInput("");
      return;
    }

    setHistory((prev) => [trimmed, ...prev.filter((c) => c !== trimmed)].slice(0, 100));
    setHistoryIdx(-1);
    setInput("");
    setRunning(true);

    const entryId = `${Date.now()}-${Math.random().toString(16).slice(2, 6)}`;
    try {
      const res: CommandExecutionResponse = await apiClient.submitRawCommand(trimmed);
      setEntries((prev) => [
        ...prev,
        {
          id: entryId,
          input: trimmed,
          timestamp: new Date().toLocaleTimeString(),
          ok: res.ok,
          status: res.status,
          commandKey: res.command_key,
          tick: res.tick,
          message: res.message,
          data: res.data && Object.keys(res.data).length > 0 ? res.data : undefined,
        },
      ]);
    } catch (err) {
      const msg =
        err instanceof ApiClientError
          ? `${err.errorCode}: ${err.message}`
          : err instanceof Error
            ? err.message
            : "Request failed";
      setEntries((prev) => [
        ...prev,
        {
          id: entryId,
          input: trimmed,
          timestamp: new Date().toLocaleTimeString(),
          ok: false,
          status: "ERROR",
          message: msg,
        },
      ]);
    } finally {
      setRunning(false);
      inputRef.current?.focus();
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter") {
      e.preventDefault();
      void runCommand(input);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (history.length === 0) return;
      const nextIdx = Math.min(historyIdx + 1, history.length - 1);
      setHistoryIdx(nextIdx);
      setInput(history[nextIdx]);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (historyIdx <= 0) {
        setHistoryIdx(-1);
        setInput("");
        return;
      }
      const nextIdx = historyIdx - 1;
      setHistoryIdx(nextIdx);
      setInput(history[nextIdx]);
    }
  }

  return (
    <div className="flex h-full flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold text-slate-100">Live Terminal</h1>
          <p className="text-xs text-slate-400">
            Executes directly against the running backend simulation. Changes sync to the UI over WebSocket.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {QUICK_COMMANDS.map((cmd) => (
            <button
              key={cmd}
              onClick={() => void runCommand(cmd)}
              disabled={running}
              className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-xs text-cyan-300 hover:border-cyan-500/60 hover:bg-slate-800 disabled:opacity-50"
            >
              {cmd}
            </button>
          ))}
          <button
            onClick={() => setEntries([])}
            className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
          >
            Clear
          </button>
        </div>
      </div>

      <div
        onClick={() => inputRef.current?.focus()}
        className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border border-slate-800 bg-slate-950 font-mono text-xs"
      >
        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {entries.map((entry) => (
            <div key={entry.id} className="space-y-1 border-b border-slate-900 pb-2">
              <div className="flex items-center gap-2 text-slate-300">
                <span className="text-cyan-400">veyra&gt;</span>
                <span className="font-semibold text-slate-100">{entry.input}</span>
                <span className="ml-auto text-[10px] text-slate-500">
                  {entry.timestamp}
                  {entry.tick !== null && entry.tick !== undefined ? ` · tick ${entry.tick}` : ""}
                </span>
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                    entry.ok
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-rose-500/15 text-rose-300"
                  }`}
                >
                  {entry.status}
                </span>
              </div>
              {entry.message && (
                <div className="whitespace-pre-wrap pl-4 text-slate-300">{entry.message}</div>
              )}
              {entry.data && (
                <pre className="ml-4 overflow-x-auto rounded border border-slate-800/80 bg-slate-900/70 p-2 text-[11px] text-slate-200">
                  {JSON.stringify(entry.data, null, 2)}
                </pre>
              )}
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        <div className="flex items-center gap-2 border-t border-slate-800 bg-slate-900/60 px-4 py-2.5">
          <span className="font-semibold text-cyan-400">veyra&gt;</span>
          <input
            ref={inputRef}
            autoFocus
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={running}
            placeholder="Type a command (e.g. help, sim status, sim start) and press Enter..."
            className="flex-1 bg-transparent text-slate-100 placeholder-slate-500 outline-none"
          />
          <button
            onClick={() => void runCommand(input)}
            disabled={running || !input.trim()}
            className="rounded bg-cyan-600 px-3 py-1 text-xs font-medium text-white hover:bg-cyan-500 disabled:opacity-40"
          >
            {running ? "Running..." : "Run"}
          </button>
        </div>
      </div>
    </div>
  );
}
