import os, shutil, subprocess

def enviar(job_id, texto):
    if os.getenv("SEM_NOTIFICAR") == "1" or not shutil.which("termux-notification"):
        return
    try:
        subprocess.run(["termux-notification", "--id", "7", "--title", "Fabrica",
                        "--content", texto[:120]], capture_output=True, timeout=10)
    except Exception:
        pass
