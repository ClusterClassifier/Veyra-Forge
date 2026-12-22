import React, { useState } from "react";
import { Pause, Play, Square, StepForward } from "lucide-react";
import { SPEED_PRESETS } from "@/app/constants";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { useSimulationControls } from "@/hooks/useSimulation";
import type { FullSystemStateResponse } from "@/types";
import { fmtTick } from "@/utils/formatters";
import { formatSimDuration } from "@/utils/units";

export function SimulationControlPanel({ state }: { state: FullSystemStateResponse }) {
  const controls = useSimulationControls();
  const [stepCount, setStepCount] = useState("1");
  const simState = state.simulation.state;
  const isRunning = simState === "RUNNING";
  const isPaused = simState === "PAUSED";

  return (
    <Card>
      <CardHeader>
        <CardTitle>Simulation & Master Clock Controls</CardTitle>
        <span className="font-mono text-xs text-slate-400">
          Seed: {state.simulation.master_seed ?? "—"} • Tick {state.clock.tick_duration_ms}ms
        </span>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            onClick={() => (isPaused ? controls.resume.mutate() : controls.start.mutate())}
            disabled={isRunning || controls.start.isPending || controls.resume.isPending}
          >
            <Play className="h-4 w-4" /> {isPaused ? "Resume" : "Start"}
          </Button>
          <Button onClick={() => controls.pause.mutate()} disabled={!isRunning || controls.pause.isPending}>
            <Pause className="h-4 w-4" /> Pause
          </Button>
          <Button variant="danger" onClick={() => controls.stop.mutate()} disabled={simState === "STOPPED" || controls.stop.isPending}>
            <Square className="h-4 w-4" /> Stop
          </Button>

          <div className="ml-auto flex items-center gap-1.5">
            <Input
              type="number"
              min={1}
              max={1000}
              value={stepCount}
              onChange={(e) => setStepCount(e.target.value)}
              className="w-20 font-mono text-xs"
            />
            <Button
              onClick={() => controls.step.mutate(Math.max(1, Number(stepCount) || 1))}
              disabled={!isPaused || controls.step.isPending}
            >
              <StepForward className="h-4 w-4" /> Step
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-3">
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-slate-400">Speed:</span>
            {SPEED_PRESETS.map((sp) => (
              <Button
                key={sp}
                size="sm"
                variant={Math.abs(state.clock.speed_multiplier - sp) < 0.01 ? "primary" : "secondary"}
                onClick={() => controls.setSpeed.mutate(sp)}
              >
                {sp}x
              </Button>
            ))}
          </div>
          <div className="font-mono text-xs tabular-nums text-slate-300">
            Tick {fmtTick(state.clock.tick)} • {formatSimDuration(state.clock.sim_time_ms)} • Deadlines missed:{" "}
            <span className={state.clock.missed_deadlines_count > 0 ? "text-amber-400" : "text-emerald-400"}>
              {state.clock.missed_deadlines_count}
            </span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
