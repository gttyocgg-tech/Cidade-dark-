import os, shutil, sys, time

WORK = os.getenv("WORK_DIR", "/data/work")
MEDIA = os.getenv("MEDIA_DIR", "/data/media")
DIAS = int(os.getenv("LIMPAR_DIAS", "2"))
TETO_MB = int(os.getenv("MEDIA_MAX_MB", "800"))

def tamanho(p):
    t = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            try:
                t += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return t // (1024 * 1024)

def main():
    corte = time.time() - DIAS * 86400
    rem = 0
    if os.path.isdir(WORK):
        for n in os.listdir(WORK):
            p = os.path.join(WORK, n)
            try:
                if os.path.getmtime(p) < corte:
                    shutil.rmtree(p, ignore_errors=True)
                    rem += 1
            except OSError:
                pass
    mb = tamanho(MEDIA) if os.path.isdir(MEDIA) else 0
    desc = 0
    if mb > TETO_MB:
        arqs = []
        for r, _, fs in os.walk(MEDIA):
            for f in fs:
                p = os.path.join(r, f)
                try:
                    arqs.append((os.path.getmtime(p), p))
                except OSError:
                    pass
        for _, p in sorted(arqs):
            if mb <= TETO_MB:
                break
            try:
                mb -= os.path.getsize(p) // (1024 * 1024)
                os.remove(p)
                desc += 1
            except OSError:
                pass
    print(f"work {rem} | media {desc} | media {mb}MB")
    livre = shutil.disk_usage(os.getenv("BASE_DIR", "/data")).free // (1024 * 1024)
    print(f"livre {livre}MB")
    if livre < 150:
        sys.exit(1)

main()
