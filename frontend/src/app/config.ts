export const API_BASE_URL = "/api/v1";
export const DEFAULT_POLL_INTERVAL_MS = 500;
export const MAX_TELEMETRY_POINTS = 600;
export const LAN_AUTH_TOKEN_STORAGE_KEY = "veyra_forge_lan_token";

export function getWsEventsUrl(token?: string | null): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const base = `${proto}//${window.location.host}/ws/events`;
  if (token) {
    return `${base}?token=${encodeURIComponent(token)}`;
  }
  return base;
}
