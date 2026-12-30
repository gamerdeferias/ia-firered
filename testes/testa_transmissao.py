"""Testa a transmissão inteira contra o servidor local, sem emulador nem ROM: quadros inventados entram pela porta do palco e saem na página.

    antes: python transmissao/gerar_token.py
    em outro terminal, dentro da pasta site: npm run local
    python testes/testa_transmissao.py

Não rode com um transmissor de verdade ligado no mesmo servidor: o do teste toma o lugar dele."""
import hashlib, json, os, socket, struct, subprocess, sys, tempfile, threading, time, urllib.request
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [os.path.join(RAIZ, 'robo'), os.path.join(RAIZ, 'transmissao')]
import numpy as np
from websockets.sync.client import connect
from websockets.exceptions import InvalidStatus, ConnectionClosed
import config, formato, palco, transmissor

BASE = config.SERVIDOR.rsplit('/', 1)[0]; PORTA = 9981; feitos = []
if not BASE.startswith(('ws://127.0.0.1', 'ws://localhost')): sys.exit('Este teste só roda contra o servidor local.')
if not os.path.exists(config.TOKEN): sys.exit('Falta o token. Rode antes: python transmissao/gerar_token.py')
with open(config.TOKEN, encoding='utf-8') as f: TOKEN = f.read().strip()


def certo(nome, ok, extra=''): feitos.append(bool(ok)); print('ok   ' if ok else 'FALHA', nome, extra, flush=True)
def abre(caminho, token=None, **k): return connect(BASE + caminho, additional_headers={'Authorization': 'Bearer ' + token} if token else None, compression=None, max_size=2 ** 20, open_timeout=10, **k)
def recusa(caminho, token=None, **k):
    try: abre(caminho, token, **k).close(); return 101
    except InvalidStatus as x: return x.response.status_code
def fechado(ws, seg=5):
    """Espera o servidor fechar e devolve o código."""
    fim = time.time() + seg
    while time.time() < fim and not ws.protocol.close_rcvd: time.sleep(.05)
    return ws.protocol.close_rcvd and ws.protocol.close_rcvd.code


class Visitante:
    def __init__(s): s.bin = []; s.txt = []; s.dec = formato.Decodificador(); s.q = []; s.painel = {}; s.ws = abre('/assistir'); s.t = threading.Thread(target=s.ouve, daemon=True); s.t.start()
    def ouve(s):
        try:
            for m in s.ws:
                if isinstance(m, str): s.txt.append(json.loads(m)); continue
                s.bin.append(m); r = s.dec.mensagem(m); s.painel.update(r[0]); s.q += [hashlib.sha256(x[-1].astype('<u2').tobytes()).hexdigest() for x in r[1]]
        except ConnectionClosed: pass
    def ate(s, cond, seg=12):
        fim = time.time() + seg
        while time.time() < fim:
            if cond(s): return True
            time.sleep(.05)
        return False


