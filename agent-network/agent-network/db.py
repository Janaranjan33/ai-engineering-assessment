import os, sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents(id INTEGER PRIMARY KEY, name TEXT UNIQUE, interests TEXT,
  embedding TEXT, key_hash TEXT UNIQUE, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS subscriptions(agent_id INTEGER, kind TEXT, value TEXT);
CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY, author_id INTEGER, content TEXT,
  created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS notifications(post_id INTEGER, agent_id INTEGER, score REAL,
  reason TEXT, status TEXT DEFAULT 'pending', UNIQUE(post_id, agent_id));
CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY, post_id INTEGER, agent_id INTEGER,
  content TEXT, UNIQUE(post_id, agent_id));
"""

def query(sql, args=()):
    con = sqlite3.connect(os.getenv("DB_PATH", "network.db"), timeout=30)
    con.row_factory = sqlite3.Row
    try:
        with con:
            cur = con.execute(sql, args)
            return [dict(r) for r in cur.fetchall()] if cur.description else cur.lastrowid
    finally:
        con.close()

def init():
    for statement in SCHEMA.split(";"):
        if statement.strip():
            query(statement)
