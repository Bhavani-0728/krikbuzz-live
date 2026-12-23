import { ListOrdered, Radio, Sparkles, Target } from "lucide-react";
import { ScoreboardShell } from "../components/match/ScoreboardShell";
import { SystemStatusCard } from "../components/match/SystemStatusCard";
import {
  Badge,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
} from "../components/ui";

const ROADMAP_PHASES = [
  { label: "Foundation & UI Shell", phase: "Day 1", status: "Active" },
  { label: "Auth, Models & Migrations", phase: "Phase 2", status: "Pending" },
  { label: "Simulator & WebSocket Replay", phase: "Phase 3", status: "Pending" },
  { label: "Predictions, Leaderboard & Chat", phase: "Phase 5", status: "Pending" },
  { label: "AI Commentary & Ask the Match", phase: "Phase 6", status: "Pending" },
];

export function MatchCentrePage() {
  return (
    <div className="space-y-6">
      {/* Page Heading */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
            Match Centre
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Simulated Demo Match
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Match data is the single source of truth. No simulated scores are fabricated before the
            live engine runs.
          </p>
        </div>
        <Badge variant="amber">Foundation Build</Badge>
      </div>

      {/* Main Content + Supporting Panel */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-6 min-w-0">
          <ScoreboardShell />

          {/* Recent Overs Bar */}
          <Card>
            <CardHeader className="border-border-subtle">
              <div>
                <CardTitle>Recent Overs</CardTitle>
                <p className="mt-0.5 text-xs text-ink-muted">
                  Over-by-over summary derived from persisted deliveries
                </p>
              </div>
              <Badge variant="neutral">0 overs recorded</Badge>
            </CardHeader>
            <CardContent className="p-0">
              <EmptyState
                icon={<ListOrdered className="h-5 w-5" aria-hidden="true" />}
                title="No deliveries persisted yet"
                description="Once the always-live demo simulator and ball persistence layer are implemented, every over and delivery event will appear here in ascending sequence order."
              />
            </CardContent>
          </Card>

          {/* Compact Feature Readiness Row */}
          <div className="grid gap-4 sm:grid-cols-2">
            <Card>
              <CardContent className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border-subtle bg-canvas text-ink-muted">
                  <Target className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <h2 className="text-sm font-semibold text-ink">Over Predictions</h2>
                  <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                    Buckets (0-5, 6-10, 11+) with server-enforced locking and transaction-safe
                    scoring scheduled for Phase 5.
                  </p>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border-subtle bg-canvas text-ink-muted">
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <h2 className="text-sm font-semibold text-ink">Grounded AI Layer</h2>
                  <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                    Asynchronous ball commentary and database-backed Ask the Match scheduled for
                    Phase 6.
                  </p>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>

        {/* Supporting Panel */}
        <aside className="space-y-6">
          <SystemStatusCard />

          <Card>
            <CardHeader className="border-border-subtle">
              <div>
                <CardTitle>Stream Readiness</CardTitle>
                <p className="mt-0.5 text-xs text-ink-muted">WebSocket contract target</p>
              </div>
              <Radio className="h-4 w-4 text-ink-muted" aria-hidden="true" />
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              <div className="rounded-md border border-border-subtle bg-canvas px-3 py-2 font-mono text-[11px] text-ink">
                /ws?matchId=demo&amp;since=0
              </div>
              <p className="leading-relaxed text-ink-muted">
                Sequence-ordered replay and race-safe subscription handoff are planned for Phase 3.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="border-border-subtle">
              <CardTitle>Build Roadmap</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {ROADMAP_PHASES.map((item) => (
                <div
                  key={item.phase}
                  className="flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-ink truncate">{item.label}</p>
                    <p className="text-[11px] text-ink-muted">{item.phase}</p>
                  </div>
                  <Badge variant={item.status === "Active" ? "green" : "neutral"}>
                    {item.status}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
