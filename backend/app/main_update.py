import asyncio, csv, io, json, os, secrets, time, uuid
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from . import (segredos, db, office, yt, busca, yt_api, saude, prefeitura, clima, oauth_local)
from .security import encrypt, decrypt
from .schema_extra import migrate_extra

router = APIRouter()
D = [Depends(lambda: None)]

def iniciar():
    migrate_extra()
    segredos.carregar()
    with db.conn() as c:
        c.execute("UPDATE pronto SET estado='estoque' WHERE estado='postando'")

class PostIn(BaseModel):
    privacidade: str = "private"
    quando: str | None = None
    titulo: str | None = None
    descricao: str | None = None
    fixar: bool = False

def _canal_de(pid):
    with db.conn() as c:
        r = c.execute("SELECT channel_id FROM pronto WHERE id=?", (pid,)).fetchone()
    if not r:
        raise HTTPException(404)
    return r["channel_id"]

def _ferias(cid=None):
    return db.kv("ferias") == "1" or (cid and db.kv(f"ferias:{cid}") == "1")

def _reservar(pid):
    with db.conn() as c:
        return c.execute("UPDATE pronto SET estado='postando' WHERE id=? AND estado='estoque'",
                         (pid,)).rowcount == 1

def postar(pid, cid, priv, quando, titulo=None, desc=None):
    if _ferias(cid):
        raise HTTPException(409, "modo ferias")
    if not _reservar(pid):
        raise HTTPException(409, "ja esta sendo postado")
    try:
        with db.conn() as c:
            p = c.execute("SELECT * FROM pronto WHERE id=?", (pid,)).fetchone()
            ch = c.execute("SELECT * FROM channels WHERE id=?", (cid,)).fetchone()
        if not ch["refresh_token_enc"]:
            raise HTTPException(400, "canal sem conta")
        if not db.quota_take(2200, ch["projeto"] or 1):
            raise HTTPException(429, "quota esgotada")
        meta = json.loads(p["meta"])
        vid = yt.upload(ch, p["arquivo"], titulo or meta["title"], desc or meta["desc"],
                        meta["tags"], publish_at=quando)
        for fn in (lambda: yt.thumb(ch, vid, p["thumb"]),
                   lambda: yt.legenda(ch, vid, p["arquivo"].replace("video.mp4", "sub.srt")),
                   lambda: yt.playlist_add(ch, vid),
                   lambda: yt.comentar(ch, vid, meta.get("comentario", ""))):
            try:
                fn()
            except Exception:
                pass
        with db.conn() as c:
            c.execute("UPDATE pronto SET estado=?,video_id=? WHERE id=?",
                      ("agendado" if quando else "postado", vid, pid))
        return vid
    except Exception:
        with db.conn() as c:
            c.execute("UPDATE pronto SET estado='estoque' WHERE id=?", (pid,))
        raise

@router.get("/amaze")
def amaze(canal: str | None = None):
    with db.conn() as c:
        q = ("SELECT p.id,p.channel_id,c.name canal,p.meta,p.estado,p.video_id,p.ts,p.arquivo,p.thumb"
             " FROM pronto p JOIN channels c ON c.id=p.channel_id"
             + (" WHERE p.channel_id=?" if canal else "") + " ORDER BY p.ts DESC LIMIT 120")
        itens = [dict(r) for r in c.execute(q, (canal,) if canal else ())]
        prefs = {r["channel_id"]: dict(r) for r in c.execute("SELECT * FROM prefs")}
    for i in itens:
        i["meta"] = json.loads(i["meta"])
        falta = []
        if not os.path.exists(i["thumb"]):
            falta.append("capa")
        if not i["meta"].get("title"):
            falta.append("titulo")
        if len(i["meta"].get("desc", "")) < 80:
            falta.append("descricao")
        if not os.path.exists(i["arquivo"].replace("video.mp4", "sub.srt")):
            falta.append("legenda")
        i["falta"] = falta
        i["dias"] = int((time.time() - (i["ts"] or 0)) / 86400)
    itens.sort(key=lambda x: (-x["dias"], -x["ts"]))
    return {"itens": itens, "prefs": prefs, "parados": sum(1 for i in itens if i["dias"] >= 14),
            "ferias": db.kv("ferias") == "1"}

