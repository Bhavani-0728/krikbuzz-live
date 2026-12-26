import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Trophy } from "lucide-react";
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
import { fetchLeaderboard } from "../lib/api";

export function LeaderboardPage() {
  const { scoredVersion } = useMatchSocket("demo");

  const leaderboardQuery = useQuery({
    queryKey: ["leaderboard", "demo", scoredVersion],
    queryFn: () => fetchLeaderboard("demo"),
    refetchInterval: 30_000,
  });

  const entries = leaderboardQuery.data?.leaderboard ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
            Leaderboard
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Live Prediction Standings
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Ranked strictly from persisted predictions. Tie-break: exact hits, scored count, name.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => void leaderboardQuery.refetch()}
          disabled={leaderboardQuery.isFetching}
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${leaderboardQuery.isFetching ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          Refresh
        </Button>
      </div>

      <Card>
        <CardHeader className="border-border-subtle">
          <CardTitle>Standings — Match demo</CardTitle>
          <Badge variant="neutral">{entries.length} players</Badge>
        </CardHeader>
        <CardContent className="p-0">
          {leaderboardQuery.isLoading ? (
            <div className="p-5 space-y-3">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : leaderboardQuery.isError ? (
            <div className="p-5">
              <ErrorState
                title="Unable to load leaderboard"
                description="Check that the backend API is running and try again."
                onRetry={() => void leaderboardQuery.refetch()}
              />
            </div>
          ) : entries.length === 0 ? (
            <EmptyState
              icon={<Trophy className="h-5 w-5" aria-hidden="true" />}
              title="No predictions submitted yet"
              description="Standings will appear here automatically as fans predict overs and overs are scored."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border-subtle bg-canvas/70 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  <tr>
                    <th className="px-5 py-3">Rank</th>
                    <th className="px-5 py-3">Fan</th>
                    <th className="px-5 py-3 text-right">Points</th>
                    <th className="px-5 py-3 text-right">Exact</th>
                    <th className="px-5 py-3 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle">
                  {entries.map((entry) => (
                    <tr key={entry.user_id} className="hover:bg-canvas/40">
                      <td className="px-5 py-3.5 font-semibold tabular-nums text-ink">
                        #{entry.rank}
                      </td>
                      <td className="px-5 py-3.5 font-medium text-ink">{entry.name}</td>
                      <td className="px-5 py-3.5 text-right font-bold tabular-nums text-pitch">
                        {entry.total_points}
                      </td>
                      <td className="px-5 py-3.5 text-right tabular-nums text-ink-muted">
                        {entry.correct_predictions}
                      </td>
                      <td className="px-5 py-3.5 text-right tabular-nums text-ink-muted">
                        {entry.total_predictions}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
