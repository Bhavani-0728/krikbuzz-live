"""Cricket scoring engine that derives match totals strictly from persisted Ball records.

Scoring rules enforced:
- Legal deliveries advance the over count (6 legal deliveries = 1 over).
- Wides and no-balls are extras and do NOT count as legal deliveries.
- Byes and leg-byes are extras and DO count as legal deliveries.
- total_runs = runs (off the bat) + extras.
- Wickets are counted only when ball.is_wicket is True.
- All scoreboard numbers come from persisted delivery rows — never hardcoded.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from app.models.ball import Ball

NON_LEGAL_EXTRAS = frozenset({"wide", "no_ball"})
LEGAL_EXTRAS = frozenset({"bye", "leg_bye"})


def is_delivery_legal(extra_type: str | None) -> bool:
    """Return True if a delivery counts toward the 6 legal balls of an over."""
    return extra_type not in NON_LEGAL_EXTRAS


def format_overs(legal_balls: int) -> str:
    """Format legal ball count into standard cricket overs notation (e.g. 1.3)."""
    completed = legal_balls // 6
    remainder = legal_balls % 6
    return f"{completed}.{remainder}"


def compute_run_rate(total_runs: int, legal_balls: int) -> float:
    """Return current run rate (runs per 6 legal balls), rounded to 2 decimals."""
    if legal_balls <= 0:
        return 0.0
    return round((total_runs * 6) / legal_balls, 2)


def compute_required_run_rate(target: int | None, current_runs: int, legal_balls: int, total_overs: int) -> float | None:
    """Return required run rate for a chase, or None if not applicable."""
    if target is None:
        return None
    runs_needed = target - current_runs
    if runs_needed <= 0:
        return 0.0
    balls_remaining = (total_overs * 6) - legal_balls
    if balls_remaining <= 0:
        return None
    return round((runs_needed * 6) / balls_remaining, 2)


def ball_to_payload(ball: Ball) -> dict[str, Any]:
    """Serialize a persisted Ball ORM object into the canonical WebSocket/API payload."""
    return {
        "type": "ball",
        "id": ball.id,
        "match_id": ball.match_id,
        "innings": ball.innings,
        "over_number": ball.over_number,
        "ball_number": ball.ball_number,
        "seq": ball.seq,
        "batter": ball.batter,
        "bowler": ball.bowler,
        "runs": ball.runs,
        "extras": ball.extras,
        "extra_type": ball.extra_type,
        "total_runs": ball.total_runs,
        "is_legal": ball.is_legal,
        "is_wicket": ball.is_wicket,
        "wickets": ball.wicket_info,
        "commentary": ball.commentary,
        "commentary_source": ball.commentary_source,
        "created_at": ball.created_at.isoformat() if ball.created_at else None,
    }


@dataclass
class InningsScore:
    innings: int
    total_runs: int = 0
    wickets: int = 0
    legal_balls: int = 0
    bat_runs: int = 0
    extras: int = 0
    wides: int = 0
    no_balls: int = 0
    byes: int = 0
    leg_byes: int = 0
    fours: int = 0
    sixes: int = 0
    recent_overs: list[dict[str, Any]] = field(default_factory=list)

    @property
    def overs(self) -> str:
        return format_overs(self.legal_balls)

    @property
    def run_rate(self) -> float:
        return compute_run_rate(self.total_runs, self.legal_balls)

    def to_dict(self) -> dict[str, Any]:
        return {
            "innings": self.innings,
            "total_runs": self.total_runs,
            "wickets": self.wickets,
            "legal_balls": self.legal_balls,
            "overs": self.overs,
            "run_rate": self.run_rate,
            "bat_runs": self.bat_runs,
            "extras": self.extras,
            "wides": self.wides,
            "no_balls": self.no_balls,
            "byes": self.byes,
            "leg_byes": self.leg_byes,
            "fours": self.fours,
            "sixes": self.sixes,
            "recent_overs": self.recent_overs,
        }


def compute_innings_score(balls: list[Ball], innings: int) -> InningsScore:
    """Compute complete score state for a single innings from persisted deliveries."""
    score = InningsScore(innings=innings)
    overs_map: dict[int, list[Ball]] = defaultdict(list)

    for ball in sorted(balls, key=lambda b: b.seq):
        if ball.innings != innings:
            continue
        score.bat_runs += ball.runs
        score.extras += ball.extras
        score.total_runs += ball.total_runs

        if ball.extra_type == "wide":
            score.wides += ball.extras
        elif ball.extra_type == "no_ball":
            score.no_balls += ball.extras
        elif ball.extra_type == "bye":
            score.byes += ball.extras
        elif ball.extra_type == "leg_bye":
            score.leg_byes += ball.extras

        if ball.is_legal:
            score.legal_balls += 1

        if ball.runs == 4 and ball.extra_type is None:
            score.fours += 1
        elif ball.runs == 6 and ball.extra_type is None:
            score.sixes += 1

        if ball.is_wicket:
            score.wickets += 1

        overs_map[ball.over_number].append(ball)

    for over_num in sorted(overs_map.keys()):
        over_balls = overs_map[over_num]
        over_runs = sum(b.total_runs for b in over_balls)
        over_wickets = sum(1 for b in over_balls if b.is_wicket)
        legal_in_over = sum(1 for b in over_balls if b.is_legal)
        is_maiden = legal_in_over == 6 and over_runs == 0
        score.recent_overs.append(
            {
                "over_number": over_num,
                "runs": over_runs,
                "wickets": over_wickets,
                "legal_balls": legal_in_over,
                "is_maiden": is_maiden,
                "balls": [
                    {
                        "seq": b.seq,
                        "label": _short_ball_label(b),
                        "is_wicket": b.is_wicket,
                        "is_legal": b.is_legal,
                        "runs": b.runs,
                        "extras": b.extras,
                        "extra_type": b.extra_type,
                    }
                    for b in over_balls
                ],
            }
        )

    return score


def _short_ball_label(ball: Ball) -> str:
    if ball.is_wicket:
        if ball.total_runs > 0:
            return f"W+{ball.total_runs}"
        return "W"
    if ball.extra_type == "wide":
        return f"{ball.extras}wd"
    if ball.extra_type == "no_ball":
        return f"{ball.total_runs}nb"
    if ball.extra_type == "bye":
        return f"{ball.extras}b"
    if ball.extra_type == "leg_bye":
        return f"{ball.extras}lb"
    return str(ball.runs)


def compute_match_summary(
    balls: list[Ball],
    current_innings: int,
    total_overs: int = 20,
    target: int | None = None,
    cycle_start_seq: int = 1,
) -> dict[str, Any]:
    """Compute a complete live match summary strictly from persisted deliveries."""
    cycle_balls = [b for b in balls if b.seq >= cycle_start_seq]
    innings_1 = compute_innings_score(cycle_balls, 1)
    innings_2 = compute_innings_score(cycle_balls, 2)
    active = innings_1 if current_innings == 1 else innings_2

    effective_target = target
    if current_innings == 2 and effective_target is None and innings_1.total_runs > 0:
        effective_target = innings_1.total_runs + 1

    last_ball = max(cycle_balls, key=lambda b: b.seq) if cycle_balls else None

    return {
        "current_innings": current_innings,
        "total_runs": active.total_runs,
        "wickets": active.wickets,
        "legal_balls": active.legal_balls,
        "overs": active.overs,
        "run_rate": active.run_rate,
        "extras": active.extras,
        "target": effective_target,
        "required_run_rate": compute_required_run_rate(
            effective_target, active.total_runs, active.legal_balls, total_overs
        )
        if current_innings == 2
        else None,
        "current_batter": last_ball.batter if last_ball else None,
        "current_bowler": last_ball.bowler if last_ball else None,
        "last_seq": max((b.seq for b in balls), default=0),
        "innings": {
            "1": innings_1.to_dict(),
            "2": innings_2.to_dict(),
        },
        "recent_overs": active.recent_overs[-5:],
    }
