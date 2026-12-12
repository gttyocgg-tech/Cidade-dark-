import json, math, os, random, sys
import httpx

API = sys.argv[1].rstrip("/")
KEY = sys.argv[2]
H = {"X-Api-Key": KEY}

canais = httpx.get(f"{API}/channels", headers=H, timeout=30).json()
nichos = sorted({c["niche"] for c in canais}) or ["geral"]

pontos = []
for i, n in enumerate(nichos):
    base = 2 * math.pi * i / len(nichos)
    do_nicho = [c for c in canais if c["niche"] == n]
    for j, c in enumerate(do_nicho):
        ang = base + random.uniform(-0.22, 0.22) + (j - len(do_nicho) / 2) * 0.10
        raio = random.uniform(0.17, 0.33)
        pontos.append({"id": c["id"], "nome": c["name"], "nicho": n, "nivel": 1,
                       "x": round(0.5 + math.cos(ang) * raio, 3),
                       "y": round(0.5 + math.sin(ang) * raio * 0.78, 3)})

pontos += [{"id": "fila", "nome": "Campo", "nivel": 1, "x": 0.50, "y": 0.46},
           {"id": "apr", "nome": "Rotunda", "nivel": 1, "x": 0.40, "y": 0.24},
           {"id": "custo", "nome": "Galpao", "nivel": 1, "x": 0.60, "y": 0.22}]

os.makedirs("data", exist_ok=True)
json.dump(pontos, open("data/mapa.json", "w"), indent=1, ensure_ascii=False)
print(f"{len(pontos)} pontos em {len(nichos)} bairros")
