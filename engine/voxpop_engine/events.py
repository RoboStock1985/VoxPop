"""In-process event bus behind the UI's Server-Sent Events stream (SPEC §8, §11).

Publishers (the scheduler, API handlers) call ``publish`` and never wait: every subscriber
(one per connected ``GET /api/events`` stream) owns a bounded buffer, and a client that reads
too slowly loses its *oldest* events instead of slowing the engine down. Events that only
carry "the latest state of X" (``job.progress``, ``gpu``, ``queue``) are dropped first because
a newer copy supersedes them; the stream logs how many events a slow client missed.

``job.progress`` is throttled to at most four events per second per job. A progress update
arriving inside the window is held back and delivered when the window ends (only the newest
held value), so the final state of a fast-moving job is never lost. A ``job`` event (status
change) discards a held progress update for that job: it would otherwise arrive *after* the
status change and show stale state.

Everything that touches subscribers runs on the event loop thread. ``publish`` and ``close``
may be called from other threads (e.g. the post-processing pool); they are handed to the loop.
"""
from __future__ import annotations

import asyncio
import collections
import logging
import time
from collections.abc import AsyncGenerator, Callable
from typing import Any, Final

log = logging.getLogger(__name__)

QUEUE_SIZE: Final = 512                 # events buffered per subscriber before dropping
PROGRESS_INTERVAL_S: Final = 0.25       # job.progress: at most 4 per second per job (SPEC §11)
# State snapshots a newer event of the same type supersedes: dropped first when a client lags.
SUPERSEDED_EVENTS: Final = frozenset({"job.progress", "gpu", "queue"})
_FINISHED_STATUSES: Final = frozenset({"done", "failed", "cancelled"})

Event = tuple[str, dict[str, Any]]


class _Subscriber:
    """One SSE client's buffer. Only touched on the event loop thread."""

    def __init__(self, maxlen: int) -> None:
        self.items: collections.deque[Event] = collections.deque()
        self.maxlen = maxlen
        self.ready = asyncio.Event()
        self.closed = False
        self.dropped = 0

    def push(self, item: Event) -> None:
        if len(self.items) >= self.maxlen:
            self._drop_one()
        self.items.append(item)
        self.ready.set()

    def _drop_one(self) -> None:
        for index, (name, _) in enumerate(self.items):
            if name in SUPERSEDED_EVENTS:
                del self.items[index]
                break
        else:
            self.items.popleft()
        if self.dropped == 0:
            log.warning("An event-stream client is not keeping up; dropping its oldest events")
        self.dropped += 1


