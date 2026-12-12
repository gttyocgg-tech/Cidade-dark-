import os, sys, time, uuid
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
os.environ.setdefault("MODO_SECO", "1")
os.environ.setdefault("USE_VIDEO", "0")
os.environ.setdefault("DB_PATH", "e2e.db")
os.environ.setdefault("SEM_NOTIFICAR", "1")

from app import db, office

db.init()
db.migrate()
office.seed()
cid, jid = uuid.uuid4().hex[:10], uuid.uuid4().hex[:10]
with db.conn() as c:
    c.execute("INSERT INTO channels(id,name,niche,refresh_token_enc,created_at)"
              " VALUES(?,?,?,?,?)", (cid, "TESTE", "misterio", "x", time.time()))
    c.execute("INSERT INTO jobs(id,channel_id,topic,created_at,updated_at)"
              " VALUES(?,?,?,?,?)", (jid, cid, "farol abandonado", time.time(), time.time()))
office.run(jid)
with db.conn() as c:
    j = c.execute("SELECT status,stage,error FROM jobs WHERE id=?", (jid,)).fetchone()
    log = [r["msg"] for r in c.execute("SELECT msg FROM logs WHERE job_id=?", (jid,))]
print("status:", j["status"], "| etapa:", j["stage"], "| erro:", j["error"])
print("log:", " > ".join(log))
w = os.path.join(os.getenv("WORK_DIR", "work"), jid)
print("artefatos:", os.listdir(w) if os.path.isdir(w) else "nenhum")
