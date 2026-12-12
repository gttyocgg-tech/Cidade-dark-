import os, random, uuid

MEDIA = os.getenv("MEDIA_DIR", "media")

def _dir(canal, tipo):
    d = os.path.join(MEDIA, "canais", canal, tipo)
    os.makedirs(d, exist_ok=True)
    return d

def salvar(canal, tipo, nome, dados):
    d = _dir(canal, tipo)
    dest = os.path.join(d, f"{uuid.uuid4().hex[:8]}_{os.path.basename(nome)}")
    open(dest, "wb").write(dados)
    return dest

def listar(canal, tipo):
    d = _dir(canal, tipo)
    return [os.path.join(d, n) for n in sorted(os.listdir(d))]

def pick(canal, tipo, n, dest_dir):
    itens = listar(canal, tipo)
    if not itens:
        return []
    random.shuffle(itens)
    out = []
    for i, it in enumerate(itens[:n]):
        dest = os.path.join(dest_dir, f"lib{i}{os.path.splitext(it)[1]}")
        open(dest, "wb").write(open(it, "rb").read())
        out.append(dest)
    return out
