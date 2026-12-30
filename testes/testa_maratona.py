"""Testa o laço de partidas sem emulador: um robô falso zera, cai, trava ou dá voltas, e a maratona precisa recomeçar, anotar o motivo e saber a hora de parar.

    python testes/testa_maratona.py"""
import json, os, subprocess, sys, tempfile, threading, time
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); D = tempfile.mkdtemp(); PIDS = os.path.join(D, 'pids.txt')
with open(os.path.join(D, 'config.json'), 'w') as f: json.dump(dict(estado=os.path.join(D, 'estado'), porta_palco=9985), f)
for k in [k for k in os.environ if k.startswith('ZERA_')]: del os.environ[k]                 # senão o teste mexeria no histórico de verdade
os.environ.update(ZERA_CONFIG=os.path.join(D, 'config.json'), PIDS=PIDS); sys.path.insert(0, os.path.join(RAIZ, 'transmissao'))
import maratona as M, config

M.CALADO, M.SEM_PASSO, M.TETO, M.MANUTENCAO, M.ESPERAS, M.CURTAS = 6, 14, 60, 600, (1, 1, 1), 5
ROTEIRO = 'zera,cai,trava,voltas,zera,erro,cai,erro,cai,erro,zera'; vez = [0]; os.environ['FALSO'] = ROTEIRO
for d in (config.LOGS, config.TELAS): os.makedirs(d, exist_ok=True)
class Teste(M.Maratona):
    def abre(s, prog, args, saida):
        os.environ['VEZ'] = str(vez[0]); vez[0] += 1
        return subprocess.Popen([sys.executable, os.path.join(RAIZ, 'testes', 'robo_falso.py'), *args], stdout=saida, stderr=saida, **M.FILHO)
def vivo(pid):
    if not M.WINDOWS:
        try:
            with open('/proc/%d/stat' % pid) as f: return f.read().rsplit(')', 1)[1].split()[0] != 'Z'
        except OSError: return False
    return str(pid) in subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/NH'], capture_output=True, text=True, errors='replace').stdout

feitos = []
def certo(nome, ok, extra=''): feitos.append(bool(ok)); print('ok   ' if ok else 'FALHA', nome, extra, flush=True)
m = Teste(transmite=False); fio = threading.Thread(target=m.rodar, daemon=True); fio.start(); fim = time.time() + 240
while time.time() < fim and m.sit != 'manutencao': time.sleep(1)
h = [(x['fim'], x['motivo']) for x in m.livro.d['hist']]
esperado = [('zerou', ''), ('parou', 'emulador'), ('parou', 'calado'), ('parou', 'sem_progresso'), ('zerou', ''), ('parou', 'erro'), ('parou', 'emulador'), ('parou', 'erro'), ('parou', 'emulador'), ('parou', 'erro')]
certo('recomeça sozinha e anota o motivo de cada parada', h == esperado, h if h != esperado else '%d partidas' % len(h))
certo('depois de 5 falhas seguidas entra em manutenção', m.sit == 'manutencao'); time.sleep(5); certo('e não insiste', vez[0] == 10, vez[0])
certo('fechou todos os "emuladores" que abriu', not any(vivo(int(p)) for p in open(PIDS).read().split()))
open(os.path.join(config.ESTADO, 'RETOMAR'), 'w').close(); fim = time.time() + 30
while time.time() < fim and len(m.livro.d['hist']) < 11: time.sleep(.5)
certo('arquivo RETOMAR volta a jogar', m.livro.d['hist'][-1]['fim'] == 'zerou' and m.livro.d['zerou'] == 3 and m.livro.d['acabadas'] == 11)
certo('recorde e derrotas anotados', m.livro.d['rec']['normal'] == dict(n=1, seg=2) and m.livro.d['hist'][0]['derrotas'] == 1)
open(os.path.join(config.ESTADO, 'PARAR'), 'w').close(); fio.join(40); certo('arquivo PARAR encerra', not fio.is_alive())
r = os.path.join(D, 'cai.jsonl'); open(r, 'w').write('{"t": 5, "ok": true}\n{"t": 777.7, "txt": "x"}\n'); m.livro.nova(r, 'normal'); l = M.Livro(); u = l.d['hist'][-1]
certo('partida cortada por falta de luz entra no histórico', (u['fim'], u['seg'], u['motivo'], l.d['aberta'], l.d['acabadas']) == ('parou', 777, 'interrompida', None, 11), u)
print('%d de %d' % (sum(feitos), len(feitos)), flush=True); os._exit(0 if all(feitos) else 1)
