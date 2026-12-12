import os, time, httpx

class Esgotado(RuntimeError):
    pass

_uso, _cool, _dia = {}, {}, ""

def _provs():
    p = []
    if all(os.getenv(k) for k in ("CUSTOM_LLM_URL", "CUSTOM_LLM_MODEL", "CUSTOM_LLM_KEY")):
        p.append(("custom", os.environ["CUSTOM_LLM_URL"].rstrip("/"),
                  os.environ["CUSTOM_LLM_MODEL"], os.environ["CUSTOM_LLM_KEY"], 3000))
    if os.getenv("GROQ_API_KEY"):
        p.append(("groq", "https://api.groq.com/openai/v1",
                  os.getenv("MODEL_ROTEIRISTA", "llama-3.3-70b-versatile"),
                  os.environ["GROQ_API_KEY"], 900))
    if os.getenv("GEMINI_API_KEY"):
        p.append(("gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
                  os.getenv("MODEL_QA", "gemini-3.8-flash"),
                  os.environ["GEMINI_API_KEY"], 400))
    if os.getenv("VENICE_API_KEY"):
        p.append(("venice", "https://api.venice.ai/api/v1",
                  os.getenv("MODEL_VENICE", "venice-uncensored"),
                  os.environ["VENICE_API_KEY"], 3000))
    return p

def _zera():
    global _dia
    h = time.strftime("%Y-%m-%d")
    if h != _dia:
        _dia = h
        _uso.clear()
        _cool.clear()

def _ok(n, teto):
    return _cool.get(n, 0) < time.time() and _uso.get(n, 0) < teto

async def chamar(prompt, system, max_tokens=1800, exigir=None, conteudo=None):
    _zera()
    erros = []
    for nome, base, modelo, chave, teto in _provs():
        if exigir and nome not in exigir:
            continue
        if not _ok(nome, teto):
            continue
        for tent in range(2):
            try:
                async with httpx.AsyncClient(timeout=180) as cli:
                    r = await cli.post(f"{base}/chat/completions",
                        headers={"Authorization": f"Bearer {chave}"},
                        json={"model": modelo, "max_tokens": max_tokens,
                              "messages": [{"role": "system", "content": system},
                                           {"role": "user", "content": conteudo or prompt}]})
                if r.status_code == 429:
                    _cool[nome] = time.time() + 60 * (tent + 1)
                    erros.append(f"{nome}:429")
                    continue
                r.raise_for_status()
                _uso[nome] = _uso.get(nome, 0) + 1
                return r.json()["choices"][0]["message"]["content"].strip()
            except Exception as e:
                erros.append(f"{nome}:{type(e).__name__}")
        _cool[nome] = time.time() + 300
    raise Esgotado("esgotado: " + ", ".join(erros))
