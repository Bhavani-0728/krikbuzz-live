"""Realistic T20 cricket match simulator with independent background loop management.

Key guarantees:
- Only one background simulator task runs per match_id at any time.
- Runs completely independently of connected WebSocket clients.
- Persists every delivery with a strictly increasing integer `seq` inside a DB transaction.
- Broadcasts each newly persisted delivery to `event_hub` immediately after commit.
- Loops indefinitely when a match finishes by advancing `metadata["cycle"]` and
  `metadata["cycle_start_seq"]`, keeping historical ball rows intact and `seq` monotonic.
"""

import asyncio
import logging
import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import SessionLocal
from app.models.ball import Ball
from app.models.match import Match, MatchStatus
from app.services.ai_commentary import generate_and_publish_commentary
from app.services.event_hub import MatchEventHub, event_hub
from app.services.predictions import score_completed_over
from app.services.scoring import ball_to_payload, format_overs, is_delivery_legal

logger = logging.getLogger(__name__)

TEAM_ROSTERS: dict[str, list[str]] = {
    "Emerald XI": [
        "A. Nair",
        "R. Sharma",
        "V. Mehta",
        "K. Iyer",
        "S. Verma",
        "D. Patel",
        "M. Reddy",
        "T. Khan",
        "J. Gill",
        "P. Das",
        "N. Joshi",
    ],
    "Harbor Strikers": [
        "L. Brooks",
        "M. Hayes",
        "C. Reid",
        "D. Cole",
        "E. Shaw",
        "H. Grant",
        "B. Walsh",
        "S. Malik",
        "R. Fernando",
        "O. Price",
        "G. Morris",
    ],
}

# Realistic T20 outcome weights (sum = 100)
OUTCOME_TABLE: list[tuple[str, int]] = [
    ("dot", 30),
    ("single", 31),
    ("double", 11),
    ("triple", 2),
    ("four", 10),
    ("six", 5),
    ("wide", 3),
    ("no_ball", 1),
    ("bye", 1),
    ("leg_bye", 1),
    ("wicket", 5),
]

LEGAL_DISMISSALS = ("bowled", "caught", "lbw", "stumped", "run_out")
WIDE_DISMISSALS = ("stumped", "run_out")


@dataclass
class DeliveryOutcome:
    runs: int
    extras: int
    extra_type: str | None
    is_legal: bool
    is_wicket: bool
    wicket_info: dict[str, Any] | None
    commentary: str


def _pick_outcome(rng: random.Random) -> str:
    labels = [item[0] for item in OUTCOME_TABLE]
    weights = [item[1] for item in OUTCOME_TABLE]
    return rng.choices(labels, weights=weights, k=1)[0]


