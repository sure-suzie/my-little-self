"""Local profile and explicit, source-labeled memories."""

import re
import sqlite3
from contextlib import closing
from pathlib import Path


KINDS = {"childhood": "童年", "current": "当前自我", "shared": "共同互动"}
SOURCES = {
    "user_reported": "本人分享",
    "self_description": "自我描述",
    "feedback": "风格反馈",
    "ai_inference": "AI 推测",
    "ai_created": "AI 创作",
}
RECALL = {
    "childhood": re.compile(r"小时候.{0,18}(什么|哪些|哪件|喜欢|记得)|童年.{0,8}(回忆|什么|哪些)"),
    "current": re.compile(r"(最近|现在|目前).{0,18}(什么|哪些|哪件|记得)|近况.{0,8}(什么|记得)"),
    "shared": re.compile(r"(聊过|上次|之前聊|我们一起).{0,12}(什么|哪些|哪件|记得)"),
}
NONTERMS = {"什么", "怎么", "我的", "我最", "到我", "记得", "小时", "时候", "最近", "知道", "哪些", "现在", "开始"}


def terms(text):
    chunks = re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.lower())
    tokens = set()
    for chunk in chunks:
        if chunk.isascii():
            if len(chunk) > 1:
                tokens.add(chunk)
        else:
            tokens.update(chunk[index:index + 2] for index in range(len(chunk) - 1))
    return tokens - NONTERMS


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profile (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    name TEXT NOT NULL,
                    interests TEXT NOT NULL,
                    habits TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL CHECK (kind IN ('childhood', 'current', 'shared')),
                    text TEXT NOT NULL,
                    source TEXT NOT NULL CHECK (source IN (
                        'user_reported', 'self_description', 'feedback', 'ai_inference', 'ai_created'
                    )),
                    status TEXT NOT NULL CHECK (status IN ('confirmed', 'pending', 'creative')),
                    sensitive INTEGER NOT NULL CHECK (sensitive IN (0, 1)),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    UNIQUE(kind, text, source, sensitive)
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return closing(db)

    def profile(self):
        with self.connect() as db:
            row = db.execute("SELECT name, interests, habits FROM profile WHERE id = 1").fetchone()
        return dict(row) if row else None

    def save_profile(self, name, interests, habits, episode="", sensitive=False):
        with self.connect() as db, db:
            db.execute(
                """INSERT INTO profile (id, name, interests, habits) VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name, interests = excluded.interests, habits = excluded.habits""",
                (name.strip() or "小小的我", interests.strip(), habits.strip()),
            )
            if episode.strip():
                self.insert_memory(db, "childhood", episode, "user_reported", sensitive)

    def insert_memory(self, db, kind, text, source, sensitive):
        text = text.strip()
        if not text or kind not in KINDS or source not in SOURCES:
            raise ValueError("请填写内容和有效的记忆类型。")
        status = {"ai_inference": "pending", "ai_created": "creative"}.get(source, "confirmed")
        db.execute(
            "INSERT OR IGNORE INTO memories (kind, text, source, status, sensitive) VALUES (?, ?, ?, ?, ?)",
            (kind, text, source, status, int(sensitive)),
        )
        return db.execute(
            "SELECT id FROM memories WHERE kind = ? AND text = ? AND source = ? AND sensitive = ?",
            (kind, text, source, int(sensitive)),
        ).fetchone()["id"]

    def add_memory(self, kind, text, source="user_reported", sensitive=False):
        with self.connect() as db, db:
            return self.insert_memory(db, kind, text, source, sensitive)

    def memories(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM memories ORDER BY id DESC")]

    def update_memory(self, record_id, kind, text, sensitive):
        text = text.strip()
        if not text or kind not in KINDS:
            raise ValueError("请填写内容和有效的记忆类型。")
        try:
            with self.connect() as db, db:
                db.execute(
                    "UPDATE memories SET kind = ?, text = ?, sensitive = ? WHERE id = ?",
                    (kind, text, int(sensitive), record_id),
                )
        except sqlite3.IntegrityError as error:
            raise ValueError("已有内容相同的记忆。") from error

    def confirm_memory(self, record_id):
        with self.connect() as db, db:
            db.execute("UPDATE memories SET status = 'confirmed' WHERE id = ? AND status = 'pending'", (record_id,))

    def delete_memory(self, record_id):
        with self.connect() as db, db:
            db.execute("DELETE FROM memories WHERE id = ?", (record_id,))

    def context(self, question):
        requested_kinds = {kind for kind, pattern in RECALL.items() if pattern.search(question)}
        keywords = terms(question)
        with self.connect() as db:
            rows = db.execute(
                """SELECT id, kind, text, source FROM memories
                WHERE status = 'confirmed' AND sensitive = 0 ORDER BY id DESC"""
            ).fetchall()

        preferences, matches = [], []
        for row in rows:
            if row["source"] == "feedback":
                preferences.append(dict(row))
                continue
            score = len(keywords & terms(row["text"]))
            if score or row["kind"] in requested_kinds:
                matches.append((score, row["id"], dict(row)))
        matches.sort(reverse=True)
        return preferences[:2] + [match[2] for match in matches[:3]]
