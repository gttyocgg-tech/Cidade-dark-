import time, uuid
from . import db, pipeline, pesquisa

async def extrair(script, job_id):
    p = ("Extraia afirmacoes verificaveis (datas, numeros, nomes, eventos).\n"
         f"Roteiro:\n{script[:3500]}\n"
         'So JSON: {"afirmacoes":[{"tipo":"data","texto":"..."}]} maximo 12.')
    d = pipeline._json(await pipeline.llm(p, "Extrator factual.", job_id=job_id,
                                          agent="checador"))
    return [a for a in d.get("afirmacoes", []) if a.get("texto")][:12]

async def conferir(afirmacao, job_id):
    try:
        fontes = await pesquisa.buscar(afirmacao["texto"], job_id)
    except pesquisa.SemFonte:
        return {"texto": afirmacao["texto"], "tipo": afirmacao["tipo"],
                "veredito": "sem_fonte", "correcao": "", "url": ""}
    validas = [f for f in fontes if await pesquisa.url_ok(f["url"])]
    fontes = validas or fontes[:1]
    bloco = "\n\n".join(f"[{i+1}] {f['titulo']} - {f['trecho']}" for i, f in enumerate(fontes[:5]))
    p = (f"Afirmacao: {afirmacao['texto']}\n\nFontes:\n{bloco}\n\n"
         "Classifique: confirmado | divergente | sem_fonte. "
         "Divergente so se a fonte contradiz.\n"
         'So JSON: {"veredito":"","correcao":"","fonte":1}')
    d = pipeline._json(await pipeline.llm(p, "Checador factual rigoroso.", job_id=job_id,
                                          agent="checador"))
    idx = max(0, int(d.get("fonte", 1)) - 1)
    return {"texto": afirmacao["texto"], "tipo": afirmacao["tipo"],
            "veredito": d.get("veredito", "sem_fonte"), "correcao": d.get("correcao", ""),
            "url": fontes[idx]["url"] if idx < len(fontes) else fontes[0]["url"]}

async def checar(script, job_id, canal):
    res = []
    for a in await extrair(script, job_id):
        r = await conferir(a, job_id)
        res.append(r)
        with db.conn() as c:
            c.execute("INSERT INTO afirmacoes(id,job_id,tipo,texto,veredito,correcao,url,ts)"
                      " VALUES(?,?,?,?,?,?,?,?)",
                      (uuid.uuid4().hex[:10], job_id, r["tipo"], r["texto"],
                       r["veredito"], r["correcao"], r["url"], time.time()))
    return res

def veredito(res):
    if any(r["veredito"] == "divergente" for r in res):
        return "corrigir"
    if any(r["veredito"] == "sem_fonte" and r["tipo"] in ("data", "numero") for r in res):
        return "revisar"
    return "ok"
