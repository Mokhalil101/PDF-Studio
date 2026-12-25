"""SQLite storage. A connection is opened per call so processes and threads can share the file."""
import sqlite3
from contextlib import contextmanager

from config.settings import data_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, operation TEXT, source TEXT, output TEXT,
  created TEXT DEFAULT (datetime('now','localtime')), status TEXT, duration REAL, error TEXT);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, path TEXT UNIQUE, name TEXT, folder TEXT DEFAULT '',
  category TEXT DEFAULT '', favorite INTEGER DEFAULT 0, size INTEGER, pages INTEGER, sha256 TEXT,
  added TEXT DEFAULT (datetime('now','localtime')), opened TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS doc_text USING fts5(body, doc_id UNINDEXED);
CREATE TABLE IF NOT EXISTS workflows(id INTEGER PRIMARY KEY, name TEXT, steps TEXT);
CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, title TEXT, files TEXT,
  created TEXT DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, chat_id INTEGER REFERENCES chats(id) ON DELETE CASCADE,
  role TEXT, content TEXT, citations TEXT DEFAULT '[]');
"""


class Database:
    def __init__(self, path=None):
        self.path = str(path or data_dir() / "pdfstudio.db")
        with self.connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            with con:
                yield con
        finally:
            con.close()

    def query(self, sql, args=()):
        with self.connect() as con:
            return [dict(r) for r in con.execute(sql, args)]

    def execute(self, sql, args=()):
        with self.connect() as con:
            return con.execute(sql, args).lastrowid