@router.get("/amaze/contas")
def contas():
    with db.conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT id,name,niche,refresh_token_enc IS NOT NULL conectado FROM channels")]
        prefs = {r["channel_id"]: dict(r) for r in c.execute("SELECT * FROM prefs")}
    for r in rows:
        r["prefs"] = prefs.get(r["id"], {"privacidade": "private", "hora": "11:00",
                                         "auto": 0, "intervalo_min": 120,
                                         "janela": "11:00,17:00,21:00"})
    return rows

@router.post("/amaze/prefs")
def prefs(channel_id: str, privacidade: str = "private", hora: str = "11:00",
          auto: bool = False):
    with db.conn() as c:
        c.execute("INSERT OR IGNORE INTO prefs(channel_id) VALUES(?)", (channel_id,))
        c.execute("UPDATE prefs SET privacidade=?,hora=?,auto=?,atualizado=? WHERE channel_id=?",
                  (privacidade, hora, int(auto), time.time(), channel_id))
    return {"ok": True}

@router.post("/amaze/cadencia")
def cadencia(channel_id: str, intervalo_min: int = 120, janela: str = "11:00,17:00,21:00"):
    horas = [h.strip() for h in janela.split(",") if ":" in h][:6]
    with db.conn() as c:
        c.execute("INSERT OR IGNORE INTO prefs(channel_id) VALUES(?)", (channel_id,))
        c.execute("UPDATE prefs SET intervalo_min=?,janela=?,atualizado=? WHERE channel_id=?",
                  (max(15, intervalo_min), ",".join(horas) or "11:00", time.time(), channel_id))
    return {"ok": True}

@router.post("/amaze/{pid}/postar")
def postar_agora(pid: str, d: PostIn):
    cid = _canal_de(pid)
    vid = postar(pid, cid, d.privacidade, d.quando, d.titulo, d.descricao)
    if d.fixar:
        prefs(cid, d.privacidade)
    return {"video": vid}

@router.post("/amaze/{pid}/descartar")
def descartar(pid: str):
    with db.conn() as c:
        c.execute("UPDATE pronto SET estado='descartado' WHERE id=?", (pid,))
    return {"ok": True}

@router.post("/amaze/ferias")
async def ferias(on: bool, canal: str | None = None):
    db.kv(f"ferias:{canal}" if canal else "ferias", "1" if on else "0")
    if not on:
        return {"ferias": False}
    with db.conn() as c:
        q = ("SELECT p.id,p.video_id,p.channel_id FROM pronto p WHERE p.estado='agendado'"
             + (" AND p.channel_id=?" if canal else ""))
        itens = [dict(r) for r in c.execute(q, (canal,) if canal else ())]
        for i in itens:
            ch = c.execute("SELECT * FROM channels WHERE id=?", (i["channel_id"],)).fetchone()
            try:
                await asyncio.to_thread(yt.status, ch, i["video_id"], "private")
            except Exception:
                pass
            c.execute("UPDATE pronto SET estado='estoque',video_id=NULL WHERE id=?", (i["id"],))
    return {"ferias": True, "devolvidos": len(itens)}

