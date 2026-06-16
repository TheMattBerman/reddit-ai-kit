"""Queue contract for the autopilot posting brain.

A `Queue` is the durable list of comment candidates the autopilot moves through
the lifecycle draft -> approved -> scheduled -> posted (or removed/skipped). It
is the single source of truth that build-queue.py writes, approve.py mutates,
and the pre-post gate reads before anything is allowed to post. There is NO real
posting here: this is the planning + approval ledger, fully dry-runnable and
JSON-serializable at `<run-dir>/queue.json`.

Design rules:
- Pure logic. Never calls datetime.now inside a decision; callers pass `now`
  explicitly so every transition is testable and deterministic.
- Dedupe by stable id so re-running build-queue is idempotent.

Stdlib only. Importable.

NOTE: no `from __future__ import annotations` here on purpose. This module is
loaded via importlib-by-path and defines a dataclass; the future-annotations +
dataclass combo crashes at import in that load path. Plain runtime types only.
"""
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path


VALID_STATUSES = ("draft", "approved", "scheduled", "posted", "removed", "skipped")


@dataclass
class QueueItem:
    id: str = ""
    thread_url: str = ""
    subreddit: str = ""
    final_comment: str = ""
    status: str = "draft"
    qa_verdict: str = ""
    # approval: {by, at, mode} or None
    approval: dict = None
    # scheduled_for: iso str or None
    scheduled_for: str = None
    # post_result: {url, posted_at, outcome} or None
    post_result: dict = None
    # survival: {checked_at, removed, replies, score} or None
    survival: dict = None

    _FIELDS = (
        "id",
        "thread_url",
        "subreddit",
        "final_comment",
        "status",
        "qa_verdict",
        "approval",
        "scheduled_for",
        "post_result",
        "survival",
    )

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        return cls(**{k: d[k] for k in cls._FIELDS if k in d})


class Queue:
    """A list of QueueItems with id dedupe, status transitions, and JSON I/O."""

    def __init__(self, items=None):
        self.items = []
        for it in items or []:
            self.add(it)

    # -- mutation --------------------------------------------------------
    def add(self, item):
        """Add an item, deduped by id. If the id already exists, replace it."""
        if not isinstance(item, QueueItem):
            item = QueueItem.from_dict(item)
        for i, existing in enumerate(self.items):
            if existing.id == item.id:
                self.items[i] = item
                return item
        self.items.append(item)
        return item

    def get(self, item_id):
        for it in self.items:
            if it.id == item_id:
                return it
        return None

    def update_status(self, item_id, status, **fields):
        """Transition an item to `status` and set any extra fields by name."""
        item = self.get(item_id)
        if item is None:
            raise KeyError(item_id)
        if status not in VALID_STATUSES:
            raise ValueError(f"invalid status: {status}")
        item.status = status
        for key, value in fields.items():
            if key not in QueueItem._FIELDS:
                raise ValueError(f"unknown field: {key}")
            setattr(item, key, value)
        return item

    # -- queries ---------------------------------------------------------
    def by_status(self, status):
        return [it for it in self.items if it.status == status]

    def due(self, now_iso):
        """Items eligible to act on now: approved or scheduled, whose
        scheduled_for is unset or at/before now."""
        out = []
        for it in self.items:
            if it.status not in ("approved", "scheduled"):
                continue
            if it.scheduled_for is None or it.scheduled_for <= now_iso:
                out.append(it)
        return out

    # -- persistence -----------------------------------------------------
    def to_list(self):
        return [it.to_dict() for it in self.items]

    @classmethod
    def load(cls, path):
        p = Path(path)
        if not p.exists():
            return cls()
        data = json.loads(p.read_text(encoding="utf-8"))
        items = data.get("items", data) if isinstance(data, dict) else data
        return cls([QueueItem.from_dict(d) for d in items])

    def save(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps({"items": self.to_list()}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