def cena(k):
    """Um 'jogo' de mentira: chão quadriculado que rola, com um boneco parado no meio e texto que muda."""
    y, x = np.mgrid[0:160, 0:240]; t = np.zeros((160, 240, 3), np.uint8); c = ((x + 2 * k) // 16 + (y + k) // 16) % 5; t[..., 0] = c * 40; t[..., 1] = 90 + c * 24; t[..., 2] = (x + 2 * k) % 16 * 8
    t[72:96, 112:128] = (240, 80, 40); t[120:150, 8:232] = 248; t[126:140, 16:16 + k * 7 % 200] = (72, 72, 80); return t


class Jogo:
    """Faz o papel do robô: manda quadros e estado para a porta do palco."""
    def __init__(s): s.p = palco.Palco(PORTA); s.vai = True; s.k = 0; s.t0 = time.time(); threading.Thread(target=s.roda, daemon=True).start()
    def roda(s):
        while True:
            time.sleep(1 / 15)
            if not s.vai: continue
            s.k += 1; s.p.apertou('A' if s.k % 30 < 3 else 'Up'); s.p.mostra(cena(s.k))
            if s.k % 8 == 0:
                e = dict(passo='brock', tipo='treinador', seg=time.time() - s.t0, lugar='PEWTER CITY', leu=r'C:\Users\alguem\segredo.txt', insignias=[1], vencidos=3, derrotas=0, time=[dict(nome='WARTORTLE', nivel=18, hp=40, hpmax=55, status='')], extra='nao pode sair')
                s.p.sock.sendto(b'E' + json.dumps(e).encode(), s.p.destino); s.p.sock.sendto(b'M' + json.dumps(dict(partida=7, sit='jogando', vel='normal', aviso=r'D:\x', hist=[dict(n=6, fim='parou', seg=100, derrotas=1, motivo='10.0.0.7')])).encode(), s.p.destino)


def liga():
    t = transmissor.Transmissor(config.SERVIDOR, TOKEN, PORTA); threading.Thread(target=t.rodar, daemon=True).start(); return t
def desliga(t):
    t.fim = True; t.acorda.set(); time.sleep(1.5); t.sock.close()


# ---------- porta de entrada
certo('transmitir sem token é recusado', recusa('/transmitir') == 401)
certo('transmitir com token errado é recusado', recusa('/transmitir', 'x' * 43) == 401)
certo('página de outro site não entra', recusa('/assistir', origin='https://outro.example') == 403)
try: cod = urllib.request.urlopen(BASE.replace('ws', 'http', 1) + '/transmitir').status
except urllib.error.HTTPError as x: cod = x.code
certo('pedido comum no lugar de WebSocket é recusado', cod == 426)

# ---------- dois visitantes
jogo = Jogo(); t = liga(); a, b = Visitante(), Visitante()
certo('os dois visitantes recebem imagem', a.ate(lambda v: len(v.q) > 40) and b.ate(lambda v: len(v.q) > 40), '%d e %d quadros' % (len(a.q), len(b.q)))
ult = a.q[-1]; b.ate(lambda v: ult in v.q); i, j = a.q.index(b.q[len(b.q) // 2]) if b.q[len(b.q) // 2] in a.q else -1, len(b.q) // 2; n = min(len(a.q) - i, len(b.q) - j)
certo('os dois veem os mesmos quadros', i >= 0 and n > 10 and a.q[i:i + n] == b.q[j:j + n], '%d iguais em seguida' % n)
c = Visitante(); certo('quem chega no meio já vê a imagem', c.ate(lambda v: v.q, 2.5))
with tempfile.TemporaryDirectory() as d:
    arq = os.path.join(d, 'm.bin'); msgs = list(a.bin)
    with open(arq, 'wb') as f: f.writelines(struct.pack('<I', len(m)) + m for m in msgs)
    js = json.loads(subprocess.run(['node', os.path.join(RAIZ, 'testes', 'decodifica.mjs'), arq], capture_output=True, text=True, encoding='utf-8', check=True).stdout)
dec = formato.Decodificador(); h = hashlib.sha256(); nq = 0
for m in msgs:
    r = dec.mensagem(m)
    for x in r[1]: h.update(x[-1].astype('<u2').tobytes()); nq += 1
certo('a página decodifica igual ao Python', js['resumo'] == h.hexdigest() and js['quadros'] == nq > 0, '%d quadros' % nq)
bruto = json.dumps(js['painel'])
certo('nada de caminho, IP ou campo desconhecido na página', js['painel'].get('partida') == 7 and not any(x in bruto for x in ('Users', 'segredo', 'D:', '10.0.0.7', 'nao pode sair')))

# ---------- abuso
x = Visitante(); x.ws.send('oi, sou um visitante falante'); certo('visitante que manda mensagem é desligado', x.ate(lambda v: not v.t.is_alive(), 5))

# ---------- queda e volta
antes = len(a.bin); desliga(t); certo('sem transmissor, os visitantes são avisados', a.ate(lambda v: v.txt[-1].get('noar') is False, 8))
k = jogo.k; time.sleep(1); certo('o robô continua sem o transmissor', jogo.k > k + 8)
d_ = Visitante(); certo('com tudo fora do ar, quem chega vê a última imagem', d_.ate(lambda v: v.q and v.txt[0].get('noar') is False, 4))
q0 = len(a.q); t = liga(); certo('o transmissor volta e a mesma janela retoma sozinha', a.ate(lambda v: v.txt[-1].get('noar') is True and len(v.q) > q0 + 15, 15))
jogo.vai = False; n0 = len(a.bin)
certo('robô calado aparece como parado', a.ate(lambda v: v.painel.get('sit') == 'parado', 25), '%d mensagens até lá' % (len(a.bin) - n0)); jogo.vai = True; certo('e volta a jogar quando ele volta', a.ate(lambda v: v.painel.get('sit') == 'jogando', 8))

# ---------- transmissor malcriado (toma o lugar do verdadeiro, que volta sozinho)
desliga(t); w = abre('/transmitir', TOKEN); w.send(b'\x02' + b'x' * (300 * 1024)); certo('mensagem grande demais derruba quem mandou', fechado(w) == 1009)
w = abre('/transmitir', TOKEN); w.send(b'\x09abc'); certo('mensagem de tipo desconhecido também', fechado(w) == 1009)
w1 = abre('/transmitir', TOKEN); w2 = abre('/transmitir', TOKEN); certo('só um transmissor por vez: o novo substitui o velho', fechado(w1) == 4000); w2.close()
print('%d de %d' % (sum(feitos), len(feitos)), flush=True); os._exit(0 if all(feitos) else 1)
