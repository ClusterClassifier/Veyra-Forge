export function wattsToKw(watts: number): number {
  return watts / 1000;
}

export function formatSimDuration(simTimeMs: number): string {
  const totalSec = Math.floor(simTimeMs / 1000);
  const ms = simTimeMs % 1000;
  const hrs = Math.floor(totalSec / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  const pad = (n: number, len = 2) => String(n).padStart(len, "0");
  return `${pad(hrs)}:${pad(mins)}:${pad(secs)}.${pad(ms, 3)}`;
}
