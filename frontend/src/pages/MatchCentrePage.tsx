import { useMemo } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ListOrdered, Radio, Wifi, WifiOff } from "lucide-react";
import { ScoreboardShell } from "../components/match/ScoreboardShell";
import { SystemStatusCard } from "../components/match/SystemStatusCard";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Skeleton,
} from "../components/ui";
import { useMatchSocket } from "../hooks/useMatchSocket";
import { cn } from "../lib/cn";
import { deriveLiveScore, shortBallLabel } from "../lib/scoring";

export function MatchCentrePage() {
  const { match, balls, status, replaying, loading, error, lastSeq } = useMatchSocket("demo");
  const score = useMemo(() => deriveLiveScore(match, balls), [match, balls]);
  const recentCommentary = score.cycleBallsDesc.slice(0, 12);

  return (
    <div className="space-y-6">
      {/* Page Heading */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
            Match Centre
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            {match?.title ?? "Simulated Demo Match"}
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Every run, wicket, and over is calculated strictly from persisted delivery events.
          </p>
        </div>
        <Badge
          variant={
            status === "LIVE" ? "green" : status === "RECONNECTING" ? "amber" : "neutral"
          }
        >
          {status === "LIVE" ? (
            <Wifi className="h-3 w-3" aria-hidden="true" />
          ) : (
            <WifiOff className="h-3 w-3" aria-hidden="true" />
          )}
          {replaying && status === "LIVE" ? "Replaying missed balls" : status}
        </Badge>
      </div>

      {error ? (
        <ErrorState title="Connection notice" description={error} />
      ) : null}

      {/* Main Content + Supporting Panel */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-6 min-w-0">
          {loading ? (
            <Card tone="dark" className="p-6 space-y-4">
              <Skeleton className="h-5 w-40 bg-white/10" />
              <Skeleton className="h-12 w-56 bg-white/10" />
              <Skeleton className="h-4 w-72 bg-white/10" />
            </Card>
          ) : (
            <ScoreboardShell
              matchId={match?.id ?? "demo"}
              matchStatus={match?.status ?? "UPCOMING"}
              isSimulated={match?.is_simulated ?? true}
              connectionStatus={status}
              replaying={replaying}
              score={score}
              lastSeq={lastSeq}
            />
          )}

          {/* Live Ball-by-Ball Commentary */}
          <Card>
            <CardHeader className="border-border-subtle">
              <div>
                <CardTitle>Live Ball-by-Ball</CardTitle>
                <p className="mt-0.5 text-xs text-ink-muted">
                  Latest persisted deliveries in reverse chronological order
                </p>
              </div>
              <Link to="/commentary">
                <Button variant="ghost" size="sm">
                  Full Feed
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </Link>
            </CardHeader>

            <CardContent className="p-0">
              {loading ? (
                <div className="p-5 space-y-3">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ) : recentCommentary.length === 0 ? (
                <EmptyState
                  icon={<ListOrdered className="h-5 w-5" aria-hidden="true" />}
                  title="Waiting for the first delivery"
                  description="As soon as the demo simulator persists a ball, it will appear here in real time via WebSocket."
                />
              ) : (
                <ul className="divide-y divide-border-subtle">
                  {recentCommentary.map((ball) => (
                    <li
                      key={ball.seq}
                      className="flex items-start gap-3 px-5 py-3.5 text-sm"
                    >
                      <span className="mt-0.5 w-10 shrink-0 text-xs font-semibold tabular-nums text-ink-muted">
                        {ball.over_number}.{ball.ball_number}
                      </span>
                      <span
                        className={cn(
                          "mt-0.5 inline-flex min-w-8 h-6 shrink-0 items-center justify-center rounded-sm border px-1.5 text-[11px] font-semibold tabular-nums",
                          ball.is_wicket
                            ? "bg-[#B42318] text-white border-[#912018]"
                            : ball.runs === 6 && !ball.extra_type
                              ? "bg-lime-accent text-surface-dark border-lime-accent"
                              : ball.runs === 4 && !ball.extra_type
                                ? "bg-pitch text-white border-pitch"
                                : !ball.is_legal
                                  ? "bg-amber-highlight/15 text-[#8A5A17] border-amber-highlight/40"
                                  : "bg-canvas text-ink border-border-subtle",
                        )}
                      >
                        {shortBallLabel(ball)}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-sm text-ink leading-snug">
                            {ball.commentary ??
                              `${ball.bowler} to ${ball.batter}, ${ball.total_runs} run(s).`}
                          </p>
                          {ball.commentary_source === "ai" ? (
                            <Badge variant="green">AI</Badge>
                          ) : null}
                        </div>
                        <p className="mt-1 text-[11px] text-ink-muted tabular-nums">
                          Inn {ball.innings} · {ball.bowler} to {ball.batter} · seq #{ball.seq}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Supporting Panel */}
        <aside className="space-y-6">
          <SystemStatusCard />

          {/* Recent Overs Summary */}
          <Card>
            <CardHeader className="border-border-subtle">
              <div>
                <CardTitle>Recent Overs</CardTitle>
                <p className="mt-0.5 text-xs text-ink-muted">Last 5 active overs</p>
              </div>
              <Badge variant="neutral">Extras: {score.extras}</Badge>
            </CardHeader>
            <CardContent>
              {score.recentOvers.length === 0 ? (
                <p className="text-xs text-ink-muted">No completed or active overs yet.</p>
              ) : (
                <ul className="space-y-3">
                  {score.recentOvers.map((over) => (
                    <li
                      key={`${over.innings}-${over.overNumber}`}
                      className="rounded-md border border-border-subtle bg-canvas/70 px-3 py-2.5"
                    >
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="font-semibold text-ink tabular-nums">
                          Over {over.overNumber + 1}
                          {over.isMaiden ? " · Maiden" : ""}
                        </span>
                        <span className="font-medium text-ink-muted tabular-nums">
                          {over.runs} runs · {over.wickets} wkt
                        </span>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {over.balls.map((ball) => (
                          <span
                            key={ball.seq}
                            className="inline-flex min-w-6 h-5 items-center justify-center rounded-sm border border-border-subtle bg-card px-1 text-[10px] font-semibold tabular-nums text-ink"
                          >
                            {shortBallLabel(ball)}
                          </span>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="border-border-subtle">
              <div>
                <CardTitle>Live Stream</CardTitle>
                <p className="mt-0.5 text-xs text-ink-muted">WebSocket replay channel</p>
              </div>
              <Radio className="h-4 w-4 text-pitch" aria-hidden="true" />
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              <div className="rounded-md border border-border-subtle bg-canvas px-3 py-2 font-mono text-[11px] text-ink break-all">
                /ws?matchId=demo&amp;since={lastSeq}
              </div>
              <p className="leading-relaxed text-ink-muted">
                On reconnect, all missed deliveries with <code>seq &gt; {lastSeq}</code> replay in
                ascending order before resuming live events.
              </p>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
