import asyncio, os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app import gerador, pipeline

FF = os.getenv("FFMPEG_BIN", "ffmpeg")
TMP = "/tmp/fumaca"
os.makedirs(TMP, exist_ok=True)

def _cor(p, c):
    subprocess.run([FF, "-y", "-f", "lavfi", "-i", f"color=c={c}:s=720x1280:d=1",
                    "-frames:v", "1", p], check=True, capture_output=True)

async def teste_render():
    if "drawtext" in pipeline.doctor():
        raise RuntimeError("drawtext ausente")
    a, b = f"{TMP}/a.png", f"{TMP}/b.png"
    _cor(a, "navy")
    _cor(b, "maroon")
    voz = f"{TMP}/v.mp3"
    await gerador.voz("teste de legenda.", voz)
    pipeline.render_drawtext([a, b], voz, "teste.\nsegunda linha.", f"{TMP}/r.mp4")
    if pipeline.duration(f"{TMP}/r.mp4") < 1:
        raise RuntimeError("render vazio")

async def teste_ducking():
    voz, cama = f"{TMP}/v2.mp3", f"{TMP}/cama.mp3"
    await gerador.voz("teste de trilha.", voz)
    subprocess.run([FF, "-y", "-f", "lavfi", "-i",
                    f"sine=frequency=220:duration={int(pipeline.duration(voz)) + 2}", cama],
                   check=True, capture_output=True)
    pipeline.mix_bed(voz, cama, f"{TMP}/m.m4a")

ROTAS = [("edge-tts", True, lambda: gerador.voz("teste.", f"{TMP}/e.mp3")),
         ("pollinations", True, lambda: gerador.imagem("cachorro 9:16", f"{TMP}/p.jpg")),
         ("cloudflare", bool(os.getenv("CF_TOKEN")),
          lambda: gerador.imagem("gato 9:16", f"{TMP}/c.jpg")),
         ("render", True, teste_render),
         ("ducking", True, teste_ducking)]

async def tentar(n, fn):
    ultimo = "-"
    for i in range(3):
        try:
            await fn()
            return n, "OK", i + 1
        except Exception as e:
            ultimo = type(e).__name__
            await asyncio.sleep(10)
    return n, f"FALHOU ({ultimo})", 3

async def main():
    falhas = 0
    print(f"\n{'rota':<16}{'resultado':<24}tent")
    for n, ativo, fn in ROTAS:
        if not ativo:
            print(f"{n:<16}sem chave")
            continue
        nome, r, tt = await tentar(n, fn)
        print(f"{nome:<16}{r:<24}{tt}")
        falhas += r != "OK"
    print("\nPASSOU" if not falhas else f"\n{falhas} FALHAS")
    sys.exit(1 if falhas else 0)

asyncio.run(main())
