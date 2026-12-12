import os, shutil

def garantir_dados(user_dir, origem="data"):
    destino = os.path.join(user_dir, "data")
    os.makedirs(destino, exist_ok=True)
    for nome in ("mapa.json",):
        alvo = os.path.join(destino, nome)
        if not os.path.exists(alvo):
            fonte = os.path.join(origem, nome)
            if os.path.exists(fonte):
                shutil.copy2(fonte, alvo)
    return os.path.join(destino, "mapa.json")

def gravavel(caminho):
    try:
        with open(caminho, "a"):
            return True
    except OSError:
        return False
