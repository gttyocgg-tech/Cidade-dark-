import asyncio, json, os, threading, time, uuid
from . import (db, pipeline, yt, gerador, midia, experimento, hooks, repeticao,
               pesquisa, checagem, ritmo, notificar)

MAX_REV = 2
GATE = 75
_SEM = threading.Semaphore(int(os.getenv("MAX_JOBS", "1")))
EXIGIR = {"qa": ("gemini", "venice"), "checador": ("gemini", "venice")}

RUBRIC = ["originalidade", "gancho_15s", "precisao", "fatos_verificados",
          "ritmo", "retencao", "aderencia_nicho", "risco_inautentico"]

FLOORS = [
    (1, "pesquisador", "RADAR", "Pesquise pauta e traga dados com fonte."),
    (2, "roteirista", "MESA DE ROTEIRO",
     "Roteiro pt-BR, gancho em 15s, uma frase por linha, so o que estiver nas fontes."),
    (3, "locutor", "CABINE", "Ajuste para voz alta: pausas com |, palavras simples."),
    (4, "diretor_arte", "ESTUDIO VISUAL", "Prompts 9:16 cinematograficos, sem texto."),
    (5, "editor", "ILHA DE EDICAO", "Ritmo: duracao de plano, cortes, zoom."),
    (6, "qa", "CONTROLE DE QUALIDADE", "Rigor de socio senior. Sem elogio."),
    (7, "publicador", "EXPEDICAO", "Titulo, descricao e tags com CTR honesto."),
    (8, "checador", "MESA DE FATOS", "Classifique afirmacoes contra fontes."),
]

def seed():
    with db.conn() as c:
        for floor, role, name, prompt in FLOORS:
            c.execute("INSERT OR IGNORE INTO agents(id,floor,role,name,prompt)"
                      " VALUES(?,?,?,?,?)", (role, floor, role, name, prompt))

def agent(role):
    with db.conn() as c:
        return c.execute("SELECT * FROM agents WHERE id=?", (role,)).fetchone()

async def call(role, prompt, job_id=None):
    out = await pipeline.llm(prompt, agent(role)["prompt"], agent=role,
                             job_id=job_id, exigir=EXIGIR.get(role))
    with db.conn() as c:
        c.execute("INSERT INTO tasks(id,job_id,agent_id,input,output,ts) VALUES(?,?,?,?,?,?)",
                  (uuid.uuid4().hex[:10], job_id, role, prompt[:2000], out[:4000], time.time()))
    return out

def memory_add(canal, fato, peso=1):
    with db.conn() as c:
        c.execute("INSERT INTO memory(channel_id,fact,score,ts) VALUES(?,?,?,?)",
                  (canal, fato[:300], peso, time.time()))

def memory_block(canal, limite=8):
    with db.conn() as c:
        rows = c.execute("SELECT id,fact FROM memory WHERE channel_id=?"
                         " ORDER BY score DESC, ts DESC LIMIT ?", (canal, limite)).fetchall()
        for r in rows:
            c.execute("UPDATE memory SET used=used+1 WHERE id=?", (r["id"],))
    return "\n".join(f"- {r['fact']}" for r in rows)

def request_approval(job_id, kind, payload):
    aid = uuid.uuid4().hex[:10]
    with db.conn() as c:
        c.execute("INSERT INTO approvals(id,job_id,kind,payload,ts) VALUES(?,?,?,?,?)",
                  (aid, job_id, kind, json.dumps(payload, ensure_ascii=False), time.time()))
        c.execute("UPDATE jobs SET status='waiting', blocked_reason=? WHERE id=?",
                  (f"aguardando: {kind}", job_id))
    notificar.enviar(job_id, f"aprovacao: {kind}")
    return aid

def review(job_id, script, canal):
    rec = "\n".join(f"- {a}" for a in repeticao.aberturas(canal, 6))
    p = (f"Rubrica: {', '.join(RUBRIC)}. Nota 0-10. Penalize data sem lastro e abertura igual a:\n"
         f"{rec}\nRoteiro:\n{script[:4000]}\nSo JSON: {{\"notas\":{{}},\"feedback\":\"\"}}")
    d = pipeline._json(asyncio.run(call("qa", p, job_id)))
    n = d.get("notas", {})
    score = round(sum(float(n.get(k, 5)) for k in RUBRIC) / len(RUBRIC) * 10)
    with db.conn() as c:
        c.execute("UPDATE tasks SET score=? WHERE job_id=? AND agent_id='qa'", (score, job_id))
    return score, d.get("feedback", "")