def _build_delivery_outcome(
    rng: random.Random,
    batter: str,
    bowler: str,
) -> DeliveryOutcome:
    kind = _pick_outcome(rng)

    if kind == "dot":
        return DeliveryOutcome(
            runs=0,
            extras=0,
            extra_type=None,
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"{bowler} hits a tight length; {batter} plays a dot ball.",
        )
    if kind == "single":
        return DeliveryOutcome(
            runs=1,
            extras=0,
            extra_type=None,
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"{batter} works it into the gap for a single.",
        )
    if kind == "double":
        return DeliveryOutcome(
            runs=2,
            extras=0,
            extra_type=None,
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"Well placed by {batter}, they come back for two.",
        )
    if kind == "triple":
        return DeliveryOutcome(
            runs=3,
            extras=0,
            extra_type=None,
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"Deep in the outfield, good running for three by {batter}.",
        )
    if kind == "four":
        return DeliveryOutcome(
            runs=4,
            extras=0,
            extra_type=None,
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"Crisp timing from {batter}, racing away for four.",
        )
    if kind == "six":
        return DeliveryOutcome(
            runs=6,
            extras=0,
            extra_type=None,
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"Clean strike by {batter}, launched over the rope for six.",
        )
    if kind == "wide":
        # Small chance of a stumping/run-out on a wide (respecting cricket rules)
        wicket_on_wide = rng.random() < 0.04
        if wicket_on_wide:
            dismissal = rng.choice(WIDE_DISMISSALS)
            return DeliveryOutcome(
                runs=0,
                extras=1,
                extra_type="wide",
                is_legal=False,
                is_wicket=True,
                wicket_info={"type": dismissal, "player_out": batter, "bowler": bowler},
                commentary=f"Wide ball and a wicket! {batter} is out {dismissal}.",
            )
        return DeliveryOutcome(
            runs=0,
            extras=1,
            extra_type="wide",
            is_legal=False,
            is_wicket=False,
            wicket_info=None,
            commentary=f"Wide signaled against {bowler}. Extra run added.",
        )
    if kind == "no_ball":
        bat_runs = rng.choices([0, 1, 4, 6], weights=[55, 25, 15, 5], k=1)[0]
        # On a no-ball only run-out is valid under standard cricket laws
        wicket_on_nb = rng.random() < 0.03
        if wicket_on_nb:
            return DeliveryOutcome(
                runs=bat_runs,
                extras=1,
                extra_type="no_ball",
                is_legal=False,
                is_wicket=True,
                wicket_info={"type": "run_out", "player_out": batter, "bowler": bowler},
                commentary=f"No-ball from {bowler}, and {batter} is run out!",
            )
        return DeliveryOutcome(
            runs=bat_runs,
            extras=1,
            extra_type="no_ball",
            is_legal=False,
            is_wicket=False,
            wicket_info=None,
            commentary=f"No-ball called against {bowler}; {bat_runs} off the bat.",
        )
    if kind == "bye":
        bye_runs = rng.choices([1, 2, 4], weights=[70, 20, 10], k=1)[0]
        return DeliveryOutcome(
            runs=0,
            extras=bye_runs,
            extra_type="bye",
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"{bye_runs} bye(s) taken past the keeper.",
        )
    if kind == "leg_bye":
        lb_runs = rng.choices([1, 2, 4], weights=[75, 18, 7], k=1)[0]
        return DeliveryOutcome(
            runs=0,
            extras=lb_runs,
            extra_type="leg_bye",
            is_legal=True,
            is_wicket=False,
            wicket_info=None,
            commentary=f"Off the pads for {lb_runs} leg-bye(s).",
        )

    # Regular legal wicket
    dismissal = rng.choice(LEGAL_DISMISSALS)
    return DeliveryOutcome(
        runs=0,
        extras=0,
        extra_type=None,
        is_legal=True,
        is_wicket=True,
        wicket_info={"type": dismissal, "player_out": batter, "bowler": bowler},
        commentary=f"Wicket! {batter} departs ({dismissal}), bowled by {bowler}.",
    )


def _roster_for(team_name: str | None, fallback_index: int) -> list[str]:
    if team_name and team_name in TEAM_ROSTERS:
        return TEAM_ROSTERS[team_name]
    prefix = f"T{fallback_index}"
    return [f"{prefix} Player {i}" for i in range(1, 12)]


