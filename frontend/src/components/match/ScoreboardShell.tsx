import { Badge, Card, LiveIndicator } from "../ui";

/**
 * Day 1 Scoreboard layout foundation.
 *
 * Intentionally displays awaiting-feed placeholders ("—") rather than
 * fabricated live scores, matching the product integrity rule that the
 * database delivery stream is the only source of truth.
 */
export function ScoreboardShell() {
  return (
    <Card tone="dark" className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-5 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <LiveIndicator tone="dark" label="Awaiting Feed" active={false} />
          <Badge variant="lime">Match ID: demo</Badge>
          <span className="text-xs font-medium text-amber-highlight">
            Simulated Demo Match
          </span>
        </div>
        <span className="text-xs text-white/65 tabular-nums">Phase 3 Engine Pending</span>
      </div>

      <div className="grid gap-6 p-5 sm:grid-cols-[1fr_auto] sm:items-end">
        <div className="space-y-4">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-white/60">
              Innings 1 — Not Started
            </p>
            <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
              <span className="text-lg font-semibold tracking-tight text-white">
                Batting Team TBD
              </span>
              <span className="text-white/45 text-sm">vs</span>
              <span className="text-base font-medium text-white/80">Bowling Team TBD</span>
            </div>
          </div>

          <div className="flex flex-wrap items-baseline gap-x-5 gap-y-2">
            <p className="text-4xl font-extrabold tracking-tight tabular-nums text-white sm:text-5xl">
              —/—
            </p>
            <p className="text-lg font-medium tabular-nums text-white/75">(—.— ov)</p>
          </div>
        </div>

        <dl className="grid grid-cols-3 gap-4 border-t border-white/10 pt-4 sm:border-t-0 sm:border-l sm:pt-0 sm:pl-6">
          <div>
            <dt className="text-[11px] font-medium uppercase tracking-wider text-white/55">
              CRR
            </dt>
            <dd className="mt-1 text-base font-semibold tabular-nums text-white">—</dd>
          </div>
          <div>
            <dt className="text-[11px] font-medium uppercase tracking-wider text-white/55">
              Target
            </dt>
            <dd className="mt-1 text-base font-semibold tabular-nums text-white">—</dd>
          </div>
          <div>
            <dt className="text-[11px] font-medium uppercase tracking-wider text-white/55">
              RRR
            </dt>
            <dd className="mt-1 text-base font-semibold tabular-nums text-white">—</dd>
          </div>
        </dl>
      </div>

      <div className="grid gap-4 border-t border-white/10 bg-surface-dark-muted/70 px-5 py-3.5 sm:grid-cols-2">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="text-white/60">Batter on Strike</span>
          <span className="font-medium text-white/90">Awaiting delivery data</span>
        </div>
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="text-white/60">Current Bowler</span>
          <span className="font-medium text-white/90">Awaiting delivery data</span>
        </div>
      </div>
    </Card>
  );
}
