r"""Idempotent script to seed the simulated 'demo' match metadata row.

Does NOT fabricate balls or live scores. The simulator (Day 3) will generate deliveries.

Usage (from backend/):
    .\.venv\Scripts\python.exe -m scripts.seed_demo_match
"""

from app.core.database import SessionLocal
from app.models.match import Match, MatchStatus


def seed_demo_match() -> None:
    with SessionLocal() as db:
        existing = db.get(Match, "demo")
        if existing is not None:
            print("Match 'demo' already exists; skipping.")
            return

        match = Match(
            id="demo",
            title="Krikbuzz Demo T20 (Simulated)",
            team_a="Emerald XI",
            team_b="Harbor Strikers",
            batting_team="Emerald XI",
            bowling_team="Harbor Strikers",
            status=MatchStatus.UPCOMING.value,
            current_innings=1,
            total_overs=20,
            is_simulated=True,
            metadata_json={
                "format": "T20",
                "venue": "Krikbuzz Simulated Oval",
                "disclaimer": "Simulated demo match for Krikbuzz Live — not a real-world match.",
            },
        )
        db.add(match)
        db.commit()
        print("Seeded simulated match 'demo'.")


if __name__ == "__main__":
    seed_demo_match()