@router.post("/amaze/reagendar")
async def reagendar(canal: str | None = None, intervalo_min: int = 120):
    from datetime import datetime, timedelta
    with db.conn() as c:
        q = ("SELECT p.id,p.channel_id FROM pronto p WHERE p.estado='estoque'"
             + (" AND p.channel_id=?" if canal else "") + " ORDER BY p.ts")
        itens = [dict(r) for r in c.execute(q, (canal,) if canal else ())]
    if not itens:
        return {"agendados": []}
    agora, janelas = datetime.now(), []
    for d in range(0, 14):
        for h in os.getenv("PUBLISH_WINDOW", "11:00,17:00,21:00").split(","):
            if ":" not in h:
                continue
            hh, mm = map(int, h.strip().split(":"))
            t = (agora + timedelta(days=d)).replace(hour=hh, minute=mm, second=0, microsecond=0)
            if t > agora + timedelta(minutes=15):
                janelas.append(t)
    janelas.sort()
    out, j = [], 0
    for i in itens:
        if j >= len(janelas):
            break
        quando = janelas[j]
        j += 1
        if j < len(janelas) and (janelas[j] - quando).total_seconds() < intervalo_min * 60:
            j += 1
        iso = (quando - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        try:
            vid = await asyncio.to_thread(postar, i["id"], i["channel_id"], "private", iso)
            out.append({"id": i["id"], "quando": quando.isoformat(), "video": vid})
        except HTTPException as e:
            out.append({"id": i["id"], "erro": e.detail})
    return {"agendados": out, "restantes": len(itens) - len(out)}

@router.post("/amaze/programar")
async def programar(channel_id: str, quantos: int = 3):
    from datetime import datetime, timedelta
    with db.conn() as c:
        p = c.execute("SELECT janela,intervalo_min FROM prefs WHERE channel_id=?",
                      (channel_id,)).fetchone()
        fila = [dict(r) for r in c.execute(
            "SELECT id FROM pronto WHERE channel_id=? AND estado='estoque' ORDER BY ts LIMIT ?",
            (channel_id, quantos))]
    horas = (p["janela"] if p and p["janela"] else os.getenv("PUBLISH_WINDOW")).split(",")
    intervalo = p["intervalo_min"] if p else 120
    agora, janelas = datetime.now(), []
    for d in range(0, 7):
        for h in horas:
            if ":" not in h:
                continue
            hh, mm = map(int, h.strip().split(":"))
            t = (agora + timedelta(days=d)).replace(hour=hh, minute=mm, second=0, microsecond=0)
            if t > agora + timedelta(minutes=15):
                janelas.append(t)
    janelas.sort()
    out, j, ultimo = [], 0, agora
    for item in fila:
        while j < len(janelas) - 1 and (janelas[j] - ultimo).total_seconds() < intervalo * 60:
            j += 1
        if j >= len(janelas):
            break
        t = janelas[j]
        j += 1
        ultimo = t
        iso = (t - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        try:
            vid = await asyncio.to_thread(postar, item["id"], channel_id, "private", iso)
            out.append({"id": item["id"], "quando": t.isoformat(), "video": vid})
        except HTTPException as e:
            out.append({"erro": e.detail})
            break
    return {"programados": [o for o in out if "quando" in o], "restantes": len(fila) - len(out)}

@router.get("/amaze/historico")
def historico(canal: str, limite: int = 60):
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,estado,video_id,ts,json_extract(meta,'$.title') titulo FROM pronto"
            " WHERE channel_id=? AND estado<>'estoque' ORDER BY ts DESC LIMIT ?",
            (canal, limite))]

@router.get("/amaze/estoque.csv")
def estoque_csv(canal: str | None = None):
    d = amaze(canal)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["canal", "id", "estado", "dias_parado", "titulo", "falta", "video_id"])
    for i in d["itens"]:
        w.writerow([i["canal"], i["id"], i["estado"], i["dias"],
                    (i["meta"].get("title") or "").replace(";", ","),
                    ",".join(i["falta"]), i.get("video_id") or ""])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="estoque.csv"'})

@router.get("/amaze/semana")
def semana(canal: str | None = None):
    ini = time.time() - 7 * 86400
    with db.conn() as c:
        q = ("SELECT channel_id,estado,COUNT(*) n,IFNULL(SUM(views),0) v FROM pronto"
             " WHERE ts>?" + (" AND channel_id=?" if canal else "") + " GROUP BY channel_id,estado")
        rows = [dict(r) for r in c.execute(q, (ini, canal) if canal else (ini,))]
    r = {}
    for x in rows:
        e = r.setdefault(x["channel_id"], {"postado": 0, "agendado": 0, "descartado": 0,
                                           "estoque": 0, "views": 0})
        e[x["estado"]] = x["n"]
        e["views"] += x["v"]
    for cid, e in r.items():
        p = e["postado"] or 0
        e["views_por_video"] = round(e["views"] / p) if p else 0
        e["taxa_postagem"] = round(p / max(sum(e[k] for k in
            ("postado", "agendado", "estoque", "descartado")), 1) * 100)
    return r

