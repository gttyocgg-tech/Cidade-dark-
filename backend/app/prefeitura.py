"""Auditoria final contra diretrizes. Aponta local e despacha ao andar."""
import json, os, subprocess, time, uuid
from . import db, pipeline

FF = os.getenv("FFMPEG_BIN", "ffmpeg")
FP = os.getenv("FFPROBE_BIN", "ffprobe")

DIRETRIZES = [
    ("D01", "bloqueia", "roteirista", "data ou numero sem fonte confirmada"),
    ("D02", "bloqueia", "publicador", "titulo promete o que o video nao entrega"),
    ("D03", "bloqueia", "diretor_arte", "capa enganosa ou acima de 2 MB"),
    ("D04", "bloqueia", "editor", "aspecto fora de 9:16"),
    ("D05", "bloqueia", "publicador", "titulo acima de 100 caracteres"),
    ("D06", "ajusta", "roteirista", "abertura igual a video recente"),
    ("D07", "ajusta", "publicador", "descricao sem bloco de fontes"),
    ("D08", "ajusta", "diretor_arte", "texto da capa acima de 6 palavras"),
    ("D09", "ajusta", "editor", "loudness fora de -14 LUFS"),
    ("D10", "ajusta", "editor", "duracao fora de 20 a 90 segundos"),
    ("D11", "aviso", "roteirista", "CTA repetido ou generico"),
    ("D12", "aviso", "publicador", "menos de 5 tags"),
]
MAPA = {c: (g, a, d) for c, g, a, d in DIRETRIZES}

def _achado(job_id, codigo, onde, detalhe=""):
    g, agente, desc = MAPA[codigo]
    with db.conn() as c:
        c.execute("INSERT INTO achados(id,job_id,codigo,gravidade,onde,descricao,agente,"
                  "estado,ts) VALUES(?,?,?,?,?,?,?,'aberto',?)",
                  (uuid.uuid4().hex[:10], job_id, codigo, g, onde[:200],
                   desc + (": " + detalhe if detalhe else ""), agente, time.time()))

def _loudness(p):
    r = subprocess.run([FF, "-i", p, "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    try:
        return float(json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}") + 1])["input_i"])
    except Exception:
        return 0.0

def _res(p):
    r = subprocess.run([FP, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "csv=p=0", p],
                       capture_output=True, text=True)
    try:
        w, h = map(int, r.stdout.strip().split(",")[:2])
        return w, h
    except Exception:
        return 0, 0

def arquivo(job_id, work, meta):
    video = os.path.join(work, "video.mp4")
    thumb = os.path.join(work, "thumb.jpg")
    w, h = _res(video)
    if not (w and h) or abs(w / max(h, 1) - 9 / 16) > 0.03:
        _achado(job_id, "D04", video, f"{w}x{h}")
    dur = pipeline.duration(video)
    if not 20 <= dur <= 90:
        _achado(job_id, "D10", f"00:00-{int(dur)}s", f"{dur:.1f}s")
    lu = _loudness(video)
    if not -15 <= lu <= -13:
        _achado(job_id, "D09", "faixa de audio", f"{lu:.1f} LUFS")
    if os.path.exists(thumb) and os.path.getsize(thumb) > 2_000_000:
        _achado(job_id, "D03", thumb, "acima de 2 MB")
    t = meta.get("title", "")
    if len(t) > 100:
        _achado(job_id, "D05", "titulo", f"{len(t)} caracteres")
    elif len(t) > 70:
        _achado(job_id, "D02", "titulo", "acima de 70 caracteres")
    if "Fontes:" not in meta.get("desc", ""):
        _achado(job_id, "D07", "descricao")
    if len(meta.get("tags", [])) < 5:
        _achado(job_id, "D12", "tags")

async def conteudo(job_id, script, meta, fontes):
    p = ("Diretrizes YouTube. Aponte problemas no roteiro e metadados.\n"
         f"Titulo: {meta.get('title','')}\nDescricao: {meta.get('desc','')[:800]}\n"
         f"Fontes: {fontes}\nRoteiro:\n"
         + "\n".join(f"{i+1}. {l}" for i, l in enumerate(script.split("\n")[:40]))
         + "\n\nSo JSON: {\"achados\":[{\"codigo\":\"D01\",\"onde\":\"linha 7\",\"detalhe\":\"\"}]}")
    d = pipeline._json(await pipeline.llm(p, "Auditor de conformidade.", job_id=job_id,
                                          agent="prefeitura", exigir=("gemini", "venice")))
    for a in d.get("achados", [])[:10]:
        if a.get("codigo") in MAPA:
            _achado(job_id, a["codigo"], a.get("onde", "?"), a.get("detalhe", ""))

def resumo(job_id):
    with db.conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM achados WHERE job_id=? AND estado='aberto' ORDER BY gravidade, codigo",
            (job_id,))]
    b = [r for r in rows if r["gravidade"] == "bloqueia"]
    j = [r for r in rows if r["gravidade"] == "ajusta"]
    return {"achados": rows, "bloqueia": len(b), "ajusta": len(j),
            "aviso": len(rows) - len(b) - len(j),
            "veredito": "barrado" if b else "reparar" if j else "liberado"}
