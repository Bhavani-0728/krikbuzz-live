"""WebSocket endpoint implementing race-free missed-ball replay and live streaming.

Contract:
    /ws?matchId=<id>&since=<seq>

Every delivery event contains:
    { "type": "ball", "seq": <int>, ... }
"""

import asyncio

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.ball import Ball
from app.models.match import Match
from app.services.event_hub import event_hub
from app.services.scoring import ball_to_payload

router = APIRouter(tags=["realtime"])


def _fetch_replay_balls(match_id: str, since: int) -> tuple[bool, list[dict]]:
    """Query match existence and all persisted balls with seq > since in ascending order."""
    with SessionLocal() as db:
        match = db.get(Match, match_id)
        if match is None:
            return False, []
        rows = db.execute(
            select(Ball)
            .where(Ball.match_id == match_id, Ball.seq > since)
            .order_by(Ball.seq.asc())
        ).scalars().all()
        return True, [ball_to_payload(b) for b in rows]


@router.websocket("/ws")
async def match_websocket(
    websocket: WebSocket,
    matchId: str = Query(..., min_length=1, max_length=64),
    since: int = Query(default=0, ge=0),
) -> None:
    await websocket.accept()

    # Step 1: Subscribe *before* querying the DB so zero live events can fall in the gap.
    subscriber = await event_hub.subscribe(matchId)
    last_sent_seq = since

    try:
        # Step 2: Replay persisted missed deliveries in strictly ascending seq order.
        exists, replay_balls = await asyncio.to_thread(_fetch_replay_balls, matchId, since)
        if not exists:
            await websocket.send_json({"type": "error", "detail": f"Match '{matchId}' not found"})
            await websocket.close(code=1008)
            return

        for payload in replay_balls:
            await websocket.send_json(payload)
            last_sent_seq = max(last_sent_seq, int(payload["seq"]))

        # Inform client that historical replay is complete and live mode has started.
        await websocket.send_json({"type": "sync", "last_seq": last_sent_seq, "mode": "live"})

        # Step 3: Drain live queue, deduplicating any event already covered by replay.
        while True:
            if subscriber.dropped:
                await websocket.send_json(
                    {"type": "error", "detail": "Client fell behind; please reconnect to replay."}
                )
                await websocket.close(code=1011)
                return

            try:
                event = await asyncio.wait_for(subscriber.queue.get(), timeout=25.0)
            except asyncio.TimeoutError:
                # Periodic heartbeat to detect dead sockets and keep proxies alive.
                await websocket.send_json({"type": "ping", "last_seq": last_sent_seq})
                continue

            event_type = event.get("type")
            if event_type == "ball":
                event_seq = int(event.get("seq", 0))
                if event_seq <= last_sent_seq:
                    continue
                last_sent_seq = event_seq

            await websocket.send_json(event)

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await event_hub.unsubscribe(subscriber)
