import os, sys
import httpx

URL = (sys.argv[1] if len(sys.argv) > 1 else os.getenv("ALVO", "")).rstrip("/")
KEY = sys.argv[2] if len(sys.argv) > 2 else os.getenv("ALVO_KEY", "")
H = {"X-Api-Key": KEY}

falhas = 0
def ok(c, m, extra=""):
    global falhas
    print(("  OK   " if c else "  FALHA") + f"  {m} {extra}")
    falhas += not c

if not URL or not KEY:
    print("uso: python tools/fumaca_remoto.py https://dominio CHAVE")
    sys.exit(2)

print(f"\nalvo: {URL}")
with httpx.Client(timeout=25) as c:
    r = c.get(f"{URL}/health")
    ok(r.status_code == 200 and r.json().get("ok"), "health", r.status_code)
    ok(c.get(f"{URL}/channels").status_code == 401, "sem chave 401")
    ok(c.get(f"{URL}/channels", headers={"X-Api-Key": "x"}).status_code == 401, "chave errada 401")
    ok(c.get(f"{URL}/channels", headers=H).status_code == 200, "chave certa 200")
    for rota in ("/channels", "/jobs", "/custos", "/office", "/ritmo"):
        ok(c.get(f"{URL}{rota}", headers=H).status_code == 200, rota)
    r = c.get(f"{URL}/custos", headers=H)
    if r.status_code == 200:
        d = r.json()
        ok(d["total_usd"] <= d["teto_usd"], "dentro do teto",
           f"{d['total_usd']}/{d['teto_usd']}")
    ok(c.post(f"{URL}/budget/pause?on=true", headers=H).status_code == 200, "pausar")
    ok(c.get(f"{URL}/ritmo", headers=H).json()["estado"] in ("pausado", "pausou"), "pausa ativa")
    ok(c.post(f"{URL}/budget/pause?on=false", headers=H).status_code == 200, "retomar")

print("\nPASSOU" if not falhas else f"\n{falhas} FALHAS")
sys.exit(1 if falhas else 0)
