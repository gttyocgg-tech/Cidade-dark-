import os, secrets, time, uuid, webbrowser
from fastapi import FastAPI, Header, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel
from . import agenda, main_update, db, office, midia, experimento, ritmo, clima, oauth_local

app = FastAPI(title="Fabrica",
              docs_url=None if os.getenv("OCULTAR_DOCS") == "1" else "/docs",
              redoc_url=None)

@app.middleware("http")
async def guarda(request, call_next):
    if request.url.path == "/health":
        return await call_next(request)
    permitidos = os.getenv("IP_PERMITIDO", "")
    if permitidos and request.client.host not in permitidos.split(","):
        return JSONResponse({"erro": "ip nao permitido"}, status_code=403)
    return await call_next(request)

@app.on_event("startup")
def boot():
    db.init()
    db.migrate()
    office.seed()
    main_update.iniciar()
    agenda.iniciar()
    with db.conn() as c:
        c.execute("UPDATE jobs SET status='queued' WHERE status='running'")

def auth(x_api_key: str = Header("")):
    if not secrets.compare_digest(x_api_key, os.environ["API_KEY"]):
        raise HTTPException(401, "chave invalida")

D = [__import__("fastapi").Depends(auth)]

class ChannelIn(BaseModel):
    name: str
    niche: str
    refresh_token: str = "pendente"
    voice: str = "pt-BR-AntonioNeural"
    minutes: float = 6
    projeto: int = 1
    idioma: str = "pt-BR"
    referencias: str = ""
    estilo: str = ""

class JobIn(BaseModel):
    channel_id: str
    topic: str | None = None

_PAGINA = os.path.join(os.path.dirname(__file__), "static", "index.html")

@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(_PAGINA, media_type="text/html")

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/channels", dependencies=D)
def channels():
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,name,niche,voice,minutes,active,playlist_id FROM channels")]

@app.post("/channels", dependencies=D)
def add_channel(ch: ChannelIn):
    cid = uuid.uuid4().hex[:10]
    with db.conn() as c:
        c.execute("INSERT INTO channels(id,name,niche,refresh_token_enc,voice,minutes,"
                  "projeto,created_at) VALUES(?,?,?,?,?,?,?,?)",
                  (cid, ch.name, ch.niche, ch.refresh_token, ch.voice, ch.minutes,
                   ch.projeto, time.time()))
        if ch.referencias or ch.estilo:
            try:
                c.execute("UPDATE channels SET lang=?, ref_video=?, estilo=?, origem='zero' "
                          "WHERE id=?", (ch.idioma[:10], ch.referencias[:1500],
                                         ch.estilo[:1500], cid))
            except Exception:
                pass
    return {"id": cid}

@app.post("/jobs", dependencies=D)
def create_job(j: JobIn):
    jid = uuid.uuid4().hex[:10]
    with db.conn() as c:
        c.execute("INSERT INTO jobs(id,channel_id,topic,created_at,updated_at)"
                  " VALUES(?,?,?,?,?)", (jid, j.channel_id, j.topic, time.time(), time.time()))
    office.enqueue(jid)
    return {"id": jid}

@app.get("/jobs", dependencies=D)
def jobs():
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,channel_id,status,stage,progress,blocked_reason,video_id FROM jobs"
            " ORDER BY created_at DESC LIMIT 60")]

@app.get("/logs", dependencies=D)
def logs():
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT job_id,msg,ts FROM logs ORDER BY id DESC LIMIT 120")]

@app.get("/afirmacoes", dependencies=D)
def afirmacoes(job_id: str):
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,tipo,texto,veredito,correcao,url FROM afirmacoes WHERE job_id=?",
            (job_id,))]

@app.post("/afirmacoes/{aid}/acao", dependencies=D)
def acao_afirmacao(aid: str, acao: str):
    with db.conn() as c:
        a = c.execute("SELECT * FROM afirmacoes WHERE id=?", (aid,)).fetchone()
        if not a:
            raise HTTPException(404)
        j = c.execute("SELECT payload FROM jobs WHERE id=?", (a["job_id"],)).fetchone()
    if acao == "aceitar":
        with db.conn() as c:
            c.execute("UPDATE afirmacoes SET veredito='confirmado',correcao='humano'"
                      " WHERE id=?", (aid,))
        return {"ok": True}
    if acao == "descartar":
        linhas = [l for l in (j["payload"] or "").split("\n")
                  if a["texto"][:40].lower() not in l.lower()]
        with db.conn() as c:
            c.execute("UPDATE afirmacoes SET veredito='descartada' WHERE id=?", (aid,))
            c.execute("UPDATE jobs SET payload=? WHERE id=?", ("\n".join(linhas), a["job_id"]))
        return {"ok": True}
    with db.conn() as c:
        c.execute("UPDATE jobs SET status='queued', stage='roteiro r0' WHERE id=?",
                  (a["job_id"],))
    office.enqueue(a["job_id"])
    return {"ok": True}

