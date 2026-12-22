import { getWsEventsUrl } from "@/app/config";
import type { ConnectionStatus } from "@/types";

export interface WSClientCallbacks {
  onStatusChange: (status: ConnectionStatus) => void;
  onMessage: (data: Record<string, unknown>) => void;
  onReconnected?: () => void;
}

export class ResilientWebSocketClient {
  private ws: WebSocket | null = null;
  private attempt = 0;
  private closedByUser = false;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private hasConnectedOnce = false;
  private tokenGetter: () => string;
  private callbacks: WSClientCallbacks;

  constructor(tokenGetter: () => string, callbacks: WSClientCallbacks) {
    this.tokenGetter = tokenGetter;
    this.callbacks = callbacks;
  }

  connect(): void {
    this.closedByUser = false;
    this.callbacks.onStatusChange(this.hasConnectedOnce ? "RECONNECTING" : "CONNECTING");
    const url = getWsEventsUrl(this.tokenGetter());
    try {
      this.ws = new WebSocket(url);
    } catch {
      this.scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      const wasReconnect = this.hasConnectedOnce;
      this.hasConnectedOnce = true;
      this.attempt = 0;
      this.callbacks.onStatusChange("CONNECTED");
      this.startHeartbeat();
      if (wasReconnect && this.callbacks.onReconnected) {
        this.callbacks.onReconnected();
      }
    };

    this.ws.onmessage = (evt) => {
      try {
        const parsed = JSON.parse(evt.data);
        if (parsed && typeof parsed === "object") {
          this.callbacks.onMessage(parsed);
        }
      } catch {
        // Ignore malformed frame
      }
    };

    this.ws.onclose = () => {
      this.stopHeartbeat();
      if (!this.closedByUser) {
        this.callbacks.onStatusChange("RECONNECTING");
        this.scheduleReconnect();
      } else {
        this.callbacks.onStatusChange("DISCONNECTED");
      }
    };

    this.ws.onerror = () => {
      // onclose will handle backoff reconnect
    };
  }

  send(payload: Record<string, unknown>): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload));
    }
  }

  disconnect(): void {
    this.closedByUser = true;
    this.stopHeartbeat();
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      this.send({ type: "ping", ts: Date.now() });
    }, 15000);
  }

  private stopHeartbeat(): void {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  private scheduleReconnect(): void {
    const baseMs = Math.min(15000, 500 * Math.pow(2, this.attempt));
    const jitter = Math.floor(Math.random() * 250);
    this.attempt += 1;
    this.reconnectTimer = setTimeout(() => {
      if (!this.closedByUser) this.connect();
    }, baseMs + jitter);
  }
}
