"""O transmissor: recebe do palco o que o robô vê, comprime e manda para o servidor da página, uma mensagem por segundo.

    python transmissao/transmissor.py             usa "servidor" e "token" do config.json

Roda separado do robô. Se a internet cair, ele tenta de novo com espera crescente e o robô continua jogando.
Sem ninguém assistindo, manda só uma imagem por minuto (guarda a última tela no servidor e economiza a cota).
"""
import json, os, random, socket, sys, threading, time, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'robo'))
import numpy as np
from websockets.sync.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException
import config, formato, publico
from palco import CAB

QPS = 15                      # quadros por segundo na página
LOTE = 1.0                    # segundos por mensagem
CHAVE_A_CADA = 10             # mensagens
SOZINHO = 60                  # sem plateia: uma mensagem a cada tantos segundos
MAIOR = 200 * 1024            # o servidor recusa acima de 256 KB
CALADO = 15                   # segundos sem quadro = robô parado
ABRINDO = 120                 # partida nova: o emulador leva um tempo para abrir e mostrar a primeira imagem


def diz(*a): print(time.strftime('%d/%m %H:%M:%S'), *a, flush=True)


class Transmissor:
    def __init__(s, servidor=None, token=None, porta=None):
        s.servidor = servidor or config.SERVIDOR; s.token = token; s.ws = None; s.plateia = 0; s.quer_chave = True; s.robo = {}; s.maratona = {}; s.fila = []; s.ultimo = None; s.bot = 0; s.t_quadro = 0.0; s.t_enviado = None; s.fim = False
        s.trava = threading.Lock(); s.acorda = threading.Event(); s.cod = formato.Codificador(); s.painel_ant = None; s.n = 0; s.conta = dict(bytes=0, msgs=0, quedas=0); s.ordem = ordem()
        s.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sock.bind(('127.0.0.1', porta or config.PORTA_PALCO)); s.sock.settimeout(1)

    # ---------- o que chega do robô
    def ouvir(s):
        while not s.fim:
            try: b = s.sock.recv(65536)
            except TimeoutError: continue
            except ConnectionResetError: continue
            except OSError: return
            try: s.recebe(b)
            except Exception as x: diz('datagrama estranho:', type(x).__name__)
    def recebe(s, b):
        if b[:1] == b'Q':
            t, bot = CAB.unpack_from(b, 1)
            with s.trava:
                s.bot |= bot; s.t_robo = time.time()
                if t - s.t_quadro < 1 / QPS - .012 and t >= s.t_quadro: return
                s.t_quadro = t; s.ultimo = b
                if s.plateia: s.fila = (s.fila + [(t, s.bot, b)])[-4 * QPS:]
                s.bot = 0
        elif b[:1] == b'E':
            r = json.loads(b[1:])
            with s.trava: s.robo = r
        elif b[:1] == b'M':
            m = json.loads(b[1:])
            with s.trava:
                if m.get('partida') != s.maratona.get('partida'): s.robo = {}; s.t_partida = time.time()    # partida nova: o que o robô sabia era da anterior
                s.maratona = m
    t_robo = t_partida = 0.0
    @staticmethod
    def imagem(b): return np.frombuffer(zlib.decompress(b[1 + CAB.size:]), np.uint16).reshape(160, 240)

    # ---------- o que sai para a página
    def painel(s):
        m = s.maratona
        if time.time() - s.t_robo > CALADO and m.get('sit', 'jogando') == 'jogando': m = dict(m, sit='intervalo' if not s.robo and time.time() - s.t_partida < ABRINDO else 'parado')
        with s.trava: return publico.painel(s.robo, m, s.ordem)
    def mensagem(s, chave):
        with s.trava: fila, s.fila = s.fila, []; ult = s.ultimo
        if chave and not fila and ult: fila = [(CAB.unpack_from(ult, 1)[0], 0, ult)]
        if chave and s.cod.ant is None and not fila: return None
        qs = []
        for t, bot, b in fila: qs.append((max(0, min(2000, (t - (s.t_enviado or t)) * 1000)), bot, s.imagem(b))); s.t_enviado = t
        p = s.painel(); igual = {k: v for k, v in p.items() if k != 'seg'}; novo = p if chave or igual != s.painel_ant else {}; s.painel_ant = igual
        b = s.cod.mensagem(qs, novo, chave)
        if len(b) > MAIOR: b = s.cod.mensagem(qs[-1:], p, True)
        return b
    def cuidar(s, ws, viva):
        """Manda enquanto a conexão durar: uma mensagem por LOTE com plateia, uma por SOZINHO sem ninguém, e na hora se alguém precisa da imagem inteira."""
        s.quer_chave = True; ult = sinal = 0.0; k = 0
        while not s.fim:
            passo = LOTE if s.plateia else SOZINHO; s.acorda.wait(min(1, max(.02, ult + passo - time.time()))); s.acorda.clear(); agora = time.time()
            if not viva.is_set(): raise ConnectionError
            if not s.quer_chave and agora - ult < passo - .02: continue
            chave = s.quer_chave or not s.plateia or k >= CHAVE_A_CADA
            if not chave and not s.fila and agora - sinal < 5: ult = agora; continue                # robô calado: basta um sinal de vida a cada 5 s
            b = s.mensagem(chave); ult = sinal = agora
            if b is None: time.sleep(.5); continue                                                    # ainda não vi nenhum quadro
            ws.send(b); s.quer_chave = False; k = 0 if chave else k + 1; s.conta['bytes'] += len(b); s.conta['msgs'] += 1
    def escutar(s, ws, viva):
        """Recados do servidor: quanta gente assiste e se alguém precisa de uma imagem inteira."""
        try:
            for r in ws:
                d = json.loads(r); n = int(d.get('plateia', s.plateia)); s.quer_chave = s.quer_chave or bool(d.get('chave')) or (n > 0 and s.plateia == 0); s.plateia = n; s.acorda.set()
        except Exception: pass
        viva.clear(); s.acorda.set()
    def rodar(s):
        threading.Thread(target=s.ouvir, daemon=True).start(); espera = 1; rel = time.time()
        while not s.fim:
            try:
                with connect(s.servidor, additional_headers={'Authorization': 'Bearer ' + s.token}, open_timeout=15, ping_interval=20, ping_timeout=20, close_timeout=3, max_size=65536, compression=None, user_agent_header='transmissor') as ws:
                    diz('conectado'); ini = time.time(); viva = threading.Event(); viva.set(); threading.Thread(target=s.escutar, args=(ws, viva), daemon=True).start()
                    try: s.cuidar(ws, viva)
                    finally:
                        if time.time() - ini > 30: espera = 1
                        s.plateia = 0; f = ws.protocol.close_rcvd
                        if f and f.code == 4000: diz('outro transmissor tomou o lugar'); espera = 60         # sem isto, dois ligados por engano ficariam se derrubando
            except InvalidStatus as x: diz('o servidor recusou:', x.response.status_code); espera = max(espera, 60) if x.response.status_code in (401, 403) else espera
            except (OSError, WebSocketException, ConnectionError, TimeoutError) as x: diz('caiu:', type(x).__name__)
            if s.fim: break
            s.conta['quedas'] += 1; time.sleep(espera * random.uniform(.8, 1.3)); espera = min(60, espera * 2)
            if time.time() - rel > 3600: rel = time.time(); diz('até agora:', s.conta)


def ordem():
    """Ids dos passos, na ordem da rota. rota.py não usa a ROM, então o transmissor roda em qualquer lugar."""
    import rota
    return [p.id for p in rota.ROTA]


def main():
    try:
        with open(config.TOKEN, encoding='utf-8') as f: token = f.read().strip()
    except OSError: sys.exit('Falta o token. Rode: python transmissao/gerar_token.py')
    if not token or any(c.isspace() for c in token): sys.exit('O arquivo do token está vazio ou estragado.')
    if not config.SERVIDOR.startswith(('wss://', 'ws://127.0.0.1', 'ws://localhost')): sys.exit('O servidor precisa ser wss:// (só este PC pode usar ws://), senão o token viaja aberto.')
    os.makedirs(config.ESTADO, exist_ok=True); t = Transmissor(token=token)
    try: t.rodar()
    except KeyboardInterrupt: t.fim = True


if __name__ == '__main__': main()
