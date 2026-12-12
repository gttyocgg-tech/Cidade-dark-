import asyncio, base64, os, time
import httpx
from urllib.parse import quote

class Esgotado(RuntimeError):
    pass

_uso, _cool, _dia = {}, {}, ""

def _ok(n, teto):
    return _cool.get(n, 0) < time.time() and _uso.get(n, 0) < teto

def _zera():
    global _dia
    h = time.strftime("%Y-%m-%d")
    if h != _dia:
        _dia = h
        _uso.clear()
        _cool.clear()

async def imagem(prompt, path):
    _zera()
    if os.getenv("CF_TOKEN") and _ok("cf", 150):
        try:
            async with httpx.AsyncClient(timeout=120) as cli:
                r = await cli.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACC']}"
                    "/ai/run/@cf/black-forest-labs/flux-1-schnell",
                    headers={"Authorization": f"Bearer {os.environ['CF_TOKEN']}"},
                    json={"prompt": prompt, "steps": 4})
            if r.status_code == 429:
                _cool["cf"] = time.time() + 120
            else:
                r.raise_for_status()
                open(path, "wb").write(base64.b64decode(r.json()["result"]["image"]))
                _uso["cf"] = _uso.get("cf", 0) + 1
                return path
        except Exception:
            _cool["cf"] = time.time() + 120
    for _ in range(2):
        try:
            url = ("https://image.pollinations.ai/prompt/" + quote(prompt)
                   + f"?width=1080&height=1920&nologo=true&seed={int(time.time())}")
            async with httpx.AsyncClient(timeout=180, follow_redirects=True) as cli:
                r = await cli.get(url)
            r.raise_for_status()
            open(path, "wb").write(r.content)
            return path
        except Exception:
            await asyncio.sleep(4)
    raise Esgotado("imagem: todas as rotas falharam")

async def voz(texto, path, edge_voice="pt-BR-AntonioNeural"):
    _zera()
    if os.getenv("GOOGLE_TTS_KEY") and _ok("google", 130000):
        try:
            async with httpx.AsyncClient(timeout=180) as cli:
                r = await cli.post("https://texttospeech.googleapis.com/v1/text:synthesize",
                    params={"key": os.environ["GOOGLE_TTS_KEY"]},
                    json={"input": {"text": texto},
                          "voice": {"languageCode": "pt-BR",
                                    "name": os.getenv("VOZ_GOOGLE", "pt-BR-Chirp3-HD-Achernar")},
                          "audioConfig": {"audioEncoding": "MP3", "speakingRate": 1.04}})
            r.raise_for_status()
            open(path, "wb").write(base64.b64decode(r.json()["audioContent"]))
            _uso["google"] = _uso.get("google", 0) + len(texto)
            return path
        except Exception:
            _cool["google"] = time.time() + 300
    if os.getenv("AZURE_TTS_KEY") and _ok("azure", 16000):
        try:
            ssml = ("<speak version='1.0' xml:lang='pt-BR'><voice name='pt-BR-FranciscaNeural'>"
                    f"<prosody rate='+4%'>{texto}</prosody></voice></speak>")
            async with httpx.AsyncClient(timeout=180) as cli:
                r = await cli.post(
                    f"https://{os.getenv('AZURE_REGION','brazilsouth')}.tts.speech.microsoft.com"
                    "/cognitiveservices/v1",
                    headers={"Ocp-Apim-Subscription-Key": os.environ["AZURE_TTS_KEY"],
                             "Content-Type": "application/ssml+xml",
                             "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3"},
                    content=ssml.encode())
            r.raise_for_status()
            open(path, "wb").write(r.content)
            _uso["azure"] = _uso.get("azure", 0) + len(texto)
            return path
        except Exception:
            _cool["azure"] = time.time() + 300
    import edge_tts
    await edge_tts.Communicate(texto, edge_voice, rate="+6%").save(path)
    return path

def video(prompt, path):
    if not _ok("video", 4):
        return None
    try:
        from gradio_client import Client
        for space in os.getenv("SPACE_VIDEO", "Wan-AI/Wan2.2-T2V-A14B").split(","):
            try:
                cli = Client(space.strip(), hf_token=os.getenv("HF_TOKEN"))
                r = cli.submit(prompt, api_name="/predict").result(timeout=900)
                arq = r[0] if isinstance(r, (list, tuple)) else r
                os.replace(getattr(arq, "path", arq), path)
                _uso["video"] = _uso.get("video", 0) + 1
                return path
            except Exception:
                continue
    except Exception:
        pass
    _cool["video"] = time.time() + 600
    return None
