"""Rotinas agendadas dentro do proprio servidor (mesmo banco e disco /data).

Rodam as ferramentas de tools/ em um processo filho, nos horarios abaixo (UTC):
  limpeza  todo dia   04:00
  semana   segunda    05:00
  dia      todo dia   06:00
Desliga com AGENDA=0. O ultimo dia de execucao fica no banco (kv), entao um
reinicio nao repete a rotina nem a perde se passar da hora com o servidor de pe.
"""
import os, subprocess, sys, threading, time

TOOLS = os.path.join(os.path.dirname(__file__), "..", "..", "tools")
ROTINAS = [  # (nome, arquivo, hora, dia_da_semana ou None)  segunda = 0
    ("limpeza", "limpeza.py", 4, None),
    ("semana", "semana.py", 5, 0),
    ("dia", "dia.py", 6, None),
]

def _rodar(nome, arq):
    try:
        r = subprocess.run([sys.executable, os.path.join(TOOLS, arq)],
                           capture_output=True, text=True, timeout=1800)
        if nome == "limpeza" and r.returncode == 0:
            from . import db
            db.kv("limpeza_ts", str(time.time()))
        print(f"[agenda] {nome}: codigo {r.returncode} {r.stdout.strip()[-200:]}"
              f"{(' ERRO ' + r.stderr.strip()[-300:]) if r.returncode else ''}", flush=True)
    except Exception as e:
        print(f"[agenda] {nome}: falhou {e}", flush=True)

def _laco():
    from . import db
    while True:
        try:
            agora = time.gmtime()
            hoje = time.strftime("%Y-%m-%d", agora)
            for nome, arq, hora, dsem in ROTINAS:
                if dsem is not None and agora.tm_wday != dsem:
                    continue
                if agora.tm_hour < hora or db.kv(f"agenda:{nome}") == hoje:
                    continue
                db.kv(f"agenda:{nome}", hoje)
                _rodar(nome, arq)
        except Exception as e:
            print(f"[agenda] erro no laco: {e}", flush=True)
        time.sleep(60)

def iniciar():
    if os.getenv("AGENDA", "1") == "0":
        return
    threading.Thread(target=_laco, name="agenda", daemon=True).start()