@router.get("/amaze/serie")
def serie(semanas: int = 8):
    with db.conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT k,v FROM kv WHERE k LIKE 'semana:%' ORDER BY k DESC LIMIT ?", (semanas,))]
    out = []
    for r in rows:
        try:
            res = json.loads(r["v"])
        except Exception:
            continue
        p = sum(e.get("postado", 0) for e in res.values())
        t = sum(sum(e.get(k, 0) for k in ("postado", "agendado", "estoque", "descartado"))
                for e in res.values())
        out.append({"semana": r["k"].split(":")[1], "taxa": round(p / max(t, 1) * 100),
                    "postados": p, "views": sum(e.get("views", 0) for e in res.values())})
    for i, x in enumerate(out):
        j = [y["taxa"] for y in out[max(0, i - 2):i + 1]]
        x["tendencia"] = round(sum(j) / len(j), 1)
    queda = len(out) >= 3 and out[-1]["tendencia"] < out[0]["tendencia"] - 8
    return {"serie": list(reversed(out)), "queda": queda}

@router.get("/amaze/serie.csv")
def serie_csv():
    d = serie()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["semana", "postados", "views", "taxa", "tendencia"])
    for x in d["serie"]:
        w.writerow([x["semana"], x["postados"], x["views"], x["taxa"], x["tendencia"]])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="serie.csv"'})

@router.post("/amaze/sync")
def sync_views():
    import subprocess
    with db.conn() as c:
        itens = [dict(r) for r in c.execute(
            "SELECT id,video_id FROM pronto WHERE video_id IS NOT NULL")]
    n = 0
    for i in itens:
        try:
            r = subprocess.run(["yt-dlp", "--skip-download", "-J",
                                f"https://youtu.be/{i['video_id']}"],
                               capture_output=True, text=True, timeout=60)
            v = json.loads(r.stdout).get("view_count") or 0
            with db.conn() as c:
                c.execute("UPDATE pronto SET views=?,sync_ts=? WHERE id=?", (v, time.time(), i["id"]))
            n += 1
        except Exception:
            pass
    return {"atualizados": n}

@router.get("/prefeitura/{jid}")
def prefeitura_ver(jid: str):
    return prefeitura.resumo(jid)

@router.post("/achados/{aid}/reparar")
def reparar(aid: str):
    with db.conn() as c:
        a = c.execute("SELECT * FROM achados WHERE id=?", (aid,)).fetchone()
        if not a:
            raise HTTPException(404)
        c.execute("UPDATE achados SET estado='reparando' WHERE id=?", (aid,))
        c.execute("UPDATE jobs SET status='queued', stage=? WHERE id=?",
                  (f"reparo {a['agente']}", a["job_id"]))
    office.enqueue(a["job_id"])
    return {"ok": True}

@router.post("/achados/{aid}/ignorar")
def ignorar(aid: str, nota: str = ""):
    with db.conn() as c:
        c.execute("UPDATE achados SET estado='ignorado' WHERE id=?", (aid,))
        a = c.execute("SELECT job_id FROM achados WHERE id=?", (aid,)).fetchone()
    db.log(a["job_id"], f"achado {aid} ignorado: {nota}")
    return {"ok": True}

@router.get("/saude")
def saude_ver():
    d = saude.calcular()
    d["nivel"] = "critico" if d["nota"] < 50 else "atencao" if d["nota"] < 80 else "ok"
    db.kv(f"saude:{time.strftime('%Y-%m-%d')}", str(d["nota"]))
    return d

@router.get("/saude/serie")
def saude_serie(dias: int = 14):
    with db.conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT k,v FROM kv WHERE k LIKE 'saude:%' ORDER BY k DESC LIMIT ?", (dias,))]
    return list(reversed([{"dia": r["k"].split(":")[1], "nota": int(r["v"])} for r in rows]))

