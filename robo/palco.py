"""O palco: mostra ao transmissor o que o robô está vendo e fazendo.

Manda datagramas UDP para uma porta deste próprio PC. É só ida: se ninguém estiver ouvindo, o quadro se perde e o robô nem fica sabendo.
Por isso o robô não depende da transmissão: ela pode cair, travar ou reiniciar no meio da partida.

  b'Q' + cabeçalho + imagem      um quadro (cores de 15 bits do GBA, comprimidas)
  b'E' + JSON                    o que o robô sabe agora: passo da rota, lugar, time, luta
"""
import json, socket, struct, time, zlib
import numpy as np
import config

BOTOES = ('A', 'B', 'Up', 'Down', 'Left', 'Right', 'Start', 'Select', 'L', 'R')      # a ordem é o número do bit
CAB = struct.Struct('<dH')                                                          # hora do quadro, botões apertados desde o quadro anterior
INTERVALO, INTERVALO_ESTADO = .055, .5                                              # segundos
MAIOR = 60000                                                                       # um datagrama não passa de 64 KB; quadro maior que isso é pulado


def cor15(t):
    """RGB (160, 240, 3) -> cor de 15 bits do GBA, uint16."""
    t = t.astype(np.uint16) >> 3; return t[..., 0] << 10 | t[..., 1] << 5 | t[..., 2]


class Palco:
    def __init__(s, porta=None):
        s.destino = ('127.0.0.1', porta or config.PORTA_PALCO); s.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sock.setblocking(False)
        s.jogador = None; s.botoes = 0; s.ultimo = s.ultimo_estado = 0.0; s.erros = 0

    def quer(s): return time.time() - s.ultimo >= INTERVALO
    def apertou(s, teclas):
        for k in teclas.split(',') if teclas else (): s.botoes |= 1 << BOTOES.index(k) if k in BOTOES else 0
    def mostra(s, tela):
        """Nunca levanta erro nem espera: plateia não atrapalha o jogo."""
        agora = time.time(); s.ultimo = agora
        try:
            b = b'Q' + CAB.pack(agora, s.botoes) + zlib.compress(cor15(tela).tobytes(), 1); s.botoes = 0
            if len(b) <= MAIOR: s.sock.sendto(b, s.destino)
            if s.jogador and agora - s.ultimo_estado >= INTERVALO_ESTADO: s.ultimo_estado = agora; s.sock.sendto(b'E' + json.dumps(s.estado(), ensure_ascii=False).encode()[:MAIOR], s.destino)
        except Exception as x:
            s.erros += 1
            if s.erros in (1, 100, 10000): print('  [palco: %r, %d vezes]' % (x, s.erros), flush=True)

    def estado(s):
        import andar, estrategia, mapas, menus
        j = s.jogador; m = j.mem; p = j.passo; l = andar.ONDE
        fala = next((t for t in reversed(menus.falas) if t), None) or next((t for t in reversed(j.falas) if t), '')
        return dict(passo=p and p.id, tipo=p and p.tipo, seg=round(time.time() - j.t0, 1), quadros=j.e.quadros, zerou=j.zerou, lugar=l and mapas.MAPAS[l.mapa].nome, leu=' '.join(fala.split())[-160:],
                    insignias=sorted(m['insignias']), vencidos=len(j.venceu), derrotas=j.perdas, luta=s.luta(j, estrategia),
                    time=[dict(nome=x['nome'], nivel=x['nivel'], hp=x['hp'], hpmax=x['hpmax'], status=x.get('status') or '') for x in m['time']])
    def luta(s, j, estrategia):
        """A luta em andamento: quem está em campo, a última decisão e quanto ele pensou nela."""
        if not j.aberta: return None
        d, L, turnos = j.aberta[4:7]; t = L.get('treinador'); u = turnos[-1] if turnos else None; i, m = d.inimigo or {}, d.eu or {}
        quem = estrategia.D.TREINADORES[t] if t is not None and t < len(estrategia.D.TREINADORES) else None
        return dict(treinador=bool(d.treinador), quem=quem and dict(id=t, classe=quem.classe, nome=quem.nome), turno=len(turnos),
                    ele=dict(nome=i.get('nome'), nivel=i.get('nivel'), hp=i.get('hp_frac')), eu=dict(nome=m.get('nome'), nivel=m.get('nivel'), hp=m.get('hp'), hpmax=m.get('hpmax')),
                    acao=u and [str(x) for x in u['acao']], pensou=dict(estrategia.PENSOU, seg=u['pensei']) if u else None)
