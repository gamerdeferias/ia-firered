"""Faz o papel de jogar.py no teste da maratona: zera, cai, trava ou dá voltas, conforme a variável FALSO. Também abre um "emulador" (outro processo)."""
import json, os, subprocess, sys, time
reg = sys.argv[sys.argv.index('--registro') + 1]; modo = os.environ['FALSO'].split(',')[int(os.environ['VEZ'])]
emu = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'], creationflags=0x08000000 if os.name == 'nt' else 0)
with open(os.environ['PIDS'], 'a') as f: f.write('%d ' % emu.pid)
def l(t, **k):
    with open(reg, 'a', encoding='utf-8') as f: f.write(json.dumps(dict(t=t, txt='x', **k)) + '\n')
l(.1, ok=True)
if modo == 'zera': l(1, luta='perdeu'); l(2, zerou=2.0, derrotas=1); sys.exit(0)
if modo == 'cai': raise ConnectionResetError('fechou de repente')
if modo == 'erro': raise KeyError('qualquer')
if modo == 'trava': time.sleep(600)
if modo == 'voltas':
    while True: l(1); time.sleep(.5)
