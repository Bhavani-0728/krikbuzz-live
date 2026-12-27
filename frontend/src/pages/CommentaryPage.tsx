import { useMemo } from "react";
import { ListOrdered, Wifi, WifiOff } from "lucide-react";
import {
  Badge,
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

export function CommentaryPage() {
  const { match, balls, status, replaying, loading, error, lastSeq } = useMatchSocket("demo");
  const score = useMemo(() => deriveLiveScore(match, balls), [match, balls]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
            Ball-by-Ball
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Over-Grouped Delivery Feed
          </h1>
          <p className="mt-1 text-sm text-ink-muted tabular-nums">
            {score.battingTeam} {score.totalRuns}/{score.wickets} ({score.overs} ov) · Last seq #
            {lastSeq}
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
          {replaying && status === "LIVE" ? "Syncing" : status}
        </Badge>
      </div>

      {error ? <ErrorState title="Connection notice" description={error} /> : null}

      {loading ? (
        <Card className="p-5 space-y-3">
          <Skeleton className="h-6 w-36" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </Card>
      ) : score.allOversDesc.length === 0 ? (
        <Card>
          <CardContent className="p-0">
            <EmptyState
              icon={<ListOrdered className="h-5 w-5" aria-hidden="true" />}
              title="No deliveries yet"
              description="Deliveries streamed from the backend will be grouped by over in real time here."
            />
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {score.allOversDesc.map((over) => (
            <Card key={`${over.innings}-${over.overNumber}`}>
              <CardHeader className="border-border-subtle">
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle className="tabular-nums">
                    Innings {over.innings} · Over {over.overNumber + 1}
                  </CardTitle>
                  {over.isMaiden ? <Badge variant="green">Maiden</Badge> : null}
                </div>
                <span className="text-xs font-medium text-ink-muted tabular-nums">
                  {over.runs} runs · {over.wickets} wkt · {over.legalBalls} legal balls
                </span>
              </CardHeader>
              <CardContent className="p-0">
                <ul className="divide-y divide-border-subtle">
                  {[...over.balls].reverse().map((ball) => (
                    <li
                      key={ball.seq}
                      className="flex items-start gap-3 px-5 py-3 text-sm"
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
                                : !ball.is_legal ||
                                    ball.extra_type === "bye" ||
                                    ball.extra_type === "leg_bye"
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
                          ) : (
                            <Badge variant="neutral">Auto</Badge>
                          )}
                        </div>
                        <p className="mt-1 text-[11px] text-ink-muted tabular-nums">
                          {ball.bowler} to {ball.batter}
                          {ball.extra_type ? ` · ${ball.extra_type.replace("_", " ")}` : ""} · seq #
                          {ball.seq}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
