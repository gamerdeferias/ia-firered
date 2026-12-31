"""Onde o robô vai se curar em cada passo da rota: nunca num Centro de onde não se volta ao passo. Precisa dos mapas (preparar.py), mas não abre o jogo.

    python testes/testa_cura.py          a rota inteira, em 4 processos
"""
import os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'robo'))
import andar, jogar, mapas, rota
from olho_mapa import Lugar

J = jogar.Jogador


def boneco(p, onde):
    """Um jogador sem emulador, parado em `onde`, no meio do passo p. .foi = Centro escolhido."""
    j = J.__new__(J); j.passo = p; j.mem = dict(bolsa={'LIFT KEY': 1}, time=[]); j.foi = None; j.disse = ''; andar.ONDE = onde; andar.VENCIDOS.clear()
    j.poderes = lambda: rota.poderes(p.id); j.log = lambda *a, **k: setattr(j, 'disse', ' '.join(map(str, a))); j.faz_curar = lambda _: True
    j.ate = lambda alvo, encostar=False: setattr(j, 'foi', next(c for c, a in rota.ENFERMEIRA.items() if a == alvo)) or True
    return j


def vizinho(alvo): return Lugar(*mapas.ao_lado(*jogar.dst(alvo))[0][0], 'Down')


def parte(k, n):
    """Uma fatia da rota, começando cada passo de onde o anterior termina."""
    certo = total = 0; ant = None; casos = []
    for p in rota.ROTA:
        a = p.alvo
        if not a or isinstance(a, list) or len(a) != 4 or not mapas.ao_lado(*jogar.dst(a)): continue
        if ant: casos.append((p, ant))
        ant = vizinho(a)
    if k == 0:                                                # a partida 14: saída do Mt. Moon, vida baixa, o homem do Mega Punch a poucos passos
        casos.append((rota.passo('mega-punch'), Lugar((3, 22), 32, 6, 'Down')))
    for p, onde in casos[k::n] if k else casos[-1:] + casos[:-1][k::n]:
        j = boneco(p, onde); fim = j.destino()
        if j.custo(fim) is None: continue
        t = time.time(); r = j.ir_curar(); t = time.time() - t; total += 1
        ok = j.custo(fim, vizinho(rota.ENFERMEIRA[j.foi])) is not None if j.foi else not r; certo += ok
        if not ok or not j.foi or t > 4: print('ok   ' if ok else 'ERRO ', p.id, '| de', tuple(onde)[:3], '->', j.foi or j.disse, '| %.1f s' % t)
    print('parte %d: %d de %d' % (k, certo, total)); return certo != total


def main():
    if len(sys.argv) > 1: return parte(int(sys.argv[1]), 4)
    ps = [subprocess.Popen([sys.executable, os.path.abspath(__file__), str(k)]) for k in range(4)]
    return max(p.wait() for p in ps)


if __name__ == '__main__': sys.exit(main())
