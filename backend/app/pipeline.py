import asyncio, json, os, subprocess, time
from . import db, gerador, roteador

FF = os.getenv("FFMPEG_BIN", "ffmpeg")
FP = os.getenv("FFPROBE_BIN", "ffprobe")
THREADS = str(int(os.getenv("FFMPEG_THREADS", "3")))
PRICE_IN = float(os.getenv("PRICE_IN", "0.1"))
PRICE_OUT = float(os.getenv("PRICE_OUT", "0.5"))

FILTROS = ("scale", "crop", "drawtext", "subtitles", "amix", "sidechaincompress",
           "loudnorm", "afade", "atrim", "volume", "concat", "fps", "format")

class BudgetError(RuntimeError):
    pass

def _json(raw):
    return json.loads(raw[raw.find("{"):raw.rfind("}") + 1])

async def llm(prompt, system, max_tokens=1800, agent="llm", job_id=None, exigir=None):
    ini = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    with db.conn() as c:
        hoje = c.execute("SELECT IFNULL(SUM(usd),0) s FROM cost WHERE ts>?", (ini,)).fetchone()["s"]
        andar = c.execute("SELECT IFNULL(SUM(usd),0) s FROM cost WHERE agent=? AND ts>?",
                          (agent, time.time() - 86400)).fetchone()["s"]
    if hoje >= float(os.getenv("DAILY_BUDGET_USD", "2")):
        raise BudgetError("orcamento diario estourado")
    if andar >= float(os.getenv("AGENT_CAP_USD", "0.6")):
        raise BudgetError(f"teto do andar {agent}")
    out = await roteador.chamar(prompt, system, max_tokens, exigir=exigir)
    usd = ((len(prompt) + len(system)) / 4 * PRICE_IN + len(out) / 4 * PRICE_OUT) / 1_000_000
    with db.conn() as c:
        c.execute("INSERT INTO cost(agent,job_id,tin,tout,usd,ts) VALUES(?,?,?,?,?,?)",
                  (agent, job_id, len(prompt) // 4, len(out) // 4, usd, time.time()))
    return out

async def llm_json(conteudo, system, job_id=None, agent="llm", exigir=None):
    txt = "\n".join(p.get("text", "") for p in conteudo if p.get("type") == "text")
    return _json(await llm(txt, system, agent=agent, job_id=job_id, exigir=exigir))

async def tts(texto, path, voz="pt-BR-AntonioNeural"):
    return await gerador.voz(texto, path, voz)

async def image(prompt, path):
    return await gerador.imagem(prompt, path)

def duration(path):
    r = subprocess.run([FP, "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(r.stdout.strip() or 0)
    except ValueError:
        return 0.0

def quebrar(texto, largura=26, max_linhas=3):
    linhas, atual = [], ""
    for p in texto.split():
        if len(atual) + len(p) + 1 > largura:
            linhas.append(atual)
            atual = p
        else:
            atual = (atual + " " + p).strip()
    if atual:
        linhas.append(atual)
    return linhas[:max_linhas]

def srt_from_script(script, path, passo=2.8):
    out, i = [], 0
    fmt = lambda t: f"{int(t//3600):02}:{int(t%3600//60):02}:{t%60:06.3f}".replace(".", ",")
    for linha in script.split("\n"):
        t = linha.strip()
        if not t:
            continue
        out += [str(i + 1), f"{fmt(i*passo)} --> {fmt(i*passo+passo-0.2)}", t, ""]
        i += 1
    open(path, "w", encoding="utf-8").write("\n".join(out))

def mix_bed(voice, bed, out, intro=None, music_gain=0.35):
    total = duration(voice)
    cmd = [FF, "-y"]
    if intro:
        cmd += ["-i", intro]
    cmd += ["-stream_loop", "-1", "-i", bed, "-i", voice]
    vb, vv = (1, 2) if not intro else (2, 3)
    f = (f"[{vb}:a]volume={music_gain},atrim=0:{total+1:.2f},"
         f"afade=t=in:st=0:d=1.2,afade=t=out:st={max(total-1.5,0):.2f}:d=1.5[m];"
         f"[m][{vv}:a]sidechaincompress=threshold=0.045:ratio=9:attack=8:release=320[d];"
         f"[{vv}:a][d]amix=inputs=2:duration=first,"
         f"loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    if intro:
        f = ("[0:a]atrim=0:1.8,afade=t=out:st=1.2:d=0.6[v];"
             + f.replace("[a]", "[mx];[v][mx]concat=n=2:v=0:a=1[a]"))
    cmd += ["-filter_complex", f, "-map", "[a]", "-c:a", "aac", "-b:a", "160k", out]
    subprocess.run(cmd, check=True, capture_output=True)
    return out

def _lista(imgs, per, work):
    with open(os.path.join(work, "list.txt"), "w") as f:
        for i in imgs:
            f.write(f"file '{os.path.abspath(i)}'\nduration {per:.3f}\n")
        f.write(f"file '{os.path.abspath(imgs[-1])}'\n")

def render_drawtext(imgs, audio, script, out, font=None):
    font = font or os.getenv("FONT_PATH", "font.ttf")
    total = duration(audio)
    per = max(total / len(imgs), 1.2)
    work = os.path.dirname(os.path.abspath(out)) or "."
    _lista(imgs, per, work)
    frases = [x.strip() for x in script.split("\n") if x.strip()][:60]
    passo = total / max(len(frases), 1)
    filtros = []
    for i, fr in enumerate(frases):
        nome = f"lin{i}.txt"
        open(os.path.join(work, nome), "w", encoding="utf-8").write("\n".join(quebrar(fr)))
        s, e = i * passo, min((i + 1) * passo, total)
        filtros.append(
            f"drawtext=fontfile={font}:textfile={nome}:fontsize=34:fontcolor=white:"
            f"borderw=3:bordercolor=black:box=1:boxcolor=black@0.42:boxborderw=14:"
            f"x=(w-text_w)/2:y=h*0.70:enable='between(t,{s:.2f},{e:.2f})'")
    vf = ("scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,"
          + ",".join(filtros))
    subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
                    "-i", os.path.abspath(audio), "-vf", vf, "-c:v", "libx264",
                    "-preset", "ultrafast", "-crf", "26", "-threads", THREADS,
                    "-c:a", "aac", "-b:a", "128k", "-shortest", "-pix_fmt", "yuv420p",
                    os.path.abspath(out)], cwd=work, check=True, capture_output=True)
    return out

def render(imgs, audio, srt, out):
    total = duration(audio)
    per = max(total / len(imgs), 1.2)
    work = os.path.dirname(os.path.abspath(out)) or "."
    _lista(imgs, per, work)
    subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
                    "-i", os.path.abspath(audio), "-vf",
                    "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,"
                    f"subtitles={srt}:force_style='Fontsize=13,BorderStyle=3,Outline=2'",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
                    "-threads", THREADS, "-c:a", "aac", "-shortest", "-pix_fmt", "yuv420p",
                    os.path.abspath(out)], cwd=work, check=True, capture_output=True)
    return out

def gerar_thumb(base, titulo, out):
    arq = out + ".txt"
    open(arq, "w", encoding="utf-8").write("\n".join(quebrar(titulo.upper(), 18, 3)))
    subprocess.run([FF, "-y", "-i", base, "-vf",
        "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
        "eq=contrast=1.15:brightness=-0.05,"
        f"drawtext=fontfile={os.getenv('FONT_PATH','font.ttf')}:textfile={os.path.basename(arq)}:"
        "fontsize=76:fontcolor=white:borderw=6:bordercolor=black:box=1:boxcolor=black@0.45:"
        "boxborderw=24:x=(w-text_w)/2:y=h*0.68",
        "-frames:v", "1", "-q:v", "3", out],
        cwd=os.path.dirname(os.path.abspath(out)) or ".", check=True, capture_output=True)
    return out

def doctor():
    r = subprocess.run([FF, "-hide_banner", "-filters"], capture_output=True, text=True)
    falta = [f for f in FILTROS if f" {f} " not in r.stdout]
    db.kv("filtros_faltando", ",".join(falta))
    return falta
