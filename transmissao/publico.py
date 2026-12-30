"""O que pode sair deste PC. A página só recebe os campos montados aqui, um por um: nada de registro bruto, caminho de arquivo, nome de máquina ou IP.

painel(robo, maratona) junta o que o robô e a maratona mandaram e devolve o dicionário que vai na transmissão."""
import re
import textos

SITUACOES = ('jogando', 'intervalo', 'manutencao', 'parado')
MOTIVOS = {'emulador': 'o emulador fechou', 'calado': 'o robô ficou parado', 'sem_progresso': 'o robô não saía do lugar', 'tempo': 'a partida passou do tempo máximo', 'erro': 'erro no programa', 'desligado': 'desligado para manutenção', 'interrompida': 'o computador reiniciou'}
_RUIM = re.compile(r'[A-Za-z]:[\\/]|\\\\|/(?:home|users|mnt|tmp)/|\b\d{1,3}(?:\.\d{1,3}){3}\b|\S+@\S+\.\S+', re.I)          # caminho, IP, e-mail


def txt(s, n=60):
    s = ''.join(c for c in str(s or '') if c.isprintable()).strip()
    return '' if _RUIM.search(s) else s[:n]
def num(x, lo=0, hi=10 ** 7):
    try: return max(lo, min(hi, int(x)))
    except (TypeError, ValueError): return None
def nome(s): s = txt(s, 14); return s.capitalize() if s.isupper() else s
def mon(m): return dict(n=nome(m.get('nome')), nv=num(m.get('nivel'), 1, 100), hp=num(m.get('hp'), 0, 999), max=num(m.get('hpmax'), 0, 999), st=txt(m.get('status'), 3))


def painel(robo, maratona, ordem=()):
    """ordem = ids dos passos da rota, para saber quanto falta."""
    r, m = robo or {}, maratona or {}; sit = m.get('sit') if m.get('sit') in SITUACOES else 'jogando'; id = r.get('passo'); agora, porque = textos.passo(id, r.get('tipo') or '')
    luta = r.get('luta'); L = None
    if luta:
        j, mot = textos.decisao(luta); e, a = luta.get('eu') or {}, luta.get('ele') or {}; hp = a.get('hp')
        L = dict(contra=txt(textos.adversario(luta), 30), ele=dict(n=nome(a.get('nome')), nv=num(a.get('nivel'), 1, 100), hp=None if hp is None else round(max(0, min(1, float(hp))), 2)), eu=mon(e), jogada=txt(j, 24), motivo=txt(mot, 110), turno=num(luta.get('turno'), 0, 999))
    return dict(sit=sit, ensaio=bool(m.get('ensaio')), vel='acelerada' if m.get('vel') == 'acelerada' else 'normal', partida=num(m.get('partida')), seg=num(r.get('seg')), passo=[ordem.index(id) + 1 if id in ordem else 0, len(ordem)],
                agora=txt(agora, 60), porque=txt(porque, 120), lugar=txt(textos.lugar(r.get('lugar')), 40), leu=txt(r.get('leu'), 160), ins=sorted({num(k, 1, 8) for k in r.get('insignias') or ()}),
                time=[mon(x) for x in (r.get('time') or [])[:6]], luta=L, zerou=num(r.get('zerou')), aviso=MOTIVOS.get(m.get('aviso'), ''))