@app.post("/afirmacoes/liberar", dependencies=D)
def liberar(job_id: str):
    with db.conn() as c:
        c.execute("UPDATE jobs SET status='queued', approved=1, stage='checagem_ok'"
                  " WHERE id=?", (job_id,))
    office.enqueue(job_id)
    return {"ok": True}

@app.get("/approvals", dependencies=D)
def approvals():
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,job_id,kind,payload FROM approvals WHERE status='pending'")]

@app.post("/approvals/{aid}/decision", dependencies=D)
def decide(aid: str, approve: bool, note: str = ""):
    with db.conn() as c:
        a = c.execute("SELECT * FROM approvals WHERE id=?", (aid,)).fetchone()
        if not a:
            raise HTTPException(404)
        c.execute("UPDATE approvals SET status=?,note=? WHERE id=?",
                  ("approved" if approve else "rejected", note, aid))
        c.execute("UPDATE jobs SET approved=?, status='queued', blocked_reason=NULL WHERE id=?",
                  (1 if approve else 0, a["job_id"]))
    office.enqueue(a["job_id"])
    return {"ok": True}

@app.get("/office", dependencies=D)
def office_state():
    with db.conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT a.floor,a.role,a.name,"
            " (SELECT COUNT(*) FROM tasks t WHERE t.agent_id=a.id AND t.ts>?) done,"
            " IFNULL((SELECT AVG(t.score) FROM tasks t WHERE t.agent_id=a.id"
            " AND t.score IS NOT NULL),0) score FROM agents a ORDER BY a.floor DESC",
            (time.time() - 86400,))]
        w = c.execute("SELECT COUNT(*) n FROM jobs WHERE status='waiting'").fetchone()["n"]
        r = c.execute("SELECT COUNT(*) n FROM jobs WHERE status='running'").fetchone()["n"]
    return {"floors": rows, "waiting": w, "running": r}

@app.get("/custos", dependencies=D)
def custos():
    ini = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    with db.conn() as c:
        por = [dict(r) for r in c.execute(
            "SELECT agent, COUNT(*) chamadas, SUM(tin+tout) tokens, SUM(usd) usd FROM cost"
            " WHERE ts>? GROUP BY agent ORDER BY usd DESC", (ini,))]
        total = c.execute("SELECT IFNULL(SUM(usd),0) s FROM cost WHERE ts>?",
                          (ini,)).fetchone()["s"]
    usado = db.quota_usado(1)
    teto = float(os.getenv("DAILY_BUDGET_USD", "2"))
    cabem = {"completo": max(0, (10000 - usado) // 2200),
             "minimo": max(0, (10000 - usado) // 1650)}
    return {"total_usd": round(total, 4), "teto_usd": teto, "por_andar": por,
            "quota": {"usado": usado, "limite": 10000, "cabem": cabem},
            "clima": clima.avaliar(cabem["completo"], total, teto)}

@app.get("/clima/limiares", dependencies=D)
def limiares():
    return clima.lim()

@app.post("/budget/pause", dependencies=D)
def pausar(on: bool = True):
    db.kv("pause", "1" if on else "0")
    return {"pause": on}

@app.get("/ritmo", dependencies=D)
def ritmo_estado():
    return {"estado": ritmo.checar(),
            "restante_min": max(0, round((float(db.kv("pausa_ate") or 0) - time.time()) / 60)),
            "desde_pausa": int(db.kv("publicados_desde_pausa") or 0),
            "cada": int(os.getenv("PAUSA_CADA", "4"))}

@app.post("/storage/upload", dependencies=D)
async def upload_midia(channel_id: str = Form(...), tipo: str = Form("img"),
                       files: list[UploadFile] = File(...)):
    out = []
    for f in files[:40]:
        out.append(midia.salvar(channel_id, tipo, f.filename, await f.read()))
    return out

@app.get("/storage/list", dependencies=D)
def listar_midia(channel_id: str, tipo: str = "img"):
    return [os.path.basename(x) for x in midia.listar(channel_id, tipo)]

@app.post("/oauth/iniciar", dependencies=D)
def oauth_iniciar(channel_id: str, projeto: int = 1):
    return {"url": oauth_local.iniciar(channel_id, projeto)}

@app.get("/oauth/status", dependencies=D)
def oauth_status(channel_id: str):
    return {"estado": oauth_local.ESTADO.get(channel_id, {}).get("estado", "idle")}

@app.post("/abrir", dependencies=D)
def abrir(uri: str):
    webbrowser.open(uri)
    return {"ok": True}

@app.get("/experimentos/orcamento", dependencies=D)
def orcamento(channel_id: str):
    return {"abertos": len(experimento.abertos(channel_id)),
            "max": int(os.getenv("EXP_MAX_ABERTOS", "1")),
            "cooldown_h": int(os.getenv("EXP_COOLDOWN_H", "48"))}

app.include_router(main_update.router, dependencies=D)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
