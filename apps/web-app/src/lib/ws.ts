import type { WsViewCommand } from '@planetarium/shared-types';

export function connectSkySocket(
  onCommand: (cmd: WsViewCommand) => void,
  onStatus: (connected: boolean) => void
): () => void {
  let ws: WebSocket | null = null;
  let closedByUser = false;
  let retryTimer: number | null = null;

  const connect = () => {
    if (closedByUser) return;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const url = `${proto}//${window.location.host}/ws`;
    ws = new WebSocket(url);

    ws.onopen = () => onStatus(true);
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg && msg.type === 'set_view') {
          onCommand(msg as WsViewCommand);
        }
      } catch {
        // ignore malformed packets
      }
    };
    ws.onclose = () => {
      onStatus(false);
      if (!closedByUser) {
        retryTimer = window.setTimeout(connect, 2500);
      }
    };
    ws.onerror = () => {
      ws?.close();
    };
  };

  connect();

  return () => {
    closedByUser = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    ws?.close();
  };
}
