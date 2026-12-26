import type { BallEvent } from "../../lib/api";
import type { ConnectionStatus } from "../../hooks/useMatchSocket";
import type { DerivedScore } from "../../lib/scoring";
import { shortBallLabel } from "../../lib/scoring";
import { cn } from "../../lib/cn";
import { Badge, Card, LiveIndicator } from "../ui";

export interface ScoreboardShellProps {
  matchId: string;
  matchStatus: string;
  isSimulated: boolean;
  connectionStatus: ConnectionStatus;
  replaying: boolean;
  score: DerivedScore;
  lastSeq: number;
}

function ballChipClasses(ball: BallEvent): string {
  if (ball.is_wicket) {
    return "bg-[#B42318] text-white border-[#912018]";
  }
  if (ball.runs === 6 && !ball.extra_type) {
    return "bg-lime-accent text-surface-dark border-lime-accent font-bold";
  }
  if (ball.runs === 4 && !ball.extra_type) {
    return "bg-pitch text-white border-pitch font-bold";
  }
  if (!ball.is_legal || ball.extra_type === "bye" || ball.extra_type === "leg_bye") {
    return "bg-amber-highlight/20 text-amber-highlight border-amber-highlight/40";
  }
  if (ball.total_runs === 0) {
    return "bg-white/5 text-white/65 border-white/15";
  }
  return "bg-white/10 text-white border-white/20";
}

export function ScoreboardShell({
  matchId,
  matchStatus,
  isSimulated,
  connectionStatus,
  replaying,
  score,
  lastSeq,
}: ScoreboardShellProps) {
  const isLive = connectionStatus === "LIVE";
  const indicatorLabel =
    connectionStatus === "LIVE"
      ? replaying
        ? "Syncing"
        : "LIVE"
      : connectionStatus;

  const latestOver = score.recentOvers[0] ?? null;

  return (
    <Card tone="dark" className="overflow-hidden">
      {/* Top Status Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-5 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <LiveIndicator tone="dark" label={indicatorLabel} active={isLive} />
          <Badge variant="lime">Match: {matchId}</Badge>
          {isSimulated ? (
            <span className="text-xs font-medium text-amber-highlight">
              Simulated Demo Match
            </span>
          ) : null}
        </div>
        <div className="flex items-center gap-3 text-xs text-white/65 tabular-nums">
          <span>{matchStatus}</span>
          <span>seq #{lastSeq}</span>
        </div>
      </div>

      {/* Main Score Block */}
      <div className="grid gap-6 p-5 sm:grid-cols-[1fr_auto] sm:items-end">
        <div className="space-y-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-white/60">
              Innings {score.currentInnings}
              {score.innings1Summary ? ` · 1st Inn: ${score.innings1Summary}` : ""}
            </p>
            <div className="mt-1.5 flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="text-lg font-semibold tracking-tight text-white">
                {score.battingTeam}
              </span>
              <span className="text-white/45 text-sm">vs</span>
              <span className="text-base font-medium text-white/75">{score.bowlingTeam}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <p className="text-4xl font-extrabold tracking-tight tabular-nums text-white sm:text-5xl">
              {score.totalRuns}/{score.wickets}
            </p>
            <p className="text-lg font-medium tabular-nums text-white/75">({score.overs} ov)</p>
          </div>
        </div>

        <dl className="grid grid-cols-3 gap-4 border-t border-white/10 pt-4 sm:border-t-0 sm:border-l sm:pt-0 sm:pl-6">
          <div>
            <dt className="text-[11px] font-medium uppercase tracking-wider text-white/55">
              CRR
            </dt>
            <dd className="mt-1 text-base font-semibold tabular-nums text-white">
              {score.runRate}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-medium uppercase tracking-wider text-white/55">
              Target
            </dt>
            <dd className="mt-1 text-base font-semibold tabular-nums text-white">
              {score.target ?? "—"}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-medium uppercase tracking-wider text-white/55">
              RRR
            </dt>
            <dd className="mt-1 text-base font-semibold tabular-nums text-white">
              {score.requiredRunRate ?? "—"}
            </dd>
          </div>
        </dl>
      </div>

      {/* Current Over Strip */}
      {latestOver ? (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/10 px-5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-white/55">
              Over {latestOver.overNumber + 1}
            </span>
            <div className="flex flex-wrap items-center gap-1.5">
              {latestOver.balls.map((ball) => (
                <span
                  key={ball.seq}
                  className={cn(
                    "inline-flex min-w-7 h-7 items-center justify-center rounded-sm border px-1.5 text-xs tabular-nums",
                    ballChipClasses(ball),
                  )}
                >
                  {shortBallLabel(ball)}
                </span>
              ))}
            </div>
          </div>
          <span className="text-xs font-medium text-white/70 tabular-nums">
            {latestOver.runs} runs · {latestOver.wickets} wkt
          </span>
        </div>
      ) : null}

      {/* Batter & Bowler Footer */}
      <div className="grid gap-3 border-t border-white/10 bg-surface-dark-muted/70 px-5 py-3 sm:grid-cols-2">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="text-white/60">Batter</span>
          <span className="font-medium text-white/95 truncate">
            {score.currentBatter ?? "Awaiting delivery"}
          </span>
        </div>
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="text-white/60">Bowler</span>
          <span className="font-medium text-white/95 truncate">
            {score.currentBowler ?? "Awaiting delivery"}
          </span>
        </div>
      </div>
    </Card>
  );
}