def generate_and_persist_next_ball(
    session_factory: sessionmaker[Session],
    match_id: str,
    rng: random.Random | None = None,
) -> dict[str, Any] | None:
    """Persist the next simulated delivery for `match_id` and return its broadcast payload.

    Minimizes round-trips over remote PostgreSQL connections by:
    1. Loading `Match` and `MAX(seq)` in a single query.
    2. Computing active innings totals with a single SQL aggregate query instead of
       scanning full Ball rows.
    3. Constructing the payload from committed fields without an extra post-commit
       `db.refresh(ball)` round-trip.

    Returns None if the match does not exist.
    """
    active_rng = rng or random.Random()

    with session_factory() as db:
        # Round-trip 1: fetch Match row + current max(seq) together.
        max_seq_subquery = (
            select(func.coalesce(func.max(Ball.seq), 0))
            .where(Ball.match_id == match_id)
            .scalar_subquery()
        )
        row = db.execute(
            select(Match, max_seq_subquery.label("max_seq")).where(Match.id == match_id)
        ).first()
        if row is None:
            return None

        match, max_seq = row
        next_seq = int(max_seq or 0) + 1

        meta = dict(match.metadata_json or {})
        cycle = int(meta.get("cycle", 1))
        cycle_start_seq = int(meta.get("cycle_start_seq", 1))

        # If the previous cycle completed, start a fresh simulated cycle while
        # keeping `seq` strictly monotonic across all persisted balls.
        starting_fresh_cycle = False
        if match.status == MatchStatus.COMPLETED.value:
            cycle += 1
            cycle_start_seq = next_seq
            match.current_innings = 1
            match.target = None
            match.batting_team = match.team_a
            match.bowling_team = match.team_b
            match.status = MatchStatus.LIVE.value
            meta["cycle"] = cycle
            meta["cycle_start_seq"] = cycle_start_seq
            match.metadata_json = meta
            starting_fresh_cycle = True
        elif match.status in (MatchStatus.UPCOMING.value, MatchStatus.INNINGS_BREAK.value):
            match.status = MatchStatus.LIVE.value
            if not match.batting_team:
                match.batting_team = match.team_a
            if not match.bowling_team:
                match.bowling_team = match.team_b
            meta.setdefault("cycle", cycle)
            meta.setdefault("cycle_start_seq", cycle_start_seq)
            match.metadata_json = meta

        # Round-trip 2: single flat aggregate query for active innings totals + latest ball position.
        if starting_fresh_cycle:
            total_runs_so_far, wickets_so_far, legal_balls_so_far = 0, 0, 0
            over_number = 0
            ball_number = 1
        else:
            agg_row = db.execute(
                select(
                    func.coalesce(func.sum(Ball.total_runs), 0),
                    func.coalesce(func.sum(case((Ball.is_wicket.is_(True), 1), else_=0)), 0),
                    func.coalesce(func.sum(case((Ball.is_legal.is_(True), 1), else_=0)), 0),
                    func.coalesce(func.max(Ball.over_number), 0),
                ).where(
                    Ball.match_id == match_id,
                    Ball.seq >= cycle_start_seq,
                    Ball.innings == match.current_innings,
                )
            ).one()
            total_runs_so_far = int(agg_row[0])
            wickets_so_far = int(agg_row[1])
            legal_balls_so_far = int(agg_row[2])
            over_number = legal_balls_so_far // 6

            last_pos = db.execute(
                select(Ball.ball_number)
                .where(
                    Ball.match_id == match_id,
                    Ball.seq >= cycle_start_seq,
                    Ball.innings == match.current_innings,
                    Ball.over_number == over_number,
                )
                .order_by(Ball.seq.desc())
                .limit(1)
            ).scalar_one_or_none()
            ball_number = (int(last_pos) + 1) if last_pos is not None else 1

        batting_roster = _roster_for(match.batting_team, 1)
        bowling_roster = _roster_for(match.bowling_team, 2)
        batter = batting_roster[min(wickets_so_far, len(batting_roster) - 1)]
        bowler = bowling_roster[over_number % 5 + 6]  # Rotate 5 bowlers

        outcome = _build_delivery_outcome(active_rng, batter=batter, bowler=bowler)
        is_legal = is_delivery_legal(outcome.extra_type)
        total_runs = outcome.runs + outcome.extras
        created_at = datetime.now(timezone.utc)

        ball = Ball(
            match_id=match_id,
            innings=match.current_innings,
            over_number=over_number,
            ball_number=ball_number,
            seq=next_seq,
            batter=batter,
            bowler=bowler,
            runs=outcome.runs,
            extras=outcome.extras,
            extra_type=outcome.extra_type,
            total_runs=total_runs,
            is_legal=is_legal,
            is_wicket=outcome.is_wicket,
            wicket_info=outcome.wicket_info,
            commentary=outcome.commentary,
            commentary_source="fallback",
            created_at=created_at,
        )
        db.add(ball)

        ball_innings = match.current_innings

        # Advance match state machine strictly from updated innings totals
        new_legal_balls = legal_balls_so_far + (1 if is_legal else 0)
        new_wickets = wickets_so_far + (1 if outcome.is_wicket else 0)
        new_total_runs = total_runs_so_far + total_runs
        max_legal_balls = match.total_overs * 6

        innings_ended = new_wickets >= 10 or new_legal_balls >= max_legal_balls
        target_reached = (
            match.current_innings == 2
            and match.target is not None
            and new_total_runs >= match.target
        )

        if match.current_innings == 1 and innings_ended:
            match.target = new_total_runs + 1
            match.current_innings = 2
            match.batting_team, match.bowling_team = match.team_b, match.team_a
            match.status = MatchStatus.LIVE.value
        elif match.current_innings == 2 and (innings_ended or target_reached):
            match.status = MatchStatus.COMPLETED.value

        # Flush retrieves the generated ball.id via RETURNING without a separate refresh query.
        db.flush()

        # Automatically score predictions inside the same transaction when an over completes.
        scored_event: dict[str, Any] | None = None
        if is_legal and new_legal_balls > 0 and new_legal_balls % 6 == 0:
            scored_event = score_completed_over(
                db=db,
                match_id=match_id,
                cycle=cycle,
                innings=ball_innings,
                over_number=over_number,
                cycle_start_seq=cycle_start_seq,
            )

        payload = ball_to_payload(ball)
        payload["_score_context"] = {
            "runs": new_total_runs,
            "wickets": new_wickets,
            "overs": format_overs(new_legal_balls),
            "innings": ball_innings,
        }
        if starting_fresh_cycle:
            payload["_cycle_event"] = {
                "type": "match_reset",
                "match_id": match_id,
                "cycle": cycle,
                "cycle_start_seq": cycle_start_seq,
                "current_innings": 1,
                "status": MatchStatus.LIVE.value,
            }
        if scored_event is not None:
            payload["_scored_event"] = scored_event
        db.commit()
        return payload