def publish(job_id, ch, work):
    if os.getenv("MODO_SECO") == "1":
        with db.conn() as c:
            c.execute("UPDATE jobs SET status='done',progress=100,stage='seco',"
                      "video_id='seco' WHERE id=?", (job_id,))
        return
    meta = json.load(open(os.path.join(work, "meta.json"), encoding="utf-8"))
    if not db.quota_take(2200, ch["projeto"] if "projeto" in ch.keys() else 1):
        raise RuntimeError("quota insuficiente")
    vid = yt.upload(ch, os.path.join(work, "video.mp4"), meta["title"], meta["desc"],
                    meta["tags"])
    with db.conn() as c:
        c.execute("UPDATE jobs SET video_id=? WHERE id=?", (vid, job_id))
    passos = [("capa", lambda: yt.thumb(ch, vid, os.path.join(work, "thumb.jpg"))),
              ("legenda", lambda: yt.legenda(ch, vid, os.path.join(work, "sub.srt"))),
              ("playlist", lambda: yt.playlist_add(ch, vid)),
              ("comentario", lambda: yt.comentar(ch, vid, meta.get("comentario", "")))]
    for nome, fn in passos:
        try:
            fn()
        except Exception as e:
            db.log(job_id, f"{nome} falhou: {str(e)[:120]}")
    with db.conn() as c:
        c.execute("UPDATE jobs SET status='done',progress=100,stage='publicado' WHERE id=?",
                  (job_id,))
    ritmo.marcar_publicado()
    memory_add(ch["id"], f"funcionou: {meta['title'][:60]}", 3)
    if os.getenv("LIMPAR_WORK") == "1":
        import shutil
        shutil.rmtree(work, ignore_errors=True)

