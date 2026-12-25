"""Concurrency-safe per-match event hub for WebSocket fan-out and race-free replay.

How the replay-to-live race condition is eliminated:
1. A subscriber registers a bounded asyncio.Queue under the match's lock *before*
   querying the database for persisted missed balls (seq > since).
2. The WebSocket handler replays all DB rows with seq > since in ascending order,
   tracking `last_sent_seq`.
3. Only after replay finishes does it drain the live queue, skipping any event
   with `event["seq"] <= last_sent_seq`.

Because registration happens before the DB snapshot, no event committed during
or after the snapshot can be lost, and the `seq <= last_sent_seq` check guarantees
no duplicate delivery during the handoff.

This in-process hub sits behind a clean publish/subscribe interface so Redis Pub/Sub
can replace the local fan-out layer when scaling beyond a single backend instance.
"""

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from typing import Any


@dataclass(eq=False)
class Subscriber:
    match_id: str
    queue: asyncio.Queue[dict[str, Any]]
    dropped: bool = False


class MatchEventHub:
    """In-memory per-match pub/sub fan-out supporting safe concurrent WebSocket clients."""

    def __init__(self, max_queue_size: int = 256) -> None:
        self._max_queue_size = max_queue_size
        self._subscribers: dict[str, set[Subscriber]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def subscribe(self, match_id: str) -> Subscriber:
        """Register a new subscriber queue for a match before running DB replay."""
        subscriber = Subscriber(
            match_id=match_id,
            queue=asyncio.Queue(maxsize=self._max_queue_size),
        )
        async with self._lock:
            self._subscribers[match_id].add(subscriber)
        return subscriber

    async def unsubscribe(self, subscriber: Subscriber) -> None:
        """Remove a subscriber queue cleanly on disconnect."""
        async with self._lock:
            subs = self._subscribers.get(subscriber.match_id)
            if subs is not None:
                subs.discard(subscriber)
                if not subs:
                    self._subscribers.pop(subscriber.match_id, None)

    async def publish(self, match_id: str, event: dict[str, Any]) -> int:
        """Fan out a persisted event to all active subscribers of a match.

        Uses non-blocking put_nowait so a slow or stalled client cannot delay
        delivery to other clients. If a client's queue overflows, it is flagged
        so it can be disconnected and cleanly catch up via replay on reconnect.
        """
        async with self._lock:
            targets = list(self._subscribers.get(match_id, ()))

        delivered = 0
        for sub in targets:
            if sub.dropped:
                continue
            try:
                sub.queue.put_nowait(event)
                delivered += 1
            except asyncio.QueueFull:
                sub.dropped = True
        return delivered

    async def subscriber_count(self, match_id: str) -> int:
        """Return the number of currently connected subscribers for a match."""
        async with self._lock:
            return len(self._subscribers.get(match_id, ()))


event_hub = MatchEventHub()