@router.get("/comparar")
def comparar(ordenar: str = "taxa"):
    d = saude.calcular()
    with db.conn() as c:
        views = {r["channel_id"]: r["v"] for r in c.execute(
            "SELECT channel_id,IFNULL(SUM(views),0) v FROM pronto WHERE estado='postado'"
            " AND ts>? GROUP BY channel_id", (time.time() - 7 * 86400,))}
        nomes = {r["id"]: r["name"] for r in c.execute("SELECT id,name FROM channels")}
    for x in d["canais"]:
        x["nome"] = nomes.get(x["canal"], x["canal"])
        x["views"] = views.get(x["canal"], 0)
        x["views_por_video"] = round(x["views"] / x["postado"]) if x["postado"] else 0
    k = {"taxa": lambda x: -x["taxa"], "views": lambda x: -x["views"],
         "estoque": lambda x: -x["estoque"]}
    return sorted(d["canais"], key=k.get(ordenar, k["taxa"]))

class SegredoIn(BaseModel):
    nome: str
    valor: str

@router.get("/segredos")
def segredos_estado():
    return segredos.estado()

@router.post("/segredos")
def segredos_salvar(d: SegredoIn):
    v = d.valor.strip()
    import re, unicodedata
    n = unicodedata.normalize("NFKD", d.nome).encode("ascii", "ignore").decode()
    d.nome = re.sub(r"[^A-Z0-9]+", "_", n.upper()).strip("_")
    if not segredos.nome_ok(d.nome) or d.nome in segredos.CUSTOM:
        raise HTTPException(400, "digite um nome para a chave (letras e números)")
    if len(v) < 6 or len(v) > 500 or any(ch.isspace() for ch in v):
        raise HTTPException(400, "escolha a chave e cole o valor completo, sem espacos")
    segredos.salvar(d.nome, v)
    return {"ok": True}

class CustomIn(BaseModel):
    url: str
    modelo: str
    chave: str

@router.get("/ia/custom")
def ia_custom():
    return {"url": os.getenv("CUSTOM_LLM_URL", ""), "modelo": os.getenv("CUSTOM_LLM_MODEL", ""),
            "chave": bool(os.getenv("CUSTOM_LLM_KEY"))}

@router.post("/ia/custom")
def ia_custom_salvar(d: CustomIn):
    u, m, k = d.url.strip(), d.modelo.strip(), d.chave.strip()
    if not u.startswith("https://") or len(u) > 200 or any(c.isspace() for c in u):
        raise HTTPException(400, "o endereço deve começar com https://")
    if not m or len(m) > 120 or any(c.isspace() for c in m):
        raise HTTPException(400, "digite o nome do modelo, sem espaços")
    if len(k) < 6 or len(k) > 500 or any(c.isspace() for c in k):
        raise HTTPException(400, "cole a chave completa, sem espaços")
    segredos.salvar("CUSTOM_LLM_URL", u)
    segredos.salvar("CUSTOM_LLM_MODEL", m)
    segredos.salvar("CUSTOM_LLM_KEY", k)
    return {"ok": True}

@router.post("/ia/testar")
async def ia_testar():
    from . import roteador
    prov = [n for n, *_ in roteador._provs()]
    if not prov:
        return {"ok": False, "msg": "nenhuma IA de texto configurada ainda"}
    t0 = time.time()
    try:
        r = await roteador.chamar("Responda só: ok", "Responda de forma curta.", max_tokens=20)
        return {"ok": True, "msg": f"funcionou ({round(time.time()-t0, 1)} s): {r[:60]}"}
    except Exception as e:
        return {"ok": False, "msg": "falhou: " + str(e)[:200]}

@router.delete("/ia/custom")
def ia_custom_apagar():
    for n in segredos.CUSTOM:
        segredos.apagar(n)
    return {"ok": True}

@router.delete("/segredos/{nome}")
def segredos_apagar(nome: str):
    if not segredos.nome_ok(nome) or nome in segredos.CUSTOM:
        raise HTTPException(404, "chave desconhecida")
    segredos.apagar(nome)
    return {"ok": True}

@router.get("/yt/keys")
def chaves():
    with db.conn() as c:
        return [{"id": r["id"], "nome": r["nome"], "usado": r["usado"], "ativa": bool(r["ativo"]),
                 "cooldown": r["cool_ate"] > time.time()}
                for r in c.execute("SELECT * FROM yt_keys")]