def run(job_id):
    with db.conn() as c:
        job = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        ch = c.execute("SELECT * FROM channels WHERE id=?", (job["channel_id"],)).fetchone()
    if db.kv("pause") == "1":
        with db.conn() as c:
            c.execute("UPDATE jobs SET status='waiting', blocked_reason='pausa' WHERE id=?",
                      (job_id,))
        return
    if [f for f in pipeline.doctor() if f in ("scale", "crop", "concat")]:
        with db.conn() as c:
            c.execute("UPDATE jobs SET status='error', error='ffmpeg incompleto' WHERE id=?",
                      (job_id,))
        return
    work = os.path.join(os.getenv("WORK_DIR", "work"), job_id)
    os.makedirs(work, exist_ok=True)

    def stage(nome, pct, status="running"):
        with db.conn() as c:
            c.execute("UPDATE jobs SET stage=?,progress=?,status=? WHERE id=?",
                      (nome, pct, status, job_id))
        notificar.enviar(job_id, nome)

    try:
        if (job["stage"] or "") == "aguardando_publicacao":
            if job["approved"]:
                return publish(job_id, ch, work)
            return

        mem = memory_block(ch["id"])
        if job["topic"] and (igual := repeticao.tema_usado(ch["id"], job["topic"])):
            mem += f"\n- tema ja usado: {igual}"
        stage("pauta", 8)
        try:
            fontes = asyncio.run(pesquisa.buscar(job["topic"] or ch["niche"], job_id))
        except pesquisa.SemFonte:
            with db.conn() as c:
                c.execute("UPDATE jobs SET status='waiting', blocked_reason="
                          "'sem fonte: defina tema' WHERE id=?", (job_id,))
            return
        bloco = "\n".join(f"- {f['titulo']}: {f['trecho'][:200]} ({f['url']})"
                          for f in fontes[:6])
        brief = (f"Nicho: {ch['niche']}\nTema: {job['topic'] or 'livre'}\n{mem}\n\n"
                 f"FONTES (nao invente fora daqui):\n{bloco}")

        script, score, fb, rep, ver, res = "", 0, "", False, "ok", []
        for rev in range(MAX_REV + 2):
            stage(f"roteiro r{rev + 1}", 18 + rev * 6)
            script = asyncio.run(call("roteirista", brief + (f"\nCorrija: {fb}" if fb else ""),
                                      job_id))
            rep, motivo = repeticao.checar(ch["id"], script)
            if rep:
                brief += "\nAberturas usadas, nao repita:\n" + "\n".join(
                    f"- {a}" for a in repeticao.aberturas(ch["id"], 8))
            score, fb = review(job_id, script, ch["id"])
            stage("checagem", 46)
            res = asyncio.run(checagem.checar(script, job_id, ch["id"]))
            ver = checagem.veredito(res)
            with db.conn() as c:
                c.execute("UPDATE jobs SET payload=? WHERE id=?", (script, job_id))
            if ver == "corrigir":
                brief += "\nFatos contraditos:\n" + "\n".join(
                    f"- {r['texto']} -> {r['correcao']} ({r['url']})"
                    for r in res if r["veredito"] == "divergente")
            if score >= GATE and ver == "ok" and not rep:
                break

        if ver != "ok":
            stage("aguardando_fatos", 50, status="waiting")
            return request_approval(job_id, "fatos", {"afirmacoes": res})
        if score < GATE:
            stage("aguardando_roteiro_fraco", 50, status="waiting")
            return request_approval(job_id, "roteiro_fraco",
                                    {"score": score, "feedback": fb, "script": script[:3000]})

        stage("locucao", 58)
        script = asyncio.run(call("locutor", script, job_id))
        audio = os.path.join(work, "voice.mp3")
        asyncio.run(pipeline.tts(script, audio, ch["voice"]))

        stage("arte", 68)
        imgs = midia.pick(ch["id"], "img", 10, work)
        if len(imgs) < 4:
            pr = asyncio.run(call("diretor_arte",
                f"{script[:2000]}\nEvite repetir:\n{repeticao.prompts_arte(ch['id'])}", job_id))
            for i, p in enumerate([x for x in pr.split("\n") if x.strip()][: 10 - len(imgs)]):
                path = os.path.join(work, f"img{i}.png")
                asyncio.run(pipeline.image(p, path))
                imgs.append(path)

        if os.getenv("USE_VIDEO") == "1":
            stage("video", 73)
            for i in range(2):
                c = gerador.video(f"plano: {script[:160]}",
                                  os.path.join(work, f"v{i}.mp4"))
                if c:
                    imgs.insert(0, c)

        stage("trilha", 78)
        voice = audio
        bed = midia.pick(ch["id"], "trilha", 1, work)
        if bed:
            voice = pipeline.mix_bed(audio, bed[0], os.path.join(work, "a.m4a"),
                                     intro=(midia.pick(ch["id"], "vinheta", 1, work) or [None])[0])

        stage("edicao", 84)
        video = os.path.join(work, "video.mp4")
        srt = os.path.join(work, "sub.srt")
        pipeline.srt_from_script(script, srt)
        if os.getenv("LIBASS") == "1":
            pipeline.render(imgs, voice, srt, video)
        else:
            pipeline.render_drawtext(imgs, voice, script, video)

        stage("metadados", 90)
        meta = pipeline._json(asyncio.run(call("publicador",
            f"Nicho: {ch['niche']}\nRoteiro:\n{script[:2000]}\n"
            'So JSON: {"title":"","desc":"","tags":[]}', job_id)))
        urls = sorted({r["url"] for r in res if r["veredito"] == "confirmado" and r["url"]})[:5]
        if urls:
            meta["desc"] += "\n\nFontes:\n" + "\n".join(f"- {u}" for u in urls)
        meta["comentario"] = asyncio.run(call("publicador",
            f"Pergunta curta para fixar nos comentarios sobre: {meta['title']}. So a pergunta.",
            job_id))
        json.dump(meta, open(os.path.join(work, "meta.json"), "w", encoding="utf-8"),
                  ensure_ascii=False)

        stage("capa", 92)
        pipeline.gerar_thumb(imgs[0], meta["title"], os.path.join(work, "thumb.jpg"))

        if (os.getenv("AUTO_APROVAR") == "1"
                and score >= int(os.getenv("AUTO_APROVAR_MIN", "85")) and not rep):
            stage("publicando", 97)
            return publish(job_id, ch, work)

        stage("aguardando_publicacao", 95, status="waiting")
        request_approval(job_id, "publicacao", {"score": score, "meta": meta, "video": video})

    except pipeline.BudgetError as e:
        with db.conn() as c:
            c.execute("UPDATE jobs SET status='waiting', blocked_reason=? WHERE id=?",
                      (str(e), job_id))
    except Exception as e:
        with db.conn() as c:
            c.execute("UPDATE jobs SET status='error', error=? WHERE id=?",
                      (str(e)[:500], job_id))

def enqueue(job_id):
    def alvo():
        with _SEM:
            run(job_id)
    threading.Thread(target=alvo, daemon=True).start()