class EventBus:
    """Fan-out of ``(event, data)`` pairs to SSE subscribers (see the module docstring)."""

    def __init__(self, *, queue_size: int = QUEUE_SIZE,
                 progress_interval_s: float = PROGRESS_INTERVAL_S,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if queue_size < 1:
            raise ValueError("queue_size must be at least 1")
        self._queue_size = queue_size
        self._interval = progress_interval_s
        self._clock = clock
        self._subscribers: set[_Subscriber] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._closed = False
        self._progress_last: dict[str, float] = {}
        self._progress_pending: dict[str, dict[str, Any]] = {}
        self._progress_timers: dict[str, asyncio.TimerHandle] = {}

    @property
    def ui_clients(self) -> int:
        """Currently connected SSE clients (the launcher uses this to see the window closed)."""
        return len(self._subscribers)

    @property
    def closed(self) -> bool:
        return self._closed

    # -- publishing -----------------------------------------------------------------------

    def publish(self, event: str, data: dict[str, Any]) -> None:
        """Queue ``event`` for every subscriber. Never blocks; callable from any thread."""
        if self._on_loop_thread():
            self._publish(event, data)
            return
        loop = self._loop
        if loop is None or loop.is_closed():
            return  # no loop has ever served a subscriber, so nobody can be listening
        try:
            loop.call_soon_threadsafe(self._publish, event, data)
        except RuntimeError:  # the loop closed between the check and the call
            log.debug("event %s published after the event loop closed; dropped", event)

    def close(self) -> None:
        """End every subscription (their streams finish after delivering what they hold).

        Called at shutdown so open SSE responses complete and the HTTP server can stop.
        Later publishes are ignored and new subscriptions end immediately.
        """
        if self._on_loop_thread() or self._loop is None or self._loop.is_closed():
            self._close()
            return
        try:
            self._loop.call_soon_threadsafe(self._close)
        except RuntimeError:
            self._close()

    def _on_loop_thread(self) -> bool:
        """True when called on a thread running an event loop (which becomes the bus's loop)."""
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            return False
        self._loop = running
        return True

    def _publish(self, event: str, data: dict[str, Any]) -> None:
        if self._closed:
            return
        if event == "job.progress":
            self._publish_progress(data)
            return
        if event == "job":
            job = data.get("job")
            if isinstance(job, dict) and isinstance(job.get("id"), str):
                self._discard_pending_progress(job["id"])
                if job.get("status") in _FINISHED_STATUSES:
                    self._progress_last.pop(job["id"], None)
        self._deliver(event, data)

    def _publish_progress(self, data: dict[str, Any]) -> None:
        job_id = str(data.get("id"))
        now = self._clock()
        last = self._progress_last.get(job_id)
        if last is None or now - last >= self._interval:
            self._discard_pending_progress(job_id)
            self._progress_last[job_id] = now
            self._deliver("job.progress", data)
            return
        self._progress_pending[job_id] = data
        if job_id not in self._progress_timers:
            delay = max(0.0, self._interval - (now - last))
            loop = asyncio.get_running_loop()
            self._progress_timers[job_id] = loop.call_later(delay, self._flush_progress, job_id)

    def _flush_progress(self, job_id: str) -> None:
        self._progress_timers.pop(job_id, None)
        data = self._progress_pending.pop(job_id, None)
        if data is None or self._closed:
            return
        self._progress_last[job_id] = self._clock()
        self._deliver("job.progress", data)

    def _discard_pending_progress(self, job_id: str) -> None:
        timer = self._progress_timers.pop(job_id, None)
        if timer is not None:
            timer.cancel()
        self._progress_pending.pop(job_id, None)

    def _deliver(self, event: str, data: dict[str, Any]) -> None:
        item = (event, data)
        for subscriber in self._subscribers:
            subscriber.push(item)

    def _close(self) -> None:
        self._closed = True
        for timer in self._progress_timers.values():
            timer.cancel()
        self._progress_timers.clear()
        self._progress_pending.clear()
        for subscriber in self._subscribers:
            subscriber.closed = True
            subscriber.ready.set()

    # -- subscribing ------------------------------------------------------------------------

    async def subscribe(self, *, idle_s: float | None = None,
                        first: Callable[[], Event] | None = None
                        ) -> AsyncGenerator[Event | None, None]:
        """Yield ``(event, data)`` pairs until the bus closes or the consumer stops iterating.

        ``first`` builds an event yielded before anything else (the SSE ``hello`` snapshot). It
        is called right after the subscription is registered, with no await in between, so
        every event published after the snapshot was taken is delivered after it and none is
        lost. With ``idle_s``, ``None`` is yielded whenever nothing arrived for that long (the
        SSE route turns it into a keepalive comment). ``ui_clients`` counts the subscription
        while the iterator is open.
        """
        if self._closed:
            return
        self._on_loop_thread()
        subscriber = _Subscriber(self._queue_size)
        self._subscribers.add(subscriber)
        try:
            if first is not None:
                yield first()
            while True:
                if subscriber.items:
                    yield subscriber.items.popleft()
                    continue
                if subscriber.closed:
                    return
                subscriber.ready.clear()
                if idle_s is None:
                    await subscriber.ready.wait()
                    continue
                try:
                    await asyncio.wait_for(subscriber.ready.wait(), idle_s)
                except TimeoutError:
                    yield None
        finally:
            self._subscribers.discard(subscriber)
            if subscriber.dropped:
                log.warning("An event-stream client disconnected after missing %d event(s) "
                            "because it read too slowly", subscriber.dropped)
