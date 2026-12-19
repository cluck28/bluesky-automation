"""The queue's SQLite database. All times are epoch seconds (UTC)."""

import os
import sqlite3
from contextlib import contextmanager
from typing import Dict, Iterator, List, Optional, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    caption TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL
        CHECK (state IN ('draft', 'queued', 'publishing', 'posted', 'failed')),
    position INTEGER NOT NULL DEFAULT 0,
    rkey TEXT,
    uri TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at INTEGER,
    slot_at INTEGER,
    error TEXT,
    posted_at INTEGER
);
CREATE TABLE IF NOT EXISTS slots (
    at INTEGER PRIMARY KEY,
    week TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'used', 'missed')),
    reason TEXT
);
CREATE TABLE IF NOT EXISTS history (
    uri TEXT PRIMARY KEY,
    posted_at INTEGER NOT NULL,
    video INTEGER NOT NULL,
    likes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS status (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Store:
    """Opens a connection per operation, so threads and containers can share the file."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with self.transaction() as db:
            for statement in SCHEMA.split(";"):
                db.execute(statement)
            # Databases from before slots had reasons.
            columns = [row["name"] for row in db.execute("PRAGMA table_info(slots)")]
            if "reason" not in columns:
                db.execute("ALTER TABLE slots ADD COLUMN reason TEXT")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            # IMMEDIATE takes the write lock up front, so a read followed by a
            # write can't interleave with the other container's.
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    # --- Posts ---

    def add_post(self, path: str, caption: str = "") -> int:
        caption = caption.strip()
        with self.transaction() as db:
            return db.execute(
                "INSERT INTO posts (path, caption, state, position) VALUES (?, ?, ?, ?)",
                (path, caption, "queued" if caption else "draft", _last(db) + 1),
            ).lastrowid

    def add_upload(self, path: str, caption: str = "") -> None:
        """Add a post for a newly uploaded file, unless it already has one."""
        caption = caption.strip()
        with self.transaction() as db:
            db.execute(
                "INSERT INTO posts (path, caption, state, position)"
                " SELECT ?, ?, ?, ?"
                " WHERE NOT EXISTS (SELECT 1 FROM posts WHERE path = ?)",
                (path, caption, "queued" if caption else "draft", _last(db) + 1, path),
            )

    def posts(self, *states: str) -> List[Dict]:
        marks = ",".join("?" * len(states))
        with self.transaction() as db:
            rows = db.execute(
                f"SELECT * FROM posts WHERE state IN ({marks}) ORDER BY position, id",
                states,
            )
            return [dict(row) for row in rows]

    def set_caption(self, post_id: int, caption: str) -> bool:
        """Adding a caption queues a draft; clearing one makes it a draft again."""
        caption = caption.strip()
        with self.transaction() as db:
            post = db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
            if not post or post["state"] not in ("draft", "queued", "failed"):
                return False
            state, position = post["state"], post["position"]
            if not caption:
                state = "draft"
            elif state == "draft":
                state, position = "queued", _last(db) + 1
            db.execute(
                "UPDATE posts SET caption = ?, state = ?, position = ? WHERE id = ?",
                (caption, state, position, post_id),
            )
            return True

    def reorder(self, post_ids: List[int]) -> None:
        """Put queued posts in this order; any not listed keep their order at the end."""
        with self.transaction() as db:
            queued = [
                row["id"]
                for row in db.execute(
                    "SELECT id FROM posts WHERE state = 'queued' ORDER BY position, id"
                )
            ]
            listed = [i for i in dict.fromkeys(post_ids) if i in queued]
            order = listed + [i for i in queued if i not in listed]
            for position, post_id in enumerate(order, start=1):
                db.execute(
                    "UPDATE posts SET position = ? WHERE id = ?", (position, post_id)
                )

    def remove(self, post_id: int) -> bool:
        with self.transaction() as db:
            return bool(
                db.execute(
                    "DELETE FROM posts WHERE id = ?"
                    " AND state IN ('draft', 'queued', 'failed')",
                    (post_id,),
                ).rowcount
            )

    def retry(self, post_id: int) -> bool:
        """Send a failed post to the front. It keeps its rkey, so it can't go out twice."""
        with self.transaction() as db:
            first = db.execute(
                "SELECT COALESCE(MIN(position), 0) FROM posts WHERE state = 'queued'"
            ).fetchone()[0]
            return bool(
                db.execute(
                    "UPDATE posts SET state = 'queued', position = ?, attempts = 0,"
                    " next_attempt_at = NULL, error = NULL"
                    " WHERE id = ? AND state = 'failed'",
                    (first - 1, post_id),
                ).rowcount
            )

    # --- Publishing ---

    def claim(self, slot_at: int, rkey: str, now: int, retry_in: int) -> Optional[Dict]:
        """Give an open slot to the first queued post and count its first attempt.

        Returns the post as it was before the claim: an rkey on it means an
        earlier attempt may already have reached Bluesky.
        """
        with self.transaction() as db:
            slot = db.execute(
                "SELECT 1 FROM slots WHERE at = ? AND state = 'open'", (slot_at,)
            ).fetchone()
            post = db.execute(
                "SELECT * FROM posts WHERE state = 'queued' ORDER BY position, id"
            ).fetchone()
            if not slot or not post:
                return None
            db.execute("UPDATE slots SET state = 'used' WHERE at = ?", (slot_at,))
            db.execute(
                "UPDATE posts SET state = 'publishing', attempts = 1, slot_at = ?,"
                " rkey = COALESCE(rkey, ?), next_attempt_at = ?, error = NULL"
                " WHERE id = ?",
                (slot_at, rkey, now + retry_in, post["id"]),
            )
            return dict(post)

    def get(self, post_id: int) -> Optional[Dict]:
        with self.transaction() as db:
            row = db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
            return dict(row) if row else None

    def count_attempt(self, post_id: int, next_attempt_at: int) -> None:
        with self.transaction() as db:
            db.execute(
                "UPDATE posts SET attempts = attempts + 1, next_attempt_at = ?"
                " WHERE id = ?",
                (next_attempt_at, post_id),
            )

    def note_error(self, post_id: int, error: str) -> None:
        with self.transaction() as db:
            db.execute("UPDATE posts SET error = ? WHERE id = ?", (error, post_id))

    def mark_posted(self, post_id: int, uri: str, now: int) -> None:
        with self.transaction() as db:
            db.execute(
                "UPDATE posts SET state = 'posted', uri = ?, posted_at = ?,"
                " next_attempt_at = NULL, error = NULL WHERE id = ?",
                (uri, now, post_id),
            )

    def mark_failed(self, post_id: int, error: str) -> None:
        with self.transaction() as db:
            db.execute(
                "UPDATE posts SET state = 'failed', error = ?, next_attempt_at = NULL"
                " WHERE id = ?",
                (error, post_id),
            )

    def requeue(self, post_id: int) -> None:
        """Return an unsent post whose slot is long gone to its place in the queue."""
        with self.transaction() as db:
            db.execute(
                "UPDATE posts SET state = 'queued', attempts = 0,"
                " next_attempt_at = NULL, slot_at = NULL WHERE id = ?",
                (post_id,),
            )

    # --- Slots ---

    def planned_through(self) -> str:
        """The Monday of the last week with slots picked, or '' if there is none."""
        with self.transaction() as db:
            return _planned_through(db)

    def add_week(self, week: str, slots: List[Tuple[int, str]]) -> None:
        """Save a week's slots (time, reason), unless that week is already planned."""
        with self.transaction() as db:
            if week > _planned_through(db):
                _insert_week(db, week, slots)

    def replan(
        self, settings: str, cutoff: int, weeks: Dict[str, List[Tuple[int, str]]]
    ) -> None:
        """Save settings and swap the open slots after cutoff for new ones, all at once."""
        with self.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO status VALUES ('settings', ?)", (settings,)
            )
            db.execute("DELETE FROM slots WHERE state = 'open' AND at > ?", (cutoff,))
            for week, slots in weeks.items():
                _insert_week(db, week, slots)

    def slots(self) -> List[Dict]:
        with self.transaction() as db:
            return [dict(row) for row in db.execute("SELECT * FROM slots ORDER BY at")]

    def open_slots(self) -> List[int]:
        return [slot["at"] for slot in self.slots() if slot["state"] == "open"]

    def miss_slot(self, at: int) -> None:
        with self.transaction() as db:
            db.execute(
                "UPDATE slots SET state = 'missed' WHERE at = ? AND state = 'open'",
                (at,),
            )

    # --- Past posts ---

    def replace_history(self, posts: List[Dict]) -> None:
        with self.transaction() as db:
            db.execute("DELETE FROM history")
            db.executemany(
                "INSERT OR REPLACE INTO history (uri, posted_at, video, likes)"
                " VALUES (:uri, :posted_at, :video, :likes)",
                posts,
            )

    def history(self) -> List[Dict]:
        with self.transaction() as db:
            return [dict(row) for row in db.execute("SELECT * FROM history")]

    # --- Status ---

    def set_status(self, key: str, value: Optional[str]) -> None:
        with self.transaction() as db:
            if value is None:
                db.execute("DELETE FROM status WHERE key = ?", (key,))
            else:
                db.execute("INSERT OR REPLACE INTO status VALUES (?, ?)", (key, value))

    def status(self, key: str) -> Optional[str]:
        with self.transaction() as db:
            row = db.execute(
                "SELECT value FROM status WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else None


def _planned_through(db: sqlite3.Connection) -> str:
    row = db.execute(
        "SELECT MAX(week) FROM (SELECT week FROM slots UNION ALL"
        " SELECT value FROM status WHERE key = 'planned_through')"
    ).fetchone()
    return row[0] or ""


def _insert_week(
    db: sqlite3.Connection, week: str, slots: List[Tuple[int, str]]
) -> None:
    db.executemany(
        "INSERT INTO slots (at, week, reason) VALUES (?, ?, ?)",
        [(at, week, reason) for at, reason in slots],
    )
    db.execute("INSERT OR REPLACE INTO status VALUES ('planned_through', ?)", (week,))


def _last(db: sqlite3.Connection) -> int:
    return db.execute("SELECT COALESCE(MAX(position), 0) FROM posts").fetchone()[0]
