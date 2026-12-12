ICONE = {"sol": "☀", "nublado": "☁", "chuva": "☂", "tempestade": "⚡"}
COR = {"sol": (0.949, 0.757, 0.306, 1), "nublado": (0.545, 0.588, 0.639, 1),
       "chuva": (0.239, 0.600, 0.863, 1), "tempestade": (0.894, 0.341, 0.180, 1)}

def pegar(dados):
    c = dados.get("clima")
    if isinstance(c, dict) and c.get("nivel"):
        return c["nivel"], c.get("motivos", [])
    return "nublado", ["clima ausente no servidor"]