class ChaveIn(BaseModel):
    nome: str
    chave: str

@router.post("/yt/keys")
def nova_chave(d: ChaveIn):
    nome, chave = d.nome.strip(), d.chave.strip()
    if not nome or len(nome) > 60 or len(chave) < 10:
        raise HTTPException(400, "informe um nome e a chave completa")
    with db.conn() as c:
        c.execute("INSERT INTO yt_keys(id,nome,key_enc,dia) VALUES(?,?,?,?)",
                  (uuid.uuid4().hex[:8], nome, encrypt(chave), time.strftime("%Y-%m-%d")))
    return {"ok": True}

@router.delete("/yt/keys/{kid}")
def revogar_chave(kid: str):
    with db.conn() as c:
        c.execute("UPDATE yt_keys SET ativo=0 WHERE id=?", (kid,))
    return {"ok": True}

@router.get("/busca")
async def buscar(q: str, tipo: str = "canal", idioma: str = "pt", min_ins: int = 0,
                 max_ins: int | None = None, min_vpd: int = 0, dias: int = 180,
                 monet: str | None = None, ordenar: str = "score", token: str | None = None):
    try:
        if tipo == "video":
            return await busca.videos(q, idioma, dias, token=token)
        return await busca.canais(q, idioma, min_ins, max_ins, min_vpd, dias, monet,
                                  ordenar, token=token)
    except yt_api.SemChave as e:
        return JSONResponse({"erro": str(e)}, status_code=503)

@router.get("/mcp/estado")
def mcp_estado():
    with db.conn() as c:
        toks = [{"id": r["id"], "nome": r["nome"], "ativo": bool(r["ativo"]), "usos": r["usos"]}
                for r in c.execute("SELECT * FROM mcp_tokens")]
    return {"escrita": os.getenv("MCP_ESCRITA") == "1", "tokens": toks}

@router.post("/mcp/token")
def mcp_token(nome: str):
    t = secrets.token_urlsafe(24)
    with db.conn() as c:
        c.execute("INSERT INTO mcp_tokens(id,nome,token_enc,criado) VALUES(?,?,?,?)",
                  (uuid.uuid4().hex[:8], nome, encrypt(t), time.time()))
    return {"token": t}

@router.delete("/mcp/token/{tid}")
def mcp_revogar(tid: str):
    with db.conn() as c:
        c.execute("UPDATE mcp_tokens SET ativo=0 WHERE id=?", (tid,))
    return {"ok": True}

@router.get("/cidade")
def cidade():
    with db.conn() as c:
        canais = [dict(r) for r in c.execute(
            "SELECT ch.id,ch.name,ch.created_at,"
            " (SELECT COUNT(*) FROM jobs j WHERE j.channel_id=ch.id AND j.status='running') rodando,"
            " (SELECT COUNT(*) FROM jobs j WHERE j.channel_id=ch.id AND j.status='waiting') esperando,"
            " (SELECT COUNT(*) FROM jobs j WHERE j.channel_id=ch.id AND j.status='error') erros,"
            " (SELECT COUNT(*) FROM jobs j WHERE j.channel_id=ch.id AND j.status='done') publicados"
            " FROM channels ch WHERE ch.active=1")]
        exp = c.execute("SELECT job_id FROM variante WHERE estado='agendada' LIMIT 1").fetchone()
    for ch in canais:
        ch["inscritos"] = int(db.kv(f"inscritos:{ch['id']}") or 0)
        ch["views"] = int(db.kv(f"views:{ch['id']}") or 0)
        ch["estado"] = ("error" if ch["erros"] else "waiting" if ch["esperando"]
                        else "running" if ch["rodando"] else "parado")
        ch["obra"] = (time.time() - (ch["created_at"] or 0)) < 7 * 86400 and not ch["publicados"]
    return {"canais": canais, "experimento": bool(exp),
            "limpeza_ts": float(db.kv("limpeza_ts") or 0),
            "hora": time.strftime("%H:%M"), "mes": int(time.strftime("%m"))}
