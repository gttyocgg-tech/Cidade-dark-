GATILHOS = ("pergunta direta", "numero concreto", "negue o senso comum", "detalhe estranho")
PROIBIDO = ("ola", "hoje vamos", "nesse video", "incrivel", "chocante", "...")

REGRAS = ("Escreva o gancho: primeira frase, maximo 12 palavras. "
          f"Use um gatilho: {', '.join(GATILHOS)}. Proibido: {', '.join(PROIBIDO)}. "
          "Nao prometa o que o roteiro nao entrega.")

def valido(h):
    p = h.lower()
    if len(h.split()) > 12 or any(x in p for x in PROIBIDO):
        return False
    return ("?" in h or any(c.isdigit() for c in h)
            or any(n in p for n in ("nunca", "ninguem", "nao", "proibido", "escondido")))

async def gerar(briefing, dna, job_id, n=3):
    from . import pipeline
    p = (f"{REGRAS}\nFormato: {dna.get('gancho_src', '')}\nBriefing:\n{briefing[:1500]}\n"
         'So JSON: {"ganchos":["..."]}')
    d = pipeline._json(await pipeline.llm(p, "Roteirista de gancho.", job_id=job_id,
                                          agent="gancho"))
    return [h.strip() for h in d.get("ganchos", []) if valido(h)][:n]

def melhor(ganchos):
    return ganchos[0] if ganchos else ""
