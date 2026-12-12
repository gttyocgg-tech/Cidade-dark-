import os, shutil, sqlite3, subprocess, sys, time

DB = os.getenv("DB_PATH", "/data/farm.db")
OBRIG = {"channels", "jobs", "approvals", "afirmacoes", "cost", "kv"}

def validar(caminho):
    probs = []
    try:
        c = sqlite3.connect(caminho)
        r = c.execute("PRAGMA integrity_check").fetchone()[0]
        if r != "ok":
            probs.append(f"integridade: {r}")
        tabs = {x[0] for x in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        falta = OBRIG - tabs
        if falta:
            probs.append("faltando: " + ",".join(sorted(falta)))
        canais = c.execute("SELECT COUNT(*) FROM channels").fetchone()[0] if "channels" in tabs else 0
        c.close()
        return probs, canais
    except Exception as e:
        return [f"ilegivel: {e}"], 0

def main():
    if not os.path.exists(DB):
        print("nao existe")
        return 2
    selo = time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(DB, f"{DB}.backup-{selo}")
    novo = f"{DB}.novo-{selo}"
    if shutil.which("sqlite3"):
        with open(novo, "wb") as f:
            subprocess.run(["sqlite3", DB, ".recover"], stdout=f)
    else:
        try:
            src, dst = sqlite3.connect(DB), sqlite3.connect(novo)
            with dst:
                for l in src.iterdump():
                    if not l.startswith("COMMIT"):
                        dst.execute(l)
            src.close()
            dst.close()
        except Exception as e:
            print(f"falhou: {e}")
            return 1
    probs, canais = validar(novo)
    print(f"validacao: {canais} canais")
    if probs:
        for p in probs:
            print(f"  {p}")
        print(f"mantido em {novo}")
        return 1
    os.replace(DB, f"{DB}.corrompido-{selo}")
    os.replace(novo, DB)
    for s in ("-wal", "-shm"):
        if os.path.exists(DB + s):
            os.remove(DB + s)
    os.chmod(DB, 0o600)
    print("trocado. reinicie o servico")
    return 0

sys.exit(main())
