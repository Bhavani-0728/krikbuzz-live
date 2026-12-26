import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Lock, Target } from "lucide-react";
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
import { useAuth } from "../hooks/useAuth";
import { useMatchSocket } from "../hooks/useMatchSocket";
import {
  ApiError,
  fetchMyPredictions,
  submitPrediction,
  type PredictionBucket,
  type PredictionRecord,
} from "../lib/api";
import { cn } from "../lib/cn";
import { deriveLiveScore } from "../lib/scoring";

const BUCKETS: PredictionBucket[] = ["0-5", "6-10", "11+"];

export function PredictionsPage() {
  const { user, token } = useAuth();
  const { match, balls, scoredVersion, loading } = useMatchSocket("demo");
  const score = useMemo(() => deriveLiveScore(match, balls), [match, balls]);

  const totalOvers = match?.total_overs ?? 20;
  // Next over that hasn't started yet (1-based)
  const currentOver1Based = Math.floor(score.legalBalls / 6) + 1;
  const activeOverStarted = score.legalBalls % 6 > 0 || balls.some(
    (b) => b.innings === score.currentInnings && b.over_number === currentOver1Based - 1,
  );
  const nextOpenOver = Math.min(
    totalOvers,
    activeOverStarted ? currentOver1Based + 1 : currentOver1Based,
  );

  const [selectedBucket, setSelectedBucket] = useState<PredictionBucket>("6-10");
  const [predictions, setPredictions] = useState<PredictionRecord[]>([]);
  const [predsLoading, setPredsLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setPredictions([]);
      return;
    }
    let cancelled = false;
    setPredsLoading(true);
    fetchMyPredictions("demo", token)
      .then((res) => {
        if (!cancelled) setPredictions(res.predictions);
      })
      .catch(() => {
        if (!cancelled) setPredictions([]);
      })
      .finally(() => {
        if (!cancelled) setPredsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, scoredVersion]);

  const currentCycle =
    typeof match?.metadata?.cycle === "number" ? match.metadata.cycle : 1;

  const existingForNextOver = predictions.find(
    (p) =>
      p.cycle === currentCycle &&
      p.innings === score.currentInnings &&
      p.over === nextOpenOver,
  );

  const isLocked =
    match?.status === "COMPLETED" ||
    (nextOpenOver === currentOver1Based && activeOverStarted) ||
    Boolean(existingForNextOver);

  const handleSubmit = async () => {
    if (!token) return;
    setSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(null);
    try {
      const created = await submitPrediction(
        "demo",
        {
          innings: score.currentInnings,
          over: nextOpenOver,
          bucket: selectedBucket,
        },
        token,
      );
      setPredictions((prev) => [created, ...prev]);
      setSubmitSuccess(
        `Prediction saved for Innings ${created.innings}, Over ${created.over} (${created.bucket} runs).`,
      );
    } catch (err) {
      setSubmitError(
        err instanceof ApiError ? err.message : "Could not submit prediction.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-pitch">
            Match Predictions
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Predict the Next Over
          </h1>
          <p className="mt-1 text-sm text-ink-muted tabular-nums">
            Innings {score.currentInnings} · Current Score {score.totalRuns}/{score.wickets} (
            {score.overs} ov)
          </p>
        </div>
        <Badge variant={isLocked ? "amber" : "green"}>
          {isLocked ? "Locked" : `Open · Over ${nextOpenOver}`}
        </Badge>
      </div>

      {/* Prediction Form Card */}
      <Card>
        <CardHeader className="border-border-subtle">
          <div>
            <CardTitle>
              Innings {score.currentInnings} · Over {nextOpenOver} Runs
            </CardTitle>
            <p className="mt-0.5 text-xs text-ink-muted">
              10 pts exact bucket · 3 pts adjacent · 0 pts otherwise
            </p>
          </div>
          {isLocked ? (
            <Lock className="h-4 w-4 text-amber-highlight" aria-hidden="true" />
          ) : (
            <Target className="h-4 w-4 text-pitch" aria-hidden="true" />
          )}
        </CardHeader>

        <CardContent className="space-y-4">
          {!user ? (
            <EmptyState
              icon={<Target className="h-5 w-5" aria-hidden="true" />}
              title="Sign in as a fan to predict"
              description="Predictions are saved to your account and scored automatically when the over completes."
              action={
                <Link to="/profile">
                  <Button variant="primary" size="sm">
                    Sign in / Sign up
                  </Button>
                </Link>
              }
            />
          ) : user.role !== "FAN" ? (
            <ErrorState
              title="Fan account required"
              description="Only FAN accounts can submit match predictions."
            />
          ) : loading ? (
            <Skeleton className="h-14 w-full" />
          ) : (
            <>
              <div
                role="radiogroup"
                aria-label="Predicted runs bucket"
                className="grid grid-cols-3 gap-3"
              >
                {BUCKETS.map((bucket) => {
                  const selected = (existingForNextOver?.bucket ?? selectedBucket) === bucket;
                  return (
                    <button
                      key={bucket}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      disabled={isLocked || submitting}
                      onClick={() => setSelectedBucket(bucket)}
                      className={cn(
                        "rounded-md border px-4 py-3 text-center text-sm font-semibold tabular-nums transition-colors cursor-pointer",
                        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pitch",
                        "disabled:cursor-not-allowed disabled:opacity-60",
                        selected
                          ? "border-pitch bg-pitch text-white"
                          : "border-border-subtle bg-canvas text-ink hover:bg-card",
                      )}
                    >
                      {bucket}
                      <span className="mt-0.5 block text-[11px] font-normal opacity-80">
                        runs
                      </span>
                    </button>
                  );
                })}
              </div>

              {submitError ? <ErrorState title="Could not save prediction" description={submitError} /> : null}
              {submitSuccess ? (
                <p className="rounded-md border border-pitch/25 bg-pitch/10 px-3 py-2 text-xs font-medium text-pitch">
                  {submitSuccess}
                </p>
              ) : null}

              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-ink-muted">
                  {existingForNextOver
                    ? `Submitted: ${existingForNextOver.bucket} runs for Over ${existingForNextOver.over}`
                    : "Locks automatically as soon as the first ball of the over is recorded."}
                </p>
                <Button
                  variant="primary"
                  disabled={isLocked || submitting}
                  onClick={() => void handleSubmit()}
                >
                  {submitting
                    ? "Submitting..."
                    : existingForNextOver
                      ? "Prediction Submitted"
                      : `Predict Over ${nextOpenOver}`}
                </Button>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* My Predictions History */}
      {user ? (
        <Card>
          <CardHeader className="border-border-subtle">
            <CardTitle>Your Predictions</CardTitle>
            <Badge variant="neutral">{predictions.length} total</Badge>
          </CardHeader>
          <CardContent className="p-0">
            {predsLoading ? (
              <div className="p-5 space-y-2.5">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : predictions.length === 0 ? (
              <EmptyState
                icon={<Target className="h-5 w-5" aria-hidden="true" />}
                title="No predictions yet"
                description="Pick a bucket for the next upcoming over to start earning points."
              />
            ) : (
              <ul className="divide-y divide-border-subtle">
                {predictions.map((p) => (
                  <li
                    key={p.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-sm"
                  >
                    <div>
                      <p className="font-semibold text-ink tabular-nums">
                        Innings {p.innings} · Over {p.over}
                      </p>
                      <p className="mt-0.5 text-xs text-ink-muted tabular-nums">
                        Picked <span className="font-medium text-ink">{p.bucket}</span>
                        {p.scored_at ? (
                          <>
                            {" "}
                            · Actual{" "}
                            <span className="font-medium text-ink">
                              {p.actual_runs} runs ({p.actual_bucket})
                            </span>
                          </>
                        ) : (
                          " · Awaiting over completion"
                        )}
                      </p>
                    </div>
                    {p.scored_at ? (
                      <Badge
                        variant={
                          p.points_awarded === 10
                            ? "green"
                            : p.points_awarded === 3
                              ? "amber"
                              : "neutral"
                        }
                      >
                        +{p.points_awarded} pts
                      </Badge>
                    ) : (
                      <Badge variant="neutral">Pending</Badge>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