class MatchSimulatorManager:
    """Manages independent asyncio simulation loops without duplicates per match."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] = SessionLocal,
        hub: MatchEventHub = event_hub,
    ) -> None:
        self._session_factory = session_factory
        self._hub = hub
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._commentary_tasks: set[asyncio.Task[Any]] = set()
        self._lock = asyncio.Lock()

    def is_running(self, match_id: str) -> bool:
        task = self._tasks.get(match_id)
        return task is not None and not task.done()

    def _schedule_commentary(
        self,
        ball_payload: dict[str, Any],
        score_context: dict[str, Any] | None,
    ) -> None:
        """Launch non-blocking AI commentary generation without delaying ball delivery."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def _safe_run() -> None:
            try:
                await generate_and_publish_commentary(
                    session_factory=self._session_factory,
                    hub=self._hub,
                    ball_payload=ball_payload,
                    score_context=score_context,
                )
            except Exception:
                logger.exception(
                    "Unhandled error in async commentary task for match='%s' seq=%s",
                    ball_payload.get("match_id"),
                    ball_payload.get("seq"),
                )

        task = loop.create_task(_safe_run())
        self._commentary_tasks.add(task)
        task.add_done_callback(self._commentary_tasks.discard)

    async def step_once(self, match_id: str) -> dict[str, Any] | None:
        """Persist exactly one delivery and broadcast it (plus any scored-over event).

        AI commentary is triggered asynchronously *after* commit and broadcast so it
        never delays ball delivery or interrupts the simulator.
        """
        payload = await asyncio.to_thread(
            generate_and_persist_next_ball,
            self._session_factory,
            match_id,
        )
        if payload is not None:
            cycle_event = payload.pop("_cycle_event", None)
            scored_event = payload.pop("_scored_event", None)
            score_context = payload.pop("_score_context", None)
            if cycle_event is not None:
                await self._hub.publish(match_id, cycle_event)
            await self._hub.publish(match_id, payload)
            if scored_event is not None:
                await self._hub.publish(match_id, scored_event)
            self._schedule_commentary(dict(payload), score_context)
        return payload

    async def start(self, match_id: str, interval_seconds: float = 2.5) -> bool:
        """Start an independent simulation loop for `match_id` if not already running.

        Returns True if a new loop was started, False if one was already active.
        """
        async with self._lock:
            existing = self._tasks.get(match_id)
            if existing is not None and not existing.done():
                return False

            task = asyncio.create_task(
                self._run_loop(match_id, interval_seconds),
                name=f"krikbuzz-sim-{match_id}",
            )
            self._tasks[match_id] = task
            return True

    async def stop(self, match_id: str) -> bool:
        """Stop the running simulation loop for `match_id`, if any."""
        async with self._lock:
            task = self._tasks.pop(match_id, None)
        if task is None or task.done():
            return False
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return True

    async def stop_all(self) -> None:
        """Gracefully cancel all active simulator loops on server shutdown."""
        async with self._lock:
            tasks = list(self._tasks.values())
            self._tasks.clear()
        for task in tasks:
            task.cancel()
        for task in tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _run_loop(self, match_id: str, interval_seconds: float) -> None:
        logger.info(
            "Starting simulator loop for match '%s' (interval=%.2fs, deadline-scheduled)",
            match_id,
            interval_seconds,
        )
        next_tick = time.monotonic()
        try:
            while True:
                next_tick += interval_seconds
                try:
                    payload = await self.step_once(match_id)
                    if payload is None:
                        logger.warning("Simulator match '%s' not found; stopping loop.", match_id)
                        break
                except Exception:
                    logger.exception("Error generating ball for match '%s'", match_id)

                now = time.monotonic()
                sleep_for = next_tick - now
                if sleep_for > 0:
                    await asyncio.sleep(sleep_for)
                else:
                    # If DB latency exceeded the target interval, reset the deadline
                    # to now so we do not trigger a burst of back-to-back ticks later.
                    next_tick = now
                    await asyncio.sleep(0)
        except asyncio.CancelledError:
            logger.info("Stopped simulator loop for match '%s'", match_id)
            raise


simulator_manager = MatchSimulatorManager()
