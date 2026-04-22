// CLEAN-ROOM IMPLEMENTATION
// Pattern reference: Step 4B-2 - WebSocket client hook with auto-reconnect
// Author: TopStep AI Trader project - Date: 2026-04-22

/**
 * useWebSocket — React hook for connecting to the TopStep WS channels.
 *
 * Features:
 * - JWT auth via query string (from Zustand auth store)
 * - Exponential backoff reconnect (1s → 2s → 4s → 8s → 16s → 30s cap)
 * - Ping/pong keepalive (responds to server pings)
 * - Typed message handler
 * - Clean disconnect on unmount
 *
 * Usage:
 *   const { status, lastMessage } = useWebSocket('/ws/orders');
 *   const { status, lastMessage } = useWebSocket('/ws/market/ES');
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { useAuthStore } from '@/stores/auth-store';

export type WsStatus = 'connecting' | 'connected' | 'disconnected' | 'auth_failed';

export interface WsMessage {
  type: string;
  [key: string]: unknown;
}

interface UseWebSocketOptions {
  /** Whether to auto-connect on mount. Default true. */
  enabled?: boolean;
  /** Called on every incoming message (except pings). */
  onMessage?: (msg: WsMessage) => void;
  /** Called when connection status changes. */
  onStatusChange?: (status: WsStatus) => void;
}

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL ?? 'ws://localhost:8000';
const MAX_BACKOFF_MS = 30_000;
const INITIAL_BACKOFF_MS = 1_000;

export function useWebSocket(
  path: string,
  options: UseWebSocketOptions = {},
) {
  const { enabled = true, onMessage, onStatusChange } = options;
  const [status, setStatus] = useState<WsStatus>('disconnected');
  const [lastMessage, setLastMessage] = useState<WsMessage | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const backoffRef = useRef(INITIAL_BACKOFF_MS);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);
  const onMessageRef = useRef(onMessage);
  const onStatusChangeRef = useRef(onStatusChange);

  // Keep callback refs current without re-triggering effect
  onMessageRef.current = onMessage;
  onStatusChangeRef.current = onStatusChange;

  const updateStatus = useCallback((s: WsStatus) => {
    if (!mountedRef.current) return;
    setStatus(s);
    onStatusChangeRef.current?.(s);
  }, []);

  const connect = useCallback(() => {
    if (!mountedRef.current) return;
    const token = useAuthStore.getState().accessToken;
    if (!token) {
      updateStatus('auth_failed');
      return;
    }

    updateStatus('connecting');
    const url = `${WS_BASE}${path}?token=${encodeURIComponent(token)}`;
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      if (!mountedRef.current) { ws.close(); return; }
      backoffRef.current = INITIAL_BACKOFF_MS;
      updateStatus('connected');
    };

    ws.onmessage = (event) => {
      if (!mountedRef.current) return;
      try {
        const msg = JSON.parse(event.data) as WsMessage;

        // Respond to server pings
        if (msg.type === 'ping') {
          ws.send(JSON.stringify({ type: 'pong' }));
          return;
        }

        // Auth error — don't reconnect
        if (msg.type === 'auth_error') {
          updateStatus('auth_failed');
          return;
        }

        setLastMessage(msg);
        onMessageRef.current?.(msg);
      } catch {
        // Non-JSON message — ignore
      }
    };

    ws.onclose = (event) => {
      if (!mountedRef.current) return;
      wsRef.current = null;

      // Auth failure codes — don't reconnect
      if (event.code >= 4001 && event.code <= 4003) {
        updateStatus('auth_failed');
        return;
      }

      updateStatus('disconnected');

      // Schedule reconnect with exponential backoff
      const delay = backoffRef.current;
      backoffRef.current = Math.min(delay * 2, MAX_BACKOFF_MS);
      reconnectTimerRef.current = setTimeout(() => {
        if (mountedRef.current) connect();
      }, delay);
    };

    ws.onerror = () => {
      // onclose will fire after this — reconnect logic lives there
    };
  }, [path, updateStatus]);

  useEffect(() => {
    mountedRef.current = true;

    if (enabled) {
      connect();
    }

    return () => {
      mountedRef.current = false;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close(1000);
        wsRef.current = null;
      }
    };
  }, [enabled, connect]);

  const send = useCallback((data: WsMessage) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(data));
    }
  }, []);

  return { status, lastMessage, send };
}
