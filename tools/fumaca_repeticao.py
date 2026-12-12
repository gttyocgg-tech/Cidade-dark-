import os, sys, time, uuid
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
os.environ.setdefault("DB_PATH", "fumaca_rep.db")
from app import db, repeticao, office

db.init()
db.migrate()
office.seed()
cid = uuid.uuid4().hex[:10]
with db.conn() as c:
    c.execute("INSERT INTO channels(id,name,niche,refresh_token_enc,created_at)"
              " VALUES(?,?,?,?,?)", (cid, "T", "misterio", "x", time.time()))

ABERTURAS = ["Em 1974 selaram um poco com 212 metros e ninguem explicou por que.",
             "Em 1961 fecharam uma estacao no meio da montanha sem aviso.",
             "Um mapa de 1802 mostra um rio que nao existe mais."]

def semear(txt):
    jid = uuid.uuid4().hex[:10]
    with db.conn() as c:
        c.execute("INSERT INTO jobs(id,channel_id,topic,created_at) VALUES(?,?,?,?)",
                  (jid, cid, txt[:40], time.time()))
        c.execute("INSERT INTO tasks(id,job_id,agent_id,input,output,ts) VALUES(?,?,?,?,?,?)",
                  (uuid.uuid4().hex[:10], jid, "roteirista", "", txt + "\nlinha.", time.time()))

for a in ABERTURAS:
    semear(a)

falhas = 0
def ok(c, m):
    global falhas
    print(("  OK   " if c else "  FALHA") + f"  {m}")
    falhas += not c

ok(repeticao.checar(cid, ABERTURAS[0])[0], "identica")
ok(repeticao.checar(cid, "Em 1974 selaram um poco de 212 metros e ninguem disse por que.")[0],
   "parafraseada")
ok(not repeticao.checar(cid, "O mar recuou 400 metros em uma noite de 1998.")[0], "nova")
ok(repeticao.tema_usado(cid, ABERTURAS[1]) is not None, "tema repetido")
ok(repeticao.tema_usado(cid, "farol de ilha isolada") is None, "tema novo")

print("\nPASSOU" if not falhas else f"\n{falhas} FALHAS")
sys.exit(1 if falhas else 0)
