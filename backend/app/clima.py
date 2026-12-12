import os

ORDEM = ["sol", "nublado", "chuva", "tempestade"]

def _f(nome, padrao):
    try:
        return min(1.0, max(0.0, float(os.getenv(nome, padrao))))
    except ValueError:
        return padrao

def _i(nome, padrao):
    try:
        return max(0, int(os.getenv(nome, padrao)))
    except ValueError:
        return padrao

def lim():
    return {"tempestade_cota": _i("CLIMA_TEMPESTADE_COTA", 0),
            "chuva_cota": _i("CLIMA_CHUVA_COTA", 1),
            "tempestade_custo": _f("CLIMA_TEMPESTADE_CUSTO", 0.85),
            "nublado_custo": _f("CLIMA_NUBLADO_CUSTO", 0.50)}

def avaliar(cabem, total_usd, teto_usd):
    L = lim()
    custo = total_usd / max(teto_usd, 0.01)
    nivel, motivos = "sol", []
    if cabem <= L["tempestade_cota"]:
        nivel = "tempestade"
        motivos.append("cota zerada")
    elif cabem <= L["chuva_cota"]:
        nivel = "chuva"
        motivos.append("cota no limite")
    if custo >= L["tempestade_custo"]:
        nivel = "tempestade"
        motivos.append("custo acima do limite")
    elif custo >= L["nublado_custo"]:
        if ORDEM.index("nublado") > ORDEM.index(nivel):
            nivel = "nublado"
        motivos.append("custo acima da metade")
    return {"nivel": nivel, "motivos": motivos}
