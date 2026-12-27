import { useEffect, useRef, useState } from "react";
import {
  fetchChatHistory,
  fetchMatchBalls,
  fetchMatches,
  type BallEvent,
  type ChatMessage,
  type MatchInfo,
} from "../lib/api";

export type ConnectionStatus = "LIVE" | "RECONNECTING" | "DISCONNECTED";

interface WsMessage {
  type?: string;
  seq?: number;
  last_seq?: number;
  mode?: string;
  detail?: string;
  [key: string]: unknown;
}

function buildWebSocketUrl(matchId: string, since: number): string {
  const configured = import.meta.env.VITE_WS_BASE_URL as string | undefined;
  if (configured) {
    const base = configured.replace(/\/$/, "");
    return `${base}/ws?matchId=${encodeURIComponent(matchId)}&since=${encodeURIComponent(String(since))}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws?matchId=${encodeURIComponent(matchId)}&since=${encodeURIComponent(String(since))}`;
}

export interface UseMatchSocketResult {
  match: MatchInfo | null;
  balls: BallEvent[];
  chatMessages: ChatMessage[];
  scoredVersion: number;
  status: ConnectionStatus;
  replaying: boolean;
  loading: boolean;
  error: string | null;
  lastSeq: number;
}

export function useMatchSocket(matchId = "demo"): UseMatchSocketResult {
  const [match, setMatch] = useState<MatchInfo | null>(null);
  const [balls, setBalls] = useState<BallEvent[]>([]);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [scoredVersion, setScoredVersion] = useState(0);
  const [status, setStatus] = useState<ConnectionStatus>("RECONNECTING");
  const [replaying, setReplaying] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastSeq, setLastSeq] = useState(0);

  const seenSeqsRef = useRef<Set<number>>(new Set());
  const seenChatIdsRef = useRef<Set<number>>(new Set());
  const lastSeqRef = useRef(0);
  const reconnectAttemptRef = useRef(0);
  const reconnectTimerRef = useRef<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    let activeSocket: WebSocket | null = null;

    seenSeqsRef.current = new Set();
    seenChatIdsRef.current = new Set();
    lastSeqRef.current = 0;
    reconnectAttemptRef.current = 0;
    setBalls([]);
    setChatMessages([]);
    setScoredVersion(0);
    setLastSeq(0);
    setLoading(true);
    setError(null);
    setReplaying(true);
    setStatus("RECONNECTING");

    const refreshMatchMetadata = async () => {
      try {
        const matchesRes = await fetchMatches();
        if (cancelled) return;
        const found = matchesRes.matches.find((m) => m.id === matchId) ?? null;
        if (found) setMatch(found);
      } catch {
        // Keep current match metadata on transient failure
      }
    };

    const appendBalls = (incoming: BallEvent[]) => {
      const fresh: BallEvent[] = [];
      let sawInningsRollover = false;
      for (const ball of incoming) {
        if (typeof ball.seq !== "number") continue;
        if (seenSeqsRef.current.has(ball.seq)) continue;
        seenSeqsRef.current.add(ball.seq);
        fresh.push(ball);
        if (ball.seq > lastSeqRef.current) {
          lastSeqRef.current = ball.seq;
        }
      }
      if (fresh.length === 0) return;

      setBalls((prev) => {
        const lastPrev = prev.length > 0 ? prev[prev.length - 1] : null;
        if (lastPrev && lastPrev.innings === 2 && fresh[0].innings === 1) {
          sawInningsRollover = true;
        }
        const merged = [...prev, ...fresh];
        merged.sort((a, b) => a.seq - b.seq);
        return merged;
      });
      setLastSeq(lastSeqRef.current);

      if (sawInningsRollover) {
        void refreshMatchMetadata();
      }
    };

    const appendChatMessages = (incoming: ChatMessage[]) => {
      const fresh: ChatMessage[] = [];
      for (const msg of incoming) {
        if (typeof msg.id !== "number") continue;
        if (seenChatIdsRef.current.has(msg.id)) continue;
        seenChatIdsRef.current.add(msg.id);
        fresh.push(msg);
      }
      if (fresh.length === 0) return;

      setChatMessages((prev) => {
        const merged = [...prev, ...fresh];
        merged.sort((a, b) => a.id - b.id);
        return merged;
      });
    };

    const connectWs = () => {
      if (cancelled) return;
      setReplaying(true);
      const url = buildWebSocketUrl(matchId, lastSeqRef.current);
      const ws = new WebSocket(url);
      activeSocket = ws;

      ws.onopen = () => {
        if (cancelled) {
          ws.close();
          return;
        }
        reconnectAttemptRef.current = 0;
        setError(null);
        setStatus("LIVE");
      };

      ws.onmessage = (event) => {
        if (cancelled) return;
        try {
          const data = JSON.parse(event.data) as WsMessage;
          if (data.type === "ball" && typeof data.seq === "number") {
            appendBalls([data as unknown as BallEvent]);
          } else if (data.type === "match_reset") {
            const nextCycle = typeof data.cycle === "number" ? data.cycle : undefined;
            const nextStartSeq =
              typeof data.cycle_start_seq === "number" ? data.cycle_start_seq : undefined;
            const nextStatus = typeof data.status === "string" ? data.status : "LIVE";
            setMatch((prev) =>
              prev
                ? {
                    ...prev,
                    status: nextStatus,
                    current_innings: 1,
                    target: null,
                    batting_team: prev.team_a,
                    bowling_team: prev.team_b,
                    metadata: {
                      ...prev.metadata,
                      ...(nextCycle !== undefined ? { cycle: nextCycle } : {}),
                      ...(nextStartSeq !== undefined ? { cycle_start_seq: nextStartSeq } : {}),
                    },
                  }
                : prev,
            );
            void refreshMatchMetadata();
          } else if (
            data.type === "commentary" &&
            typeof data.seq === "number" &&
            typeof data.commentary === "string"
          ) {
            const targetSeq = data.seq;
            const nextCommentary = data.commentary;
            const nextSource =
              typeof data.commentary_source === "string" ? data.commentary_source : "ai";
            setBalls((prev) =>
              prev.map((ball) =>
                ball.seq === targetSeq
                  ? { ...ball, commentary: nextCommentary, commentary_source: nextSource }
                  : ball,
              ),
            );
          } else if (data.type === "chat" && typeof data.id === "number") {
            appendChatMessages([data as unknown as ChatMessage]);
          } else if (data.type === "predictions_scored") {
            setScoredVersion((v) => v + 1);
          } else if (data.type === "sync") {
            setReplaying(false);
            setStatus("LIVE");
          } else if (data.type === "error") {
            setError(typeof data.detail === "string" ? data.detail : "Stream error");
          }
        } catch {
          // Ignore malformed frames
        }
      };

      ws.onerror = () => {
        if (cancelled) return;
        setStatus("RECONNECTING");
      };

      ws.onclose = () => {
        if (cancelled) return;
        setStatus("RECONNECTING");
        const attempt = reconnectAttemptRef.current;
        const delayMs = Math.min(1000 * 2 ** attempt, 10_000);
        reconnectAttemptRef.current = attempt + 1;
        reconnectTimerRef.current = window.setTimeout(() => {
          connectWs();
        }, delayMs);
      };
    };

    const hydrateAndConnect = async () => {
      try {
        const [matchesRes, ballsRes, chatRes] = await Promise.all([
          fetchMatches(),
          fetchMatchBalls(matchId, 0),
          fetchChatHistory(matchId, 50).catch(() => ({ messages: [] })),
        ]);
        if (cancelled) return;
        const found = matchesRes.matches.find((m) => m.id === matchId) ?? null;
        setMatch(found);
        appendBalls(ballsRes.balls);
        appendChatMessages(chatRes.messages);
        setLoading(false);
        setError(found ? null : `Match '${matchId}' was not found on the server.`);
      } catch {
        if (cancelled) return;
        setLoading(false);
        setStatus("DISCONNECTED");
        setError("Unable to reach the backend API. Retrying via WebSocket...");
      } finally {
        if (!cancelled) {
          connectWs();
        }
      }
    };

    void hydrateAndConnect();

    return () => {
      cancelled = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      if (activeSocket) {
        activeSocket.close();
      }
    };
  }, [matchId]);

  return {
    match,
    balls,
    chatMessages,
    scoredVersion,
    status,
    replaying,
    loading,
    error,
    lastSeq,
  };
}
