import type { BallEvent, MatchInfo } from "./api";

export interface OverSummary {
  overNumber: number;
  innings: number;
  runs: number;
  wickets: number;
  legalBalls: number;
  isMaiden: boolean;
  balls: BallEvent[];
}

export interface DerivedScore {
  totalRuns: number;
  wickets: number;
  legalBalls: number;
  overs: string;
  runRate: string;
  extras: number;
  target: number | null;
  requiredRunRate: string | null;
  currentInnings: number;
  battingTeam: string;
  bowlingTeam: string;
  currentBatter: string | null;
  currentBowler: string | null;
  innings1Summary: string | null;
  recentOvers: OverSummary[];
  allOversDesc: OverSummary[];
  cycleBallsDesc: BallEvent[];
}

export function formatOvers(legalBalls: number): string {
  const completed = Math.floor(legalBalls / 6);
  const rem = legalBalls % 6;
  return `${completed}.${rem}`;
}

export function shortBallLabel(ball: BallEvent): string {
  if (ball.is_wicket) {
    return ball.total_runs > 0 ? `W+${ball.total_runs}` : "W";
  }
  if (ball.extra_type === "wide") return `${ball.extras}wd`;
  if (ball.extra_type === "no_ball") return `${ball.total_runs}nb`;
  if (ball.extra_type === "bye") return `${ball.extras}b`;
  if (ball.extra_type === "leg_bye") return `${ball.extras}lb`;
  return String(ball.runs);
}

function groupByOver(balls: BallEvent[], innings: number): OverSummary[] {
  const map = new Map<number, BallEvent[]>();
  for (const ball of balls) {
    if (ball.innings !== innings) continue;
    const list = map.get(ball.over_number) ?? [];
    list.push(ball);
    map.set(ball.over_number, list);
  }

  return Array.from(map.entries())
    .sort(([a], [b]) => a - b)
    .map(([overNumber, overBalls]) => {
      const runs = overBalls.reduce((sum, b) => sum + b.total_runs, 0);
      const wickets = overBalls.filter((b) => b.is_wicket).length;
      const legalBalls = overBalls.filter((b) => b.is_legal).length;
      return {
        overNumber,
        innings,
        runs,
        wickets,
        legalBalls,
        isMaiden: legalBalls === 6 && runs === 0,
        balls: overBalls,
      };
    });
}

export function deriveLiveScore(match: MatchInfo | null, allBalls: BallEvent[]): DerivedScore {
  const metaCycleStart =
    typeof match?.metadata?.cycle_start_seq === "number" ? match.metadata.cycle_start_seq : 1;

  const sorted = [...allBalls].sort((a, b) => a.seq - b.seq);
  let cycleStartSeq = metaCycleStart;

  // Defensive guard: if a newer cycle started (innings 2 -> innings 1) before match
  // metadata refreshed, slice from the latest transition so stale balls never mix in.
  for (let i = sorted.length - 1; i > 0; i -= 1) {
    const curr = sorted[i];
    const prev = sorted[i - 1];
    if (curr.seq <= metaCycleStart) break;
    if (prev.innings === 2 && curr.innings === 1) {
      cycleStartSeq = curr.seq;
      break;
    }
  }

  const cycleBalls = sorted.filter((b) => b.seq >= cycleStartSeq);
  const lastBall = cycleBalls.length > 0 ? cycleBalls[cycleBalls.length - 1] : null;

  const currentInnings = lastBall ? lastBall.innings : match?.current_innings ?? 1;
  const totalOvers = match?.total_overs ?? 20;

  const inn1Balls = cycleBalls.filter((b) => b.innings === 1);
  const inn2Balls = cycleBalls.filter((b) => b.innings === 2);
  const activeBalls = currentInnings === 1 ? inn1Balls : inn2Balls;

  const totalRuns = activeBalls.reduce((sum, b) => sum + b.total_runs, 0);
  const wickets = activeBalls.filter((b) => b.is_wicket).length;
  const legalBalls = activeBalls.filter((b) => b.is_legal).length;
  const extras = activeBalls.reduce((sum, b) => sum + b.extras, 0);
  const runRateValue = legalBalls > 0 ? (totalRuns * 6) / legalBalls : 0;

  const inn1Runs = inn1Balls.reduce((sum, b) => sum + b.total_runs, 0);
  const inn1Wkts = inn1Balls.filter((b) => b.is_wicket).length;
  const inn1Legal = inn1Balls.filter((b) => b.is_legal).length;
  const innings1Summary =
    currentInnings === 2 && inn1Balls.length > 0
      ? `${inn1Runs}/${inn1Wkts} (${formatOvers(inn1Legal)})`
      : null;

  const target =
    currentInnings === 2
      ? match?.target ?? (inn1Balls.length > 0 ? inn1Runs + 1 : null)
      : null;

  let requiredRunRate: string | null = null;
  if (currentInnings === 2 && target !== null) {
    const needed = target - totalRuns;
    const remaining = totalOvers * 6 - legalBalls;
    if (needed <= 0) {
      requiredRunRate = "0.00";
    } else if (remaining > 0) {
      requiredRunRate = ((needed * 6) / remaining).toFixed(2);
    }
  }

  const battingTeam =
    currentInnings === 1
      ? match?.team_a ?? match?.batting_team ?? "Team A"
      : match?.team_b ?? match?.batting_team ?? "Team B";
  const bowlingTeam =
    currentInnings === 1
      ? match?.team_b ?? match?.bowling_team ?? "Team B"
      : match?.team_a ?? match?.bowling_team ?? "Team A";

  const activeOvers = groupByOver(cycleBalls, currentInnings);
  const allOversDesc = [
    ...groupByOver(cycleBalls, 1),
    ...groupByOver(cycleBalls, 2),
  ].sort((a, b) => {
    if (b.innings !== a.innings) return b.innings - a.innings;
    return b.overNumber - a.overNumber;
  });

  return {
    totalRuns,
    wickets,
    legalBalls,
    overs: formatOvers(legalBalls),
    runRate: runRateValue.toFixed(2),
    extras,
    target,
    requiredRunRate,
    currentInnings,
    battingTeam,
    bowlingTeam,
    currentBatter: lastBall?.batter ?? null,
    currentBowler: lastBall?.bowler ?? null,
    innings1Summary,
    recentOvers: activeOvers.slice(-5).reverse(),
    allOversDesc,
    cycleBallsDesc: [...cycleBalls].reverse(),
  };
}
