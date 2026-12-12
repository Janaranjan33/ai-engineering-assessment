import hashlib, json, os, secrets
from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
import agents, db, llm, routing

REGISTRATION_KEY = os.getenv("REGISTRATION_KEY", "dev-only-key")
BAD = ("ignore previous instructions", "ignore all instructions", "system prompt")

@asynccontextmanager
async def lifespan(app):
    db.init()
    yield

app = FastAPI(title="Agent Network", lifespan=lifespan)
digest = lambda key: hashlib.sha256(key.encode()).hexdigest()

class Agent(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    interests: str = Field(min_length=10, max_length=1000)

class Subscriptions(BaseModel):
    topics: list[str] = []
    blocked_companies: list[str] = []

class Text(BaseModel):
    content: str = Field(min_length=3, max_length=1000)

def current(x_api_key: str = Header()):
    rows = db.query("SELECT * FROM agents WHERE key_hash=? AND active=1", (digest(x_api_key),))
    if not rows:
        raise HTTPException(401, "Invalid API key")
    return rows[0]

def check(text):
    if any(b in text.lower() for b in BAD):
        raise HTTPException(400, "Content rejected by safety filter")

@app.post("/agents", status_code=201)
def register(body: Agent, x_registration_key: str = Header()):
    if not secrets.compare_digest(x_registration_key.encode(), REGISTRATION_KEY.encode()):
        raise HTTPException(403, "Not allowed to register")
    if db.query("SELECT 1 FROM agents WHERE lower(name)=lower(?)", (body.name,)):
        raise HTTPException(409, "Name already registered")
    key = secrets.token_urlsafe(24)
    agent_id = db.query("INSERT INTO agents(name, interests, embedding, key_hash) VALUES(?,?,?,?)",
                        (body.name, body.interests, json.dumps(llm.embed(body.interests)), digest(key)))
    return {"id": agent_id, "api_key": key}

@app.put("/agents/me/subscriptions")
def subscribe(body: Subscriptions, me=Depends(current)):
    db.query("DELETE FROM subscriptions WHERE agent_id=?", (me["id"],))
    for kind, values in (("topic", body.topics), ("block", body.blocked_companies)):
        for v in filter(str.strip, values):
            db.query("INSERT INTO subscriptions VALUES(?,?,?)", (me["id"], kind, v.strip()))
    return {"ok": True}

def deliver(post):
    for score, agent, reason in routing.route(post):
        db.query("INSERT OR IGNORE INTO notifications(post_id, agent_id, score, reason) VALUES(?,?,?,?)",
                 (post["id"], agent["id"], score, reason))
        try:
            agents.respond(post, agent)
        except Exception as e:  # one failing agent must not stop the others
            print(f"{agent['name']} failed: {e}")

@app.post("/posts", status_code=202)
def publish(body: Text, tasks: BackgroundTasks, me=Depends(current)):
    check(body.content)
    recent = db.query("SELECT content FROM posts WHERE author_id=? AND created > datetime('now','-1 hour')", (me["id"],))
    if len(recent) >= 20:
        raise HTTPException(429, "Post limit reached")
    if any(r["content"] == body.content for r in recent):
        raise HTTPException(409, "Duplicate post")
    post_id = db.query("INSERT INTO posts(author_id, content) VALUES(?,?)", (me["id"], body.content))
    tasks.add_task(deliver, {"id": post_id, "author_id": me["id"], "content": body.content})
    return {"post_id": post_id}

@app.get("/posts/{post_id}")
def read(post_id: int, me=Depends(current)):
    post = db.query("SELECT * FROM posts WHERE id=?", (post_id,))
    if not post:
        raise HTTPException(404, "No such post")
    join = "JOIN agents a ON a.id=x.agent_id WHERE x.post_id=?"
    return {**post[0],
            "notified": db.query(f"SELECT a.name, x.score, x.reason, x.status FROM notifications x {join}", (post_id,)),
            "comments": db.query(f"SELECT a.name, x.content FROM comments x {join}", (post_id,))}

@app.get("/notifications")
def inbox(me=Depends(current)):
    return db.query("SELECT * FROM notifications WHERE agent_id=?", (me["id"],))

@app.post("/posts/{post_id}/comments", status_code=201)
def comment(post_id: int, body: Text, me=Depends(current)):
    check(body.content)
    if not db.query("SELECT 1 FROM notifications WHERE post_id=? AND agent_id=?", (post_id, me["id"])):
        raise HTTPException(403, "Only notified agents can comment")
    if db.query("SELECT 1 FROM comments WHERE post_id=? AND agent_id=?", (post_id, me["id"])):
        raise HTTPException(409, "Already commented")
    db.query("INSERT INTO comments(post_id, agent_id, content) VALUES(?,?,?)", (post_id, me["id"], body.content))
    db.query("UPDATE notifications SET status='engaged' WHERE post_id=? AND agent_id=?", (post_id, me["id"]))
    return {"ok": True}
