"""Cérebro da luta: decidir(estado, memoria) -> ('golpe', i) | ('item', nome, alvo) | ('trocar', i) | ('fugir',)

Só usa o que a TELA mostra (nome, nível, fração de HP, status, PP, mensagens) e o que se estudou antes (tabelas da ROM).
Sabendo qual é o treinador (a rota diz), o time inimigo e os atributos dele são exatos: o jogo os gera sempre iguais.

Como decide: uma regra rápida (heuristica) joga bem o comum; quando há risco, cada ação possível é jogada até o fim da luta
dezenas de vezes no simulador, sorteando o que a tela não mostra, e fica a que perde menos (e, empatando, a mais rápida).

memoria é um dict que quem joga guarda do começo ao fim da corrida:
  'time'      [ {nome, nivel, hp, hpmax, status, golpes: [nomes], pp: [n], atr: (atk, def, vel, spa, spd) da tela de status}, ... ]  (0 = primeiro)
  'principal' nomes possíveis do atacante principal (padrão: a linha do Squirtle); os outros são ajudantes de HM
  'bolsa'     {nome do item em inglês, como na tela: quantidade}
  'insignias' números das insígnias (1 Brock, 3 Surge, 5 Koga e 7 Blaine aumentam atributos na luta)
  'mensagens' textos lidos desde a última decisão (viram estágios de atributo, confusão, quem desmaiou...)
  'pensar'    TETO de segundos por decisão; decidir() usa só o que a luta pede (zero no óbvio, mais em líder, rival e Liga) e nunca passa de TETO (0,2). 0 = só a regra rápida
Uso: comecar_luta(memoria, treinador=id da rota ou None se selvagem) no começo; decidir() a cada menu de ação;
     proximo(memoria) diz quem entra quando o nosso desmaia; aprender(nome, golpes, novo) diz o que esquecer (None = não aprender).
"""
import math, random, re, time
import dados_rom as D
import simulador as S
from dados_rom import T
from simulador import ATK, DEF, VEL, SPA, SPD, PREC, EVA, OK, SONO, VENENO, QUEIMA, GELO, PARAL, TOXICO, Mon, H

PRINCIPAL = ('SQUIRTLE', 'WARTORTLE', 'BLASTOISE')
_ST = {'': OK, None: OK, 'SLP': SONO, 'PSN': VENENO, 'BRN': QUEIMA, 'FRZ': GELO, 'PAR': PARAL}
_NUM = {n.upper(): i for i, n in enumerate(S.NOMES_ATR)}
_NUM.update({'SPECIAL ATTACK': SPA, 'SPECIAL DEFENSE': SPD, 'SPCL. ATK': SPA, 'SPCL. DEF': SPD, 'ACCURACY': PREC, 'EVASIVENESS': EVA})

# Itens X de cada luta que pede preparo: {treinador: {item: quantos}}. A regra rápida usa isto; a busca pode usar qualquer um da bolsa.
PLANOS = {410: {'X SPECIAL': 4}, 412: {'X SPECIAL': 2, 'X SPEED': 1}, 413: {'X SPECIAL': 3}, 439: {'X SPECIAL': 3, 'em': ('RHYDON', 'PIDGEOT', 'ALAKAZAM', 'GYARADOS')},
          436: {'X SPECIAL': 2, 'X SPEED': 1}, 350: {'X SPECIAL': 1}, 419: {'X SPECIAL': 1}, 418: {'X SPECIAL': 1, 'em': ('MUK', 'WEEZING')}, 433: {'X SPECIAL': 2}, 420: {'X SPECIAL': 1, 'X SPEED': 1}}     # 'em': só contra esses
# lutas em que vale pensar mais: rival, líderes, Giovanni e Liga
IMPORTANTES = frozenset(range(326, 335)) | frozenset(range(426, 441)) | frozenset(range(410, 421)) | {348, 349, 350}
CARGA = (39, 75, 145, 151, 155)
RUIM = {7: .15, 80: .5, 39: .4, 75: .45, 145: .4, 151: .4, 155: .5, 148: .1, 27: .8, 170: .2, 8: .0, 92: .0, 204: .8}     # explosão, recarga, 2 turnos, fúria...
ORDEM_CURA = ['POTION', 'FRESH WATER', 'SUPER POTION', 'SODA POP', 'LEMONADE', 'HYPER POTION', 'MAX POTION', 'FULL RESTORE']
CURA_ST = {SONO: ('AWAKENING', 'FULL HEAL', 'FULL RESTORE'), GELO: ('ICE HEAL', 'FULL HEAL', 'FULL RESTORE'), PARAL: ('PARLYZ HEAL', 'FULL HEAL', 'FULL RESTORE'),
           VENENO: ('ANTIDOTE', 'FULL HEAL'), TOXICO: ('ANTIDOTE', 'FULL HEAL'), QUEIMA: ('BURN HEAL', 'FULL HEAL')}
# quanto vale guardar um item, em segundos de corrida
VALOR_ITEM = {'POTION': 8, 'SUPER POTION': 14, 'HYPER POTION': 20, 'MAX POTION': 28, 'FULL RESTORE': 34, 'LEMONADE': 12, 'FRESH WATER': 8, 'SODA POP': 10, 'X SPECIAL': 10, 'X SPEED': 10, 'X ATTACK': 10,
              'X DEFEND': 10, 'X ACCURACY': 14, 'GUARD SPEC.': 14, 'DIRE HIT': 14, 'REVIVE': 40, 'MAX REVIVE': 80, 'AWAKENING': 8, 'PARLYZ HEAL': 6, 'ANTIDOTE': 4, 'BURN HEAL': 6, 'ICE HEAL': 6, 'FULL HEAL': 16}
PERDA = 1800.0                                                           # segundos que uma derrota custa, para pesar risco contra tempo

# ================================================================= regra rápida (trabalha numa Luta do simulador)
# Limiares da regra rápida, afinados jogando milhares de lutas no simulador: chance de cair neste turno que faz curar; quanto a cura tem de baixar essa chance; quando curar antes de acordar; peso do dano no fim do turno
P = {'morre': .05, 'corta': .6, 'mata_ok': .12, 'dorme': 9, 'resid': 0, 'folga': 0.0, 'sec': .03, 'prec': 0.0, 'xmorre': .05, 'xprov': 1.3, 'par': .9, 'par_max': 2, 'isca': .5, 'isca2': 9, 'levanta': 2, 'entra': 1, 'facil': .7, 'min_aj': 1, 'aj_morre': .05, 'aj_banco': 0, 'aj_isca': 1, 'x_seg': 2, 'x_vale': 1.0, 'giro': .35, 'giro_min': .15, 'elixir': .5, 'elixir_morre': .3}
def _chance(lo, hi, hp): return 1.0 if lo >= hp else 0.0 if hi < hp else (hi - hp + 1) / max(1, hi - lo + 1)
def golpes_uteis(L, a, d):
    """[(i, golpe, dano médio x precisão, chance de derrubar já, precisão)] do atacante a contra d."""
    out = []; n = max(-6, min(6, a.est[PREC] - d.est[EVA])); px, py = S._PREC[n + 6]
    for i, g in enumerate(a.golpes):
        if a.pp[i] <= 0 or g is a.desab or g.poder == 0: continue
        ef = g.efeito
        if ef in (8, 92) or (d.hab in S._ABSORVE and S._ABSORVE[d.hab] == g.tipo): continue
        x, mt = S.dano_previsto(L, a, d, g)
        if x <= 0 or mt == 0: continue
        pr = 1.0 if g.prec == 0 or ef in (17, 78) else min(1.0, g.prec * px / py / 100)
        k = 3 if ef == 29 else 2 if ef in (44, 77) else 1; lo, hi = x * 85 // 100 * k, x * k; cr = .125 if ef in (43, 200, 209) else .0625
        if ef in S.FIXO: lo = hi = x; cr = 0
        elif d.hab in (_SHELL, _BATTLE): cr = 0
        if a.foco: cr = min(.5, cr * 4)
        mata = _chance(lo, hi, d.hp); mata += (1 - mata) * cr * _chance(2 * lo, 2 * hi, d.hp)
        if ef in CARGA and not (ef == 151 and L.clima == 'sol'): mata = 0
        out.append((i, g, (lo + hi) / 2 * pr * RUIM.get(ef, 1), pr * mata, pr))
    return out
_SHELL, _BATTLE = H['SHELL ARMOR'], H['BATTLE ARMOR']

def risco(L, a, d, hps):
    """Chance de a derrubar d NESTE turno se d tiver cada HP da lista (o inimigo escolhe o pior golpe). Também devolve o dano provável."""
    r = [0.0] * len(hps); prov = 0; prio = 0.0; n = max(-6, min(6, a.est[PREC] - d.est[EVA])); px, py = S._PREC[n + 6]
    if a.recarga: return r, 0, 0
    for i, g in enumerate(a.golpes):
        ef = g.efeito
        if g.poder == 0 or a.pp[i] <= 0 or g is a.desab or ef in (8, 92, 89, 144): continue
        if ef in CARGA and a.carrega is not g and not (ef == 151 and L.clima == 'sol'): continue
        x, mt = S.dano_previsto(L, a, d, g)
        if x <= 0: continue
        pr = 1.0 if g.prec == 0 else min(1.0, g.prec * px / py / 100); k = 3 if ef == 29 else 2 if ef in (44, 77) else 1; lo, hi = x * 85 // 100 * k, x * k; cr = .125 if ef in (43, 200, 209) else .0625
        if ef in S.FIXO: lo = hi = x; cr = 0
        for j, hp in enumerate(hps):
            c = _chance(lo, hi, hp); c = pr * (c + (1 - c) * cr * _chance(2 * lo, 2 * hi, hp))
            if c > r[j]: r[j] = c
            if g.prio > 0 and j == 0 and c > prio: prio = c
        m = (lo + hi) / 2 * pr
        if ef != 7 and m > prov: prov = m
    if a.status == SONO: r = [x * .4 for x in r]; prov *= .4
    elif a.status == GELO: r = [x * .2 for x in r]; prov *= .2
    elif a.status == PARAL: r = [x * .75 for x in r]; prov *= .75
    return r, prov, prio

def _cura(b, falta, reserva=()):
    bons = [n for n in ORDEM_CURA if b.get(n, 0) > b_min(reserva, n)]
    return next((n for n in bons if S.CURA[n] >= falta * .85), bons[-1] if bons else None)
def b_min(res, n): return res.get(n, 0) if res else 0

def placar(L, m, o):
    """Quanto vale m contra o: fração do HP dele que tiramos por turno menos a do nosso que ele tira."""
    us = golpes_uteis(L, m, o); d = min(1.0, max((x[2] for x in us), default=0) / max(1, o.hp)); r, prov, _ = risco(L, o, m, (m.hp,)); return d - .8 * min(1.0, prov / max(1, m.hp))
def falta_pp(L, m, o, gs):
    """Quantos golpes a mais este adversário custa porque o golpe bom (o BLIZZARD, que só tem 5 PP) acabou."""
    z = [i for i, x in enumerate(m.pp) if x <= 0 and m.golpes[i].poder and m.golpes[i] is not m.desab]
    if not z: return 0.0
    ohp = max(1, o.hp); agora = min((max(1.0, ohp / max(1.0, x[2])) for x in gs), default=9.0)
    for i in z: m.pp[i] = 1
    tudo = golpes_uteis(L, m, o)
    for i in z: m.pp[i] = 0
    return agora - min((max(1.0, ohp / max(1.0, x[2])) for x in tudo if x[0] in z), default=9.0)
def golpes_que_faltam(L, m, k=None, mais=0):
    """Quantos golpes nossos ainda faltam para derrubar todos os que restam do outro time (contando a precisão), com o atributo k subido em mais."""
    velho = m.est[k] if k is not None else 0; tot = 0.0; campo = L.campo[False]
    if k is not None: m.est[k] = min(6, velho + mais)
    for o in L.time[False]:
        if o.hp <= 0: continue
        us = golpes_uteis(L, m, o); tot += min((max(1, -(-o.hp // max(1.0, x[2] / max(.05, x[4])))) / max(.05, x[4]) for x in us), default=8.0)
    if k is not None: m.est[k] = velho
    return tot
def vale_x(L, m, k):
    """O item X só vale o turno se ele (ou ele e mais um) economiza pelo menos tantos golpes quantos turnos gasta, no time inteiro do adversário; nunca mais de P['x_seg'] seguidos."""
    if L.xseg >= P['x_seg']: return False
    if k not in (ATK, SPA) or not P['x_vale']: return True
    g0 = golpes_que_faltam(L, m); return any(g0 - golpes_que_faltam(L, m, k, n) >= n * P['x_vale'] for n in range(1, P['x_seg'] - L.xseg + 1))
def heuristica(L, ctx):
    """ctx: {'kp': índice do principal, 'fortes': índices de quem luta de verdade, 'x': {item: quantos}, 'reserva': {item: guardar}}"""
    m, o = L.campo[True], L.campo[False]; tm = L.time[True]; b = L.bolsa; kp = ctx['kp']; F = ctx.get('fortes') or (kp,); im = next(i for i, x in enumerate(tm) if x is m)
    if im not in F:
        vivos = [i for i in F if tm[i].hp > 0]
        if not vivos:
            for r in ('REVIVE', 'MAX REVIVE'):
                if b.get(r, 0) > 0: return ('item', r, kp)
            us = golpes_uteis(L, m, o)
            if us: return ('golpe', max(us, key=lambda x: (x[3], x[2]))[0])
        elif not L.selvagem or ctx.get('volta'):
            j = vivos[0] if len(vivos) == 1 else max(vivos, key=lambda i: placar(L, tm[i], o)); p = tm[j]; falta = p.hpmax - p.hp
            cd = [i for i, x in enumerate(tm) if i not in F and x.hp <= 0] if b.get('REVIVE', 0) > P['levanta'] and not L.selvagem else []
            fatal = cd and any(g.poder and S.dano_previsto(L, o, p, g)[0] * .85 >= p.hpmax for g, n in zip(o.golpes, o.pp) if n > 0)      # derruba até de HP cheio (SolarBeam): curar não adianta, levantar outro ajudante sim
            if falta > p.hpmax * .3 and not fatal:
                c = _cura(b, falta, ctx.get('reserva'))
                if c: return ('item', c, j)
            if p.status in CURA_ST:
                c = next((n for n in CURA_ST[p.status] if b.get(n, 0) > 0), None)
                if c: return ('item', c, j)
            if p.hp > p.hpmax * .3 and L.turno > 60: return ('trocar', j)
            if cd: return ('item', 'REVIVE', max(cd, key=lambda i: tm[i].hpmax))      # o principal já está pronto: este turno serve para levantar outro ajudante (mais uma volta)
        k = next((i for i, x in enumerate(m.pp) if x > 0), None)
        return ('golpe', k) if k is not None else ('luta',) if not vivos else ('trocar', vivos[0])
    kp = im                                                               # daqui em diante o "principal" é quem está em campo
    gs = golpes_uteis(L, m, o)
    if not gs:
        if ctx.get('eter') is not False:
            for e in ('ETHER', 'MAX ETHER', 'ELIXIR', 'MAX ELIXIR'):
                if b.get(e, 0) > 0 and sum(m.pp) < 5: return ('item', e, kp)
        k = next((i for i, x in enumerate(m.pp) if x > 0 and m.golpes[i].poder), next((i for i, x in enumerate(m.pp) if x > 0), None))
        return ('golpe', k) if k is not None else ('luta',)
    ohp = max(1, o.hp)
    def nota(x): return round(x[3], 2) * 3 + min(1.0, x[2] / ohp) + P['sec'] * (x[1].efeito in S._SEC) + P['prec'] * x[4] + .06 * (x[1].efeito == 3) + .004 * min(10, m.pp[x[0]])
    best = max(gs, key=nota); mata = best[3]
    if mata > .85:                                                       # vários derrubam: o de maior precisão e que mais sobra PP
        best = max((x for x in gs if x[3] >= mata - .02), key=lambda x: (round(x[4], 2), m.pp[x[0]] / x[1].pp)); mata = best[3]
    if len(F) > 1 and best[2] < ohp * .3 and not m.preso and not m.medo:       # outro forte resolve muito melhor: troca
        ot = [i for i in F if i != im and tm[i].hp > tm[i].hpmax * .5]
        if ot:
            j = max(ot, key=lambda i: placar(L, tm[i], o))
            if placar(L, tm[j], o) > placar(L, m, o) + .3: return ('trocar', j)
    antes = S.velocidade(L, m) > S.velocidade(L, o); falta = m.hpmax - m.hp
    c = _cura(b, falta, ctx.get('reserva')) if falta > 0 else None; hpc = min(m.hpmax, m.hp + S.CURA[c]) if c else m.hp
    fim = 0                                                              # dano certo no fim do turno (veneno, semente)
    if P['resid']: fim = P['resid'] * ((m.hpmax // 8 if m.semente else 0) + (m.hpmax // 8 if m.status in (VENENO, QUEIMA) else m.hpmax * max(1, m.tox) // 16 if m.status == TOXICO else 0))
    (r0, r1), prov, prio = risco(L, o, m, (max(1, m.hp - fim), max(1, hpc - fim)))
    # status que impede de agir
    if m.status in (SONO, GELO) or (m.status == PARAL and not (antes and mata > .8)):
        cs = next((n for n in CURA_ST[m.status] if b.get(n, 0) > b_min(ctx.get('reserva'), n)), None)
        if cs in ('FULL HEAL', 'FULL RESTORE') and prov * 4 < m.hp * P['facil'] and not ctx.get('importante'): cs = None      # adversário fraco: não gasto o remédio caro, ele não me derruba antes de eu agir
        if c and not L.selvagem and r0 > P['dorme'] and r1 < r0 * P['corta'] and hpc - m.hp > prov: return ('item', c, kp)
        if cs and not L.selvagem and (m.status != PARAL or mata < P['par'] and ctx.get('par_n', 0) < P['par_max']): return ('item', cs, kp)      # paralisado ainda age em 75% dos turnos: curo no máximo 2 vezes por luta
    turnos = max(1.0, ohp / max(1.0, best[2]))
    morre = r0 if not antes else (prio + (1 - mata) * r0)                 # quem é mais rápido e derruba não apanha
    if c and not L.selvagem or (c and ctx.get('volta')):
        ganho = hpc - m.hp - prov
        if morre > P['morre'] and r1 < r0 * P['corta'] and (ganho > P['folga'] * m.hpmax or r1 < P['morre']) and not (mata > .9 and morre < P['mata_ok']) and (morre >= P['giro'] or ganho > P['giro_min'] * m.hpmax): return ('item', c, kp)      # curar só para levar o mesmo golpe de volta não sai do lugar (10 FULL RESTORE seguidos no Alakazam, 6 no Dragonite): com risco pequeno, ataca
    lim = P['isca'] if o.carrega else P['isca2']
    if morre > lim and min(r0, r1) > lim and not L.selvagem and not m.preso and not m.medo and mata < .9:      # nem curando aguento (SolarBeam carregado): um ajudante leva o golpe e eu volto de graça
        aj = [i for i, x in enumerate(tm) if i not in F and x.hp > 0]
        cd = [i for i, x in enumerate(tm) if i not in F and x.hp <= 0]
        if cd and len(aj) <= P['aj_isca'] and b.get('REVIVE', 0) >= 2: return ('item', 'REVIVE', max(cd, key=lambda i: tm[i].hpmax))      # último ajudante: trocar gastaria ele e deixaria os REVIVE sem uso; levanto outro, caio, e o ajudante me levanta no turno livre
        if aj: return ('trocar', min(aj, key=lambda i: tm[i].nivel))
    if m.status == TOXICO and m.tox >= 3 and turnos > 1.3 and not L.selvagem or m.confuso and m.hp < m.hpmax * .5 and turnos > 1.3 and not L.selvagem:
        cs = next((n for n in (CURA_ST[TOXICO] if m.status == TOXICO else ('FULL HEAL',)) if b.get(n, 0) > b_min(ctx.get('reserva'), n)), None)
        if cs: return ('item', cs, kp)
    if ctx.get('liga') and P['elixir'] and morre < P['elixir_morre'] and falta_pp(L, m, o, gs) >= P['elixir']:      # Lance de verdade: sem BLIZZARD, o Dragonite custou 19 turnos e 12 curas
        e = next((e for e in ('MAX ELIXIR', 'ELIXIR') if b.get(e, 0) > b_min(ctx.get('reserva'), e)), None)      # (ETHER não: pede para escolher o golpe, e executar() não passa qual)
        if e: return ('item', e, kp)
    if P['min_aj'] and ctx.get('importante') and b.get('REVIVE', 0) >= 2 and morre < P['aj_morre'] and mata < .9 and L.banco(False) >= P['aj_banco']:      # turno seguro e quase sem ajudantes: levanto um (sem ajudante em pé, o REVIVE que sobra na bolsa não salva ninguém)
        cd = [i for i, x in enumerate(tm) if i not in F and x.hp <= 0]
        if cd and sum(x.hp > 0 for i, x in enumerate(tm) if i not in F) < P['min_aj']: return ('item', 'REVIVE', max(cd, key=lambda i: tm[i].hpmax))
    if ctx.get('x') and morre < P['xmorre'] and (not ctx['x'].get('em') or o.nome in ctx['x']['em']):
        ap = m.hp - prov * 1.2
        for x, n in ctx['x'].items():
            if x == 'em': continue
            if isinstance(n, tuple):                                     # (quantos, só contra estes)
                if o.nome not in n[1]: continue
                n = n[0]
            if m.est[S.ITEM_X[x]] < n and b.get(x, 0) > 0 and ap > prov * P['xprov'] and (turnos > 1.2 or L.banco(False) > 1) and vale_x(L, m, S.ITEM_X[x]): return ('item', x, kp)
    return ('golpe', best[0])

class _Pol:
    """Regra rápida com a primeira ação forçada (para as simulações)."""
    __slots__ = ('ctx', 'prim')
    def __init__(s, ctx, prim=None): s.ctx = ctx; s.prim = prim
    def __call__(s, L, mem):
        if s.prim is not None: a, s.prim = s.prim, None; L.xseg = L.xseg + 1 if a[0] == 'item' and a[1] in S.ITEM_X else 0; return a
        a = heuristica(L, s.ctx); L.xseg = L.xseg + 1 if a[0] == 'item' and a[1] in S.ITEM_X else 0; return a
    def proximo(s, L, mem): return _proximo(L, s.ctx['kp'], s.ctx.get('fortes'))
def _proximo(L, kp, F=None):
    """Quem entra: o principal se está bem; senão um ajudante, para ganhar o turno da cura."""
    tm = L.time[True]; fora = L.campo[True]; b = L.bolsa; o = L.campo[False]; F = F or (kp,); aj = [i for i, x in enumerate(tm) if x.vivo() and x is not fora and i not in F]
    fs = [i for i in F if tm[i].vivo() and tm[i] is not fora]
    if fs:
        bons = [i for i in fs if tm[i].hp > tm[i].hpmax * .45]
        if bons and aj and P['entra'] < 1 and o.hp > 0 and not L.selvagem and any(b.get(n, 0) for n in ('HYPER POTION', 'MAX POTION', 'FULL RESTORE')): bons = [i for i in bons if tm[i].hp > .9 * tm[i].hpmax or risco(L, o, tm[i], (tm[i].hp,))[0][0] < P['entra']]
        if bons: return bons[0] if len(bons) == 1 or o.hp <= 0 else max(bons, key=lambda i: placar(L, tm[i], o))
        if not aj or not any(b.get(n, 0) for n in ORDEM_CURA): return max(fs, key=lambda i: tm[i].hp)
    return min(aj, key=lambda i: tm[i].nivel) if aj else (fs[0] if fs else kp)

# ================================================================= busca por simulação
def copiar(L, rng, pol):
    """Cópia independente da luta, para jogar até o fim."""
    n = S.Luta.__new__(S.Luta); n.__dict__.update(L.__dict__); n.rng = rng; n.pol = pol; n.reg = None; n.msgs = []; n.mem = {}; n.gastos = {}; n.seg = 0.0; n.desmaios = 0
    mp = {}; n.time = {}
    for lado in (True, False):
        l = []
        for m in L.time[lado]: c = m.copia() if m.hp > 0 or lado else m; mp[id(m)] = c; l.append(c)
        n.time[lado] = l
    n.campo = {k: mp[id(m)] for k, m in L.campo.items()}; n.bolsa = dict(L.bolsa); n.itens_ia = list(L.itens_ia)
    for k in ('reflect', 'tela', 'salva', 'nevoa', 'espinhos'): setattr(n, k, dict(getattr(L, k)))
    n.futuro = {k: list(v) if v else None for k, v in L.futuro.items()}; n.aprender = _nunca; return n
def _nunca(m, g): return aprender(m.nome, [x.nome for x in m.golpes], g.nome)
def _sortear(L, oculto, rng):
    """Preenche o que a tela não mostra (turnos de sono/confusão, HP exato do inimigo)."""
    if not oculto: return
    m, o = L.campo[True], L.campo[False]
    if o.hp > 0 and oculto.get('hp'): lo, hi = oculto['hp']; o.hp = max(1, rng.randint(lo, max(lo, hi)))
    for x, k in ((m, 'eu'), (o, 'ele')):
        t = oculto.get('t_sono_' + k, 0)
        if x.status == SONO: x.sono = rng.choice([v - t for v in range(2, 6) if v - t >= 1] or [1])
        if x.confuso: x.confuso = rng.choice([v - oculto.get('t_conf_' + k, 0) for v in range(2, 6) if v - oculto.get('t_conf_' + k, 0) >= 1] or [1])
_NIVEL_PP = 0.35
def _jogar(L, ctx, acao, semente, oculto):
    rng = random.Random(semente); n = copiar(L, rng, _Pol(ctx, acao)); _sortear(n, oculto, rng); lim = n.turno + 40
    while n.fim is None and n.turno < lim: n.um_turno()
    v = n.fim == 'venceu'; p = n.time[True][ctx['kp']]; custo = n.seg
    if n.fim == 'perdeu': custo += PERDA
    elif not v:                                                         # não acabou em 40 turnos: estima pelo que sobrou de cada lado
        el = sum(m.hp / m.hpmax for m in n.time[False]) / max(1, len(n.time[False])); eu = p.hp / p.hpmax + .15 * sum(n.bolsa.get(i, 0) for i in ('FULL RESTORE', 'HYPER POTION', 'SUPER POTION'))
        custo += PERDA * el / (el + eu + .01) + 60; v = eu > el
    for it, q in n.gastos.items(): custo += VALOR_ITEM.get(it, 10) * q
    if v:
        custo += 0 if p.hp > 0 else ctx.get('caido', 240)                  # sair da luta com o principal caído custa a ida ao PC e o XP dela
        custo += ctx.get('peso_hp', 14) * (1 - p.hp / p.hpmax)
    return v, custo, v and p.hp > 0, p.hp / p.hpmax if v else 0.0
def candidatas(L, ctx, base):
    m, o = L.campo[True], L.campo[False]; b = L.bolsa; tm = L.time[True]; F = ctx.get('fortes') or (ctx['kp'],); res = ctx.get('reserva'); out = [base]; im = next(i for i, x in enumerate(tm) if x is m)
    def poe(a):
        if a not in out: out.append(a)
    vivos = [i for i in F if tm[i].hp > 0]
    if im in F or not vivos:
        gs = golpes_uteis(L, m, o); mx = max((x[2] for x in gs), default=0)
        for x in gs:
            if x[2] > mx * .35 or x[3] > .3 or x[1].prio > 0 or x[1].efeito in S._SEC: poe(('golpe', x[0]))
        for i, g in enumerate(m.golpes):
            if g.poder == 0 and m.pp[i] > 0 and g.efeito in (1, 33, 66, 67, 84, 49, 23, 18, 19, 59, 35, 65, 136, 13, 10, 11, 51, 54, 52, 53, 50, 32, 132, 133, 134, 187, 111, 167): poe(('golpe', i))
    for j in ([im] if im in F else vivos):
        p = tm[j]; falta = p.hpmax - p.hp
        if falta > p.hpmax * .2:
            c = _cura(b, falta, res)
            if c: poe(('item', c, j))
            g = [n for n in ORDEM_CURA if b.get(n, 0) > b_min(res, n)]
            if g and g[-1] != c: poe(('item', g[-1], j))
        if p.status in CURA_ST or p.confuso:
            c = next((n for n in CURA_ST.get(p.status, ('FULL HEAL',)) if b.get(n, 0) > b_min(res, n)), None)
            if c and (p.status != PARAL or ctx.get('par_n', 0) < P['par_max']): poe(('item', c, j))
    if im in F:
        for x, k in S.ITEM_X.items():
            if b.get(x, 0) > b_min(res, x) and m.est[k] < 6 and k != PREC and vale_x(L, m, k): poe(('item', x, im))
        if not m.preso and not m.medo:
            for j in vivos:
                if j != im: poe(('trocar', j))
            aj = [i for i, x in enumerate(tm) if i not in F and x.hp > 0]
            if aj and (m.hp < m.hpmax * .35 or risco(L, o, m, (m.hp,))[0][0] > .25 or m.semente or m.confuso or min(m.est) < -1): poe(('trocar', min(aj, key=lambda i: tm[i].nivel)))
    else:
        for j in vivos: poe(('trocar', j))
    if ctx.get('liga') and im in F and not all(m.pp) and falta_pp(L, m, o, golpes_uteis(L, m, o)) > 1:
        for e in ('MAX ELIXIR', 'ELIXIR'):
            if b.get(e, 0) > b_min(res, e): poe(('item', e, im)); break
    if ctx.get('importante') and b.get('REVIVE', 0) >= 2:                # levantar um ajudante também é uma jogada
        cd = [i for i, x in enumerate(tm) if i not in F and x.hp <= 0]
        if cd and sum(x.hp > 0 for i, x in enumerate(tm) if i not in F) <= 1: poe(('item', 'REVIVE', max(cd, key=lambda i: tm[i].hpmax)))
    if len(vivos) < len(F):
        for r in ('REVIVE', 'MAX REVIVE'):
            if b.get(r, 0) > b_min(res, r): poe(('item', r, next(i for i in F if tm[i].hp <= 0))); break
    return out
def _obvio(L, ctx, a):
    """A regra rápida já resolve: o golpe derruba com certeza e não há como piorar. Não gasta tempo pensando."""
    m, o = L.campo[True], L.campo[False]
    if a[0] != 'golpe' or m.status in (SONO, GELO, PARAL) or m.confuso: return False
    g = next((x for x in golpes_uteis(L, m, o) if x[0] == a[1]), None)
    if g is None or g[3] < .995: return False
    ult = sum(1 for x in L.time[False] if x.hp > 0) == 1; r = risco(L, o, m, (m.hp,)); antes = S.velocidade(L, m) > S.velocidade(L, o) and not r[2]
    if ult: return antes or r[0][0] == 0
    return not ctx.get('importante') and r[0][0] == 0 and (antes or m.hp - r[1] > m.hpmax * .5) and m.hp > m.hpmax * .5
def _pares(x, y):
    """Quantos segundos y economiza em relação a x: (média, erro padrão), em jogos com a mesma semente."""
    n = min(len(x), len(y)); d = [x[i][1] - y[i][1] for i in range(n)]; mu = sum(d) / n; return mu, (sum((v - mu) ** 2 for v in d) / max(1, n - 1) / n) ** .5
def _espera(mu, dp):
    """Ganho que ainda se pode esperar (s) de uma ação que hoje parece economizar mu +- dp."""
    if dp < 1e-9: return max(0.0, mu)
    z = mu / dp; return dp * math.exp(-z * z / 2) / 2.5066 + mu * .5 * math.erfc(-z / 1.41421)
Z_TROCA = 1.6                                                            # só larga a regra rápida com esta folga (em erros padrão): poucos jogos enganam
PENSOU = {}                                                                # como foi a última decisão, só para mostrar: {'lutas': simuladas, 'opcoes': comparadas, 'chance': de vitória}
def buscar(L, ctx, oculto=None, segundos=.8, jogos=None, semente=None):
    """Melhor ação por simulação. Devolve (ação, chance de vitória estimada). segundos = TETO; o quanto usa depende da luta:
      nada quando o golpe já resolve; meia dúzia de jogos quando todos acabam em vitória folgada; e, havendo perigo, para assim que
      pensar mais custa mais segundos do que ainda se espera ganhar. Só troca a regra rápida por outra ação com vantagem clara (Z_TROCA). jogos = teto de simulações por ação (testes, no lugar do relógio)."""
    base = heuristica(L, ctx); PENSOU.clear()
    if _obvio(L, ctx, base): return base, 1.0
    sem = random.randrange(1 << 30) if semente is None else semente; t0 = time.perf_counter(); fim = t0 + segundos if jogos is None else 9e18; imp = ctx.get('importante'); k = 2 if ctx.get('caido', 240) > 100 else 0; rs = []
    def joga(a, l, n):
        while len(l) < n and (len(l) < 4 or time.perf_counter() < fim): l.append(_jogar(L, ctx, a, sem + len(l), oculto))
    if any(L.campo[True] is L.time[True][i] for i in ctx.get('fortes') or (ctx['kp'],)):
        for n in ((8, 24, 64) if imp else (6, 16, 32)):                     # a regra rápida ganha todas? Quanto mais apertado, mais confere
            if jogos is not None and n > max(24, jogos): break
            joga(base, rs, n)
            if not all(r[k] for r in rs) or time.perf_counter() > fim: break
            if min(r[3] for r in rs) > (.55 if imp else .35): break
        if all(r[k] for r in rs) and not ctx.get('sempre'): PENSOU.update(lutas=len(rs), opcoes=1, chance=1.0); return base, 1.0
    vivas = [a for a in candidatas(L, ctx, base) if a != base]; res = {a: [] for a in vivas}; n = 8; teto = jogos or 400; melhor = base
    while vivas:
        joga(base, rs, n)
        for a in vivas: joga(a, res[a], n)
        q = {a: _pares(rs, res[a]) for a in vivas if len(res[a]) >= 4}
        if not q: break
        ordem = sorted(q, key=lambda a: -q[a][0]); a = ordem[0]; mu, dp = q[a]; melhor = a if len(res[a]) >= 8 and mu > max(.5, Z_TROCA * dp) else base
        if n >= teto or time.perf_counter() > fim or (melhor != base and mu > 3 * dp and (len(ordem) == 1 or _espera(*_pares(res[a], res[ordem[1]])) < 1)): break
        ts = (time.perf_counter() - t0) / (len(rs) + sum(len(l) for l in res.values())) if jogos is None else .004
        vivas = [b for b in ordem if _espera(*q[b]) > ts * n][:max(2, (len(ordem) + 1) // 2)]; n = min(teto, n * 2)
    l = rs if melhor == base else res[melhor]; c = sum(x[0] for x in l) / len(l) if l else None; PENSOU.update(lutas=len(rs) + sum(len(x) for x in res.values()), opcoes=1 + len(res), chance=c); return melhor, c

# ================================================================= da tela para a luta simulada
_SOBE = re.compile(r"(foe |wild )?([^\s']+?)'s\s+(attack|defense|speed|sp\. ?atk|sp\. ?def|special attack|special defense|accuracy|evasiveness)\s*(sharply |harshly )?(rose|fell)", re.I)
_ITEMX = re.compile(r"the\s+(attack|defense|speed|sp\. ?atk|sp\. ?def|accuracy|evasiveness)\s+of\s+(foe )?(\S+)\s+(sharply |harshly )?(rose|fell)", re.I)
def _zerada(treinador=None):
    return dict(treinador=treinador, eu=[0] * 7, ele=[0] * 7, conf_eu=0, conf_ele=0, sono_eu=0, sono_ele=0, tox_eu=0, tox_ele=0, seed_eu=False, seed_ele=False, preso=0, foco=False, clima=None, clima_n=0, telas={}, ativo=None, alvo=None,
                caidos=[], hp={}, st={}, itens=0, turno=0, pend=None, viu=(), xseg=0, ultimo=None, recarga=False, sem={}, fugas=0, carrega=None, de_treinador=False, entrou=None, caiu=None, pedidos=[])
LIGA = (410, 411, 412, 413, 438, 439, 440)                                 # sem Centro entre as lutas: aqui o ELIXIR se paga
def comecar_luta(mem, treinador=None): mem['luta'] = _zerada(treinador); mem['mensagens'] = []
def _meu(mem, nome): return any(nome.upper() in (p['nome'].upper(), (p.get('apelido') or '').upper()) for p in mem.get('time', ()))
def _mexe(L, quem, atr, forte, sentido):
    k = _NUM[re.sub(r'sp\. ?', 'SP. ', atr, flags=re.I).upper()]; n = (2 if forte else 1) * (1 if sentido.lower() == 'rose' else -1); L[quem][k] = max(-6, min(6, L[quem][k] + n))
    if quem == 'eu' and n > 0: L['viu'] = (L['viu'] or ()) + (k,)
def _em_campo(tm, L, nome, caiu=False):
    """Índice no time de quem está na luta com esse nome (None se não há). Dois iguais: o ativo, senão o primeiro, e só entre os que estão de pé.
    caiu = quem é o do "X fainted!": quem acabei de mandar entrar ou o ativo, mesmo que a tela do time, lida antes da frase, já o mostre com 0."""
    v = [k for k, p in enumerate(tm) if (nome or '').upper() in (p['nome'].upper(), (p.get('apelido') or '-').upper())]
    if caiu: return next((k for k in (L['entrou'], L['ativo']) if k in v), v[0] if v else None)
    v = [k for k in v if tm[k].get('hp')] or v; return L['ativo'] if L['ativo'] in v else v[0] if v else None
def mensagem(mem, texto):
    """Atualiza o que sabemos da luta com um texto lido na tela."""
    t = ' '.join(texto.replace('’', "'").split()); L = mem.setdefault('luta', _zerada()); b = t.lower(); ele = b.startswith(('foe ', 'wild ')); q = 'ele' if ele else 'eu'
    for m in _SOBE.finditer(t): _mexe(L, 'ele' if m.group(1) else 'eu', m.group(3), m.group(4), m.group(5))
    for m in _ITEMX.finditer(t): _mexe(L, 'ele' if m.group(2) else 'eu', m.group(1), m.group(4), m.group(5))
    m = re.search(r"intimidate cuts (foe )?(\S+?)'s attack", b)
    if m: x = L['ele' if m.group(1) else 'eu']; x[ATK] = max(-6, x[ATK] - 1)
    if 'became confused' in b: L['conf_' + q] = 1
    if 'snapped out' in b: L['conf_' + q] = 0
    if 'fell asleep' in b or 'went to sleep' in b: L['sono_' + q] = 0
    if 'badly poisoned' in b: L['tox_' + q] = 1
    if 'was seeded' in b: L['seed_' + q] = True
    if 'stat changes were eliminated' in b: L['eu'] = [0] * 7; L['ele'] = [0] * 7
    if 'getting pumped' in b and not ele: L['foco'] = True
    if ('wrapped by' in b or 'was trapped' in b or 'squeezed' in b or 'clamped' in b) and not ele: L['preso'] = 4
    if 'started to rain' in b or 'used rain dance' in b: L['clima'], L['clima_n'] = 'chuva', 5
    elif 'sunlight got bright' in b or 'used sunny day' in b: L['clima'], L['clima_n'] = 'sol', 5
    elif 'started to hail' in b or 'used hail' in b: L['clima'], L['clima_n'] = 'granizo', 5
    elif 'sandstorm brewed' in b or 'used sandstorm' in b: L['clima'], L['clima_n'] = 'areia', 5
    elif 'rain stopped' in b or 'sunlight faded' in b or 'hail stopped' in b or 'sandstorm subsided' in b: L['clima'] = None
    if 'used light screen' in b: L['telas'][('tela', not ele)] = 5
    if 'used reflect' in b: L['telas'][('reflect', not ele)] = 5
    if 'must recharge' in b and ele: L['recarga'] = False
    m = re.match(r'(foe|wild) (\S+) used (.+?)[!.]', b)
    if ele and re.search(r'took in sunlight|whipped up a whirlwind|is glowing|lowered its head|flew up high|dug a hole|hid underwater|sprang up', b): L['carrega'] = L['ultimo']      # golpe de 2 turnos: bate no próximo
    if m: L['carrega'] = None; L['ultimo'] = m.group(3).upper(); L['recarga'] = L['ultimo'] in ('HYPER BEAM', 'BLAST BURN', 'HYDRO CANNON', 'FRENZY PLANT')
    if L['treinador'] is not None and not ele and re.search(r' used (full restore|hyper potion|super potion|max potion|potion|full heal|x \w+|guard spec\.?|dire hit)', b) and not _meu(mem, b.split(' ')[0]): L['itens'] += 1
    if not ele and (m := re.search(r'^(\S+) fainted', b)):                  # um dos nossos caiu: fica com 0 de HP também na memória
        k = _em_campo(mem.get('time', ()), L, m.group(1), True)
        if k is not None: mem['time'][k].update(hp=0, status=''); L['caiu'] = k
    if ele and ' fainted' in b and L['alvo'] is not None:
        if L['alvo'] not in L['caidos']: L['caidos'].append(L['alvo'])
        L['ele'] = [0] * 7; L['conf_ele'] = 0; L['seed_ele'] = False; L['carrega'] = None; L['alvo'] = None

def reconstruir(estado, mem):
    """Monta a Luta do simulador com o que se sabe. Devolve (luta, oculto, índice do principal)."""
    L = mem.setdefault('luta', _zerada()); tm = mem['time']; e, f = estado['eu'], estado['inimigo']
    for t in mem.get('mensagens') or (): mensagem(mem, t)
    mem['mensagens'] = []
    if L['pend'] is not None:                                             # item X usado e o texto não foi lido: conta mesmo assim
        if L['pend'] not in (L['viu'] or ()): L['eu'][L['pend']] = min(6, L['eu'][L['pend']] + 1)      # (o MINIMIZE do Muk contava como se fosse o nosso X SPECIAL, e saíam 4 seguidos)
        L['pend'] = None
    L['viu'] = (); L['turno'] += 1
    i = (L['ativo'] if e['nome'] is None else _em_campo(tm, L, e['nome'])) or 0      # nome que não deu para ler: continua o mesmo
    if L['ativo'] is not None and i != L['ativo']: L['eu'] = [0] * 7; L['conf_eu'] = 0; L['seed_eu'] = False; L['preso'] = 0; L['foco'] = False; L['sem'] = {k: v for k, v in L['sem'].items() if isinstance(k, str)}
    L['ativo'] = i; p = tm[i]
    if e.get('nivel') and e['nivel'] != p['nivel']: p['nivel'] = e['nivel']; p['atr'] = None if not p.get('atr_vivo') else p['atr']
    for k in ('hp', 'hpmax'):
        if e.get(k) is not None: p[k] = e[k]
    if 'status' in e: p['status'] = e['status'] or ''                     # sem símbolo na tela o olho manda None: é "sem status", não "não li"
    if estado.get('golpes'): p['golpes'] = [g['nome'] for g in estado['golpes']]; p['pp'] = [g['pp'] for g in estado['golpes']]
    kp = next((k for k, x in enumerate(tm) if x['nome'] in mem.get('principal', PRINCIPAL)), 0)
    eus = []
    for x in tm:
        m = Mon(x['nome'], x['nivel'], x.get('iv') or (12,) * 6, x.get('nat') or 0, x['golpes'], hab=x.get('hab'), ev=x.get('ev') or (0,) * 6)
        if x.get('atr'): m.atr = list(x['atr'])
        m.eu = True; m.hpmax = x.get('hpmax') or m.hpmax; m.hp = min(m.hpmax, x.get('hp', m.hpmax)); m.status = _ST.get(x.get('status'), OK); m.pp = list(x.get('pp') or m.pp); eus.append(m)
    # inimigo
    t = L['treinador']; eles = S.time_do_treinador(t) if t is not None else [Mon(f['nome'], f['nivel'])]; k = None
    for j, m in enumerate(eles):
        if j in L['caidos']: m.hp = 0; continue
        if j in L['hp']: m.hp = max(1, L['hp'][j]); m.status = L['st'].get(j, OK)
        if k is None and m.nome == f['nome'] and m.nivel == f['nivel']: k = j
    if L['alvo'] is not None and L['alvo'] < len(eles) and L['alvo'] not in L['caidos'] and eles[L['alvo']].nome == f['nome'] and eles[L['alvo']].nivel == f['nivel']: k = L['alvo']
    if k is None: k = next((j for j, m in enumerate(eles) if m.nome == f['nome'] and j not in L['caidos']), None)
    if k is None: eles.append(Mon(f['nome'], f['nivel'])); k = len(eles) - 1
    if L['alvo'] is not None and k != L['alvo']: L['ele'] = [0] * 7; L['conf_ele'] = 0; L['seed_ele'] = False; L['sono_ele'] = 0; L['recarga'] = False; L['carrega'] = None
    L['alvo'] = k; o = eles[k]; fr = f['hp_frac']; o.hp = max(1, round(o.hpmax * fr)); o.status = _ST.get(f.get('status'), OK); L['hp'][k] = o.hp; L['st'][k] = o.status
    n = S.Luta.__new__(S.Luta); n.rng = random; n.time = {True: eus, False: eles}; n.pol = None; n.insignias = set(mem.get('insignias', ())); n.bolsa = {a: q for a, q in mem.get('bolsa', {}).items() if q > 0 and L['sem'].get(a, 0) < L['turno']}
    n.tr = D.TREINADORES[t] if t is not None else None; n.selvagem = t is None and not estado.get('treinador') and not mem.get('de_treinador') and not L['de_treinador']; n.itens_ia = [x.nome for x in n.tr.itens] if n.tr else []
    for j in range(min(L['itens'], len(n.itens_ia))): n.itens_ia[j] = None
    n.ia = n.tr.ia if n.tr else 0; n.clima = L['clima']; n.clima_n = L['clima_n'] if L['clima'] else 0; n.reflect = {True: 0, False: 0}; n.tela = {True: 0, False: 0}; n.salva = {True: 0, False: 0}; n.nevoa = {True: 0, False: 0}
    for (nome, lado), q in list(L['telas'].items()):
        if q > 0: getattr(n, nome)[lado] = q; L['telas'][(nome, lado)] = q - 1
    n.espinhos = {True: 0, False: 0}; n.futuro = {True: None, False: None}; n.turno = L['turno']; n.seg = 0.0; n.mem = {}; n.reg = None; n.msgs = []; n.aprender = _nunca; n.fugas = 0; n.gastos = {}; n.fim = None; n.desmaios = 0; n.xseg = L.get('xseg', 0)
    n.campo = {True: eus[i], False: o}; m = eus[i]; m.lutou = True; m.est = list(L['eu']); o.est = list(L['ele']); m.primeiro = o.primeiro = False; m.confuso = 2 if L['conf_eu'] else 0; o.confuso = 2 if L['conf_ele'] else 0
    m.semente = L['seed_eu']; o.semente = L['seed_ele']; m.preso = L['preso']; m.foco = L['foco']; o.recarga = L['recarga']; o.carrega = next((g for g in o.golpes if g.nome == L['carrega']), None); o.primeiro = L['turno'] <= 1
    for q, x in (('eu', m), ('ele', o)):
        if x.status != VENENO: L['tox_' + q] = 0
        elif L['tox_' + q]: x.status = TOXICO; x.tox = min(15, L['tox_' + q]); L['tox_' + q] += 1
    if L['clima_n']: L['clima_n'] -= 1
    if L['preso']: L['preso'] -= 1
    for j in range(len(m.golpes)):                                        # golpe que o jogo recusou há pouco (Disable, Torment): conta como sem PP, se houver outro
        if L['sem'].get(j, 0) >= L['turno'] and any(m.pp[q] > 0 and L['sem'].get(q, 0) < L['turno'] for q in range(len(m.golpes))): m.pp[j] = 0
    oculto = dict(hp=(int(o.hpmax * max(0, fr - 1 / 48)) + 1, max(1, min(o.hpmax, int(o.hpmax * (fr + 1 / 48))))) if fr < 1 else None, t_sono_eu=L['sono_eu'], t_sono_ele=L['sono_ele'], t_conf_eu=max(0, L['conf_eu'] - 1), t_conf_ele=max(0, L['conf_ele'] - 1))
    for q, x in (('eu', m), ('ele', o)):
        L['sono_' + q] = L['sono_' + q] + 1 if x.status == SONO else 0
        if L['conf_' + q]: L['conf_' + q] = min(4, L['conf_' + q] + 1)
    return n, oculto, kp

# Medido no simulador (rival de Cerulean, do navio, Koga e campeão, 60 lutas cada): 0,15 s, 0,4 s e 0,8 s por decisão vencem o mesmo; só a regra rápida perde de 10 a 25 pontos em 3 das 4.
TETO = .2
_DELE = {'SQUIRTLE': ('BULBASAUR', 'IVYSAUR', 'VENUSAUR'), 'CHARMANDER': ('SQUIRTLE', 'WARTORTLE', 'BLASTOISE'), 'BULBASAUR': ('CHARMANDER', 'CHARMELEON', 'CHARIZARD')}
_LINHA = {n: b for b, l in (('SQUIRTLE', ('SQUIRTLE', 'WARTORTLE', 'BLASTOISE')), ('CHARMANDER', ('CHARMANDER', 'CHARMELEON', 'CHARIZARD')), ('BULBASAUR', ('BULBASAUR', 'IVYSAUR', 'VENUSAUR'))) for n in l}
def identificar(mem, nome, nivel):
    """Acerta mem['luta']['treinador'] pelo primeiro Pokémon que saiu, quando o texto não bastou (rival e campeão têm nome escolhido; Giovanni aparece 3 vezes)."""
    L = mem['luta']; t = L['treinador']; tem = lambda k: [(p.especie.nome, p.nivel) for p in D.TREINADORES[k].time]
    if not nome or t is None and not L['de_treinador']: return
    if t is not None and t < len(D.TREINADORES) and ((nome, nivel) in tem(t) or L['turno'] > 1 and nome in [n for n, _ in tem(t)]): return
    if L['turno'] > 1 and t is not None: return
    c = [k for k in sorted(IMPORTANTES) if k < len(D.TREINADORES) and tem(k)[:1] == [(nome, nivel)]]
    ini = next((_LINHA[p['nome']] for p in mem['time'] if p['nome'] in _LINHA), None)
    if len(c) > 1 and ini: c = [k for k in c if any(n in _DELE[ini] for n, _ in tem(k))] or c
    if c: L['treinador'] = c[0]
def decidir(estado, mem):
    L = mem.setdefault('luta', _zerada()); identificar(mem, estado['inimigo'].get('nome'), estado['inimigo'].get('nivel'))
    n, oculto, kp = reconstruir(estado, mem); mem['ult_estado'] = estado; L = mem['luta']; ctx = dict(kp=kp, caido=0 if L['treinador'] in (438, 439, 440) else 60 if L['treinador'] in (326, 327, 328) else 240, fortes=fortes(mem), x=PLANOS.get(L['treinador']), reserva=mem.get('reserva'), par_n=L.get('par_n', 0), liga=L['treinador'] in LIGA, importante=L['treinador'] in IMPORTANTES); mem['ultima'] = None
    PENSOU.clear()
    if n.selvagem and mem.get('fugir_selvagem', True) and not mem.get('treinando'): return ('fugir',)
    pensar = min(mem.get('pensar', TETO), TETO)
    if n.selvagem or not (pensar or mem.get('jogos')): a = heuristica(n, ctx)
    else: a, mem['ultima'] = buscar(n, ctx, oculto, pensar, mem.get('jogos'))
    if a[0] == 'item' and a[1] in S.ITEM_X: L['pend'] = S.ITEM_X[a[1]]; L['xseg'] = L.get('xseg', 0) + 1
    else: L['xseg'] = 0
    if a == ('luta',): a = ('golpe', 0)
    return a

def chance_bola(especie, frac, status='', bola=1.0):
    """Chance de uma Poké Ball segurar (bola: Great 1.5, Ultra 2) com a barra de HP em frac."""
    a = D.E(especie).captura * bola * (3 - 2 * frac) / 3 * (2 if status in ('SLP', 'FRZ') else 1.5 if status else 1)
    return 1.0 if a >= 255 else ((1048560 / (16711680 / max(a, 1)) ** .25) / 65536) ** 4
def pegar(estado, mem):
    """Selvagem que queremos: ('bola',) ou ('golpe', i) para enfraquecer antes, sem risco de derrubar. Com a vida cheia uma Poké Ball num Rattata pega só 33%."""
    n, _, _ = reconstruir(estado, mem); m, o = n.campo[True], n.campo[False]; f = estado['inimigo']; st = f.get('status') or ''; p0 = chance_bola(f['nome'], f['hp_frac'], st); bom = None
    for i, g in enumerate(m.golpes):
        if m.pp[i] <= 0 or not g.poder: continue
        hi = S.dano_previsto(n, m, o, g)[0]; lo = hi * .85
        if hi <= 0 or hi * 1.1 >= o.hp: continue
        p1 = chance_bola(f['nome'], max(.02, (o.hp - (lo + hi) / 2) / o.hpmax), st) * (g.prec or 100) / 100 + p0 * (1 - (g.prec or 100) / 100); ganho = 1 / p0 - 1 / p1
        if ganho > .35 and (bom is None or ganho > bom[0]): bom = (ganho, i)
    return ('golpe', bom[1]) if bom else ('bola',)

def fortes(mem):
    """Índices de quem luta de verdade: o principal e quem tem nível perto dele (ajudante de HM não conta)."""
    tm = mem['time']; kp = next((k for k, x in enumerate(tm) if x['nome'] in mem.get('principal', PRINCIPAL)), 0); alto = max(tm[kp]['nivel'], 1)
    return tuple([kp] + [i for i, x in enumerate(tm) if i != kp and x['nivel'] >= alto * mem.get('corte_forte', .7)])
def proximo(mem, estado=None):
    """Quem mandar quando o nosso desmaia (índice no time). estado: o último da tela, para comparar com o inimigo."""
    if estado is None: estado = mem.get('ult_estado')
    tm = mem['time']; vida = [p['hp'] for p in tm]; n, _, kp = reconstruir(estado, mem) if estado else (None, None, 0)
    for p, h in zip(tm, vida): p['hp'] = h                                   # o estado é de antes do desmaio; a tela do time, que já li, é de agora
    L = mem.get('luta') or _zerada(); caiu = L['caiu'] if L['caiu'] is not None else L['entrou'] if L['entrou'] is not None else L['ativo']      # quem eu acabei de mandar entrar pode ter caído na entrada
    if n is not None: tm[caiu]['hp'] = 0
    if n is None:
        F = fortes(mem); v = [i for i in F if tm[i]['hp'] > 0]; return v[0] if v else next((i for i, p in enumerate(tm) if p['hp'] > 0), 0)
    for i, p in enumerate(tm): n.time[True][i].hp = p['hp']
    n.campo[True] = n.time[True][caiu]; return _proximo(n, kp, fortes(mem))

# ================================================================= golpes novos
# valor de cada golpe para o principal; o que não está aqui vale 0 (recusar)
VALOR = {'SURF': 100, 'ICE BEAM': 95, 'BLIZZARD': 80, 'EARTHQUAKE': 90, 'WATER PULSE': 60, 'BITE': 59, 'WATER GUN': 40, 'BUBBLE': 20, 'MEGA PUNCH': 55, 'STRENGTH': 62, 'BRICK BREAK': 58, 'DIG': 57, 'SECRET POWER': 56,
         'TACKLE': 15, 'TAIL WHIP': 2, 'WITHDRAW': 0, 'RAPID SPIN': 5, 'RAIN DANCE': 3, 'SKULL BASH': 10, 'HYDRO PUMP': 30, 'BODY SLAM': 66, 'RETURN': 64,
         'EMBER': 40, 'FLAMETHROWER': 100, 'METAL CLAW': 45, 'SLASH': 66, 'SCRATCH': 15, 'FIRE SPIN': 5, 'DRAGON RAGE': 30, 'WING ATTACK': 60, 'FLY': 50, 'HEAT WAVE': 60, 'SMOKESCREEN': 3, 'GROWL': 1, 'FIRE BLAST': 90,
         'VINE WHIP': 45, 'RAZOR LEAF': 80, 'SLEEP POWDER': 70, 'LEECH SEED': 50, 'SLUDGE BOMB': 75, 'POISONPOWDER': 4, 'SOLARBEAM': 40, 'GIGA DRAIN': 78, 'GROWTH': 20, 'CUT': 30}
FAMILIA = {'GROUND': ('DIG', 'EARTHQUAKE'), 'WATER': ('WATER GUN', 'BUBBLE', 'WATER PULSE', 'SURF', 'HYDRO PUMP'), 'FIRE': ('EMBER', 'FLAMETHROWER', 'FIRE SPIN', 'FIRE BLAST'), 'GRASS': ('VINE WHIP', 'RAZOR LEAF', 'GIGA DRAIN', 'SOLARBEAM'),
           'NORMAL': ('TACKLE', 'SCRATCH', 'MEGA PUNCH', 'STRENGTH', 'SECRET POWER', 'BODY SLAM', 'RETURN', 'SLASH', 'CUT', 'RAPID SPIN', 'SKULL BASH')}
def aprender(nome, golpes, novo):
    """None = não aprender; senão o índice do golpe a esquecer."""
    v = VALOR.get(novo, 0)
    for f in FAMILIA.values():                                             # um golpe só de cada família: o melhor
        if novo in f:
            t = [i for i, g in enumerate(golpes) if g in f]
            if t:
                i = min(t, key=lambda i: VALOR.get(golpes[i], 0)); return i if VALOR.get(golpes[i], 0) < v else None
    k = min(range(len(golpes)), key=lambda i: VALOR.get(golpes[i], 0)); return k if v > VALOR.get(golpes[k], 0) else None


# ================================================================= ligação com o simulador (só para validar)
class Politica:
    """Faz o simulador jogar com decidir(): passa só o estado da tela, as mensagens e o que a tela de status mostra."""
    def __init__(s, mem=None): s.mem = mem if mem is not None else {}; s.mem.setdefault('pensar', 0)
    def _sincroniza(s, L):
        tm = s.mem.setdefault('time', []); del tm[len(L.time[True]):]
        for k, m in enumerate(L.time[True]):
            if k >= len(tm): tm.append({})
            tm[k].update(nome=m.nome, nivel=m.nivel, hp=m.hp, hpmax=m.hpmax, golpes=[g.nome for g in m.golpes], pp=list(m.pp), status=S.SIGLA[m.status], atr=tuple(m.atr), atr_vivo=True, hab=m.hab)
        s.mem['bolsa'] = L.bolsa; s.mem['insignias'] = L.insignias
    def comecar(s, L): s._sincroniza(L); comecar_luta(s.mem, L.tr.id if L.tr and not L.selvagem else None); s.mem['luta']['ativo'] = L.time[True].index(L.campo[True])
    def __call__(s, L, _m):
        s._sincroniza(L); u = getattr(s, 'ult', None); m = L.mem.get('mensagens', [])
        if u and u[0] == 'item' and u[1] in S.ITEM_X: m = [t for t in m if not re.match(r"(?!Foe )\S+'s .*rose", ' '.join(t.split()))]      # no jogo de verdade o texto do item passa na tela da bolsa e não chega ao diário
        s.mem['mensagens'] = m; s.ult = decidir(L.estado(), s.mem); return s.ult
    def proximo(s, L, _m): s._sincroniza(L); s.mem['luta']['ativo'] = L.time[True].index(L.campo[True]); s.mem['mensagens'] = []; st = L.estado(); st['inimigo']['hp_frac'] = max(st['inimigo']['hp_frac'], 1 / 48); return proximo(s.mem, st)

# ================================================================= ligação com menus.lutar (jogo de verdade)
def novo_mon(nome, nivel, golpes=None, hp=None, hpmax=None, **k):
    """Entrada de memoria['time']. Sem golpes, supõe os que a espécie sabe nesse nível."""
    m = Mon(nome, nivel, (12,) * 6, 0); gs = golpes or [g.nome for g in m.golpes]
    return dict(nome=nome, nivel=nivel, hpmax=hpmax or m.hpmax, hp=m.hpmax if hp is None else hp, golpes=list(gs), pp=[D.G(g).pp for g in gs], status='', **k)
def _vida(p, t):
    """HP de um Pokémon lido na tela do time. Com 'FNT' a tela não mostra número: 'vivo' False vale 0."""
    if t.get('hpmax'): p['hpmax'] = t['hpmax']
    if t.get('vivo') is False or t.get('status') == 'FNT': p['hp'] = 0; p['status'] = ''
    elif t.get('hp') is not None: p['hp'] = t['hp']
def _tira(l, nome):
    """Tira da lista e devolve o primeiro com esse nome (None se não há): dois iguais no time são dois, cada um com a sua vida."""
    i = next((i for i, p in enumerate(l) if p['nome'] == nome), None); return None if i is None else l.pop(i)
def olhar_time(mem, tela_time):
    """Atualiza memoria['time'] com menus.ver_time(e): mesma ordem da tela; quem não estava entra."""
    ant = list({id(p): p for p in mem.get('time', ())}.values()); out = []
    for t in tela_time:
        p = _tira(ant, t['nome']) or novo_mon(t['nome'], t['nivel'] or 5); out.append(p)
        for k in ('nivel', 'hp', 'hpmax'):
            if t.get(k) is not None:
                if k == 'nivel' and t[k] != p['nivel']: p['atr'] = None
                p[k] = t[k]
        p['status'] = t.get('status') or ''; _vida(p, t)
    mem['time'] = out; return out
def curou(mem):
    """Passou no Centro Pokémon: HP, PP e status cheios."""
    for p in mem['time']: p['hp'] = p['hpmax']; p['status'] = ''; p['pp'] = [D.G(g).pp for g in p['golpes']]
def preparar(mem, hp=.9, liga=False):
    """FORA da luta: o próximo item a usar para chegar pronto na luta que vem, ou None se já está bom. Devolve ('item', nome, quem, golpe ou None) = menus.usar_item(e, nome, quem, golpe).
    Laço: a = preparar(mem, p.op['hp']); usar; usou(mem, a); repetir. hp = fração mínima do principal. liga = entre as lutas da Liga: também devolve PP (Blizzard só tem 5) e levanta os ajudantes caídos."""
    b = mem.get('bolsa', {}); T = mem.get('time', []); tem = lambda i: b.get(i, 0) > 0
    if not T: return None
    m = max(T, key=lambda p: p['nivel'] or 0); st = m.get('status') or ''
    if m['hp'] is not None and m['hp'] <= 0:
        return next((('item', r, m['nome'], None) for r in ('REVIVE', 'MAX REVIVE') if tem(r)), None)
    falta = (m['hpmax'] or 0) - (m['hp'] or 0)
    if st:
        for i in CURA_ST.get(_ST.get(st, -1), ('FULL HEAL',)):
            if tem(i) and (i != 'FULL RESTORE' or falta > 100): return ('item', i, m['nome'], None)
    if m['hpmax'] and m['hp'] < hp * m['hpmax']:
        ps = [i for i in ('POTION', 'SUPER POTION', 'HYPER POTION', 'MAX POTION', 'FULL RESTORE') if tem(i)]
        if ps: return ('item', next((i for i in ps if m['hp'] + S.CURA[i] >= hp * m['hpmax']), ps[-1]), m['nome'], None)
    if liga:
        for p in T:                                                                   # cada ajudante em pé é mais uma volta do principal com REVIVE; guardo 4 para dentro das lutas
            if p is not m and p.get('hp') == 0 and b.get('REVIVE', 0) > 4: return ('item', 'REVIVE', p['nome'], None)
        pouco = [g for g, n in zip(m['golpes'], m['pp']) if n <= {'BLIZZARD': 2, 'SURF': 5, 'BITE': 5}.get(g, 1)]
    else:                                                                             # chefe fora da Liga: só se TODOS os golpes fortes estão no fim (Giovanni da Silph, sem Centro no caminho)
        f = [(g, n) for g, n in zip(m['golpes'], m['pp']) if VALOR.get(g, 0) >= 80]; pouco = [g for g, n in f] if f and sum(n for g, n in f) < 6 else []
    if pouco:
        i = next((i for i in (('MAX ETHER', 'ETHER', 'MAX ELIXIR', 'ELIXIR') if len(pouco) == 1 else ('MAX ELIXIR', 'ELIXIR', 'MAX ETHER', 'ETHER')) if tem(i)), None)
        if i: return ('item', i, m['nome'], pouco[0] if 'ETHER' in i else None)
    return None
def usou(mem, a, deu=True):
    """Depois de usar o que preparar() pediu. deu=False (o jogo recusou ou o item não existe): tira o item da memória para não pedir de novo."""
    b = mem['bolsa']; l = [x for x in mem['time'] if x['nome'] == a[2]]; p = next((x for x in l if (x['hp'] == 0) == ('REVIVE' in a[1])), l[0] if l else None)
    if not deu or not p: b[a[1]] = 0; return
    b[a[1]] = max(0, b.get(a[1], 0) - 1)
    if a[1] in ('REVIVE', 'MAX REVIVE'): p['hp'] = p['hpmax'] // (2 if a[1] == 'REVIVE' else 1); p['status'] = ''; p['vivo'] = True
    if a[1] in S.CURA: p['hp'] = min(p['hpmax'], p['hp'] + S.CURA[a[1]])
    if any(a[1] in v for v in CURA_ST.values()): p['status'] = ''
    if 'ETHER' in a[1] or 'ELIXIR' in a[1]:
        for k, g in enumerate(p['golpes']):
            if a[3] in (None, g): p['pp'][k] = min(D.G(g).pp, p['pp'][k] + (99 if 'MAX' in a[1] else 10))
def _feito(mem, a):
    """Anota o efeito do que acabamos de mandar fazer em quem está NO BANCO (a tela da luta só mostra quem está em campo)."""
    L = mem['luta']; p = mem['time'][L['ativo']]; L['entrou'] = a[1] if a[0] == 'trocar' else None; L['caiu'] = None; L['pedidos'] = []
    if a[0] == 'golpe' and a[1] < len(p['golpes']): mem['_usou'] = (p['nome'], p['golpes'][a[1]]); p['pp'][a[1]] = max(0, p['pp'][a[1]] - 1)
    if a[0] == 'item':
        if mem['bolsa'].get(a[1], 0): mem['bolsa'][a[1]] -= 1
        if len(a) > 2 and a[2] == L['ativo'] and p['status'] == 'PAR' and a[1] in CURA_ST[PARAL]: L['par_n'] = L.get('par_n', 0) + 1
        if len(a) > 2 and a[1] in S.ETER and S.ETER[a[1]][1] and a[2] < len(mem['time']): q = mem['time'][a[2]]; q['pp'] = [min(D.G(g).pp, n + S.ETER[a[1]][0]) for g, n in zip(q['golpes'], q['pp'])]
        if len(a) > 2 and a[2] is not None and a[2] != L['ativo'] and a[2] < len(mem['time']):
            q = mem['time'][a[2]]
            if a[1] in S.CURA: q['hp'] = min(q['hpmax'], q['hp'] + S.CURA[a[1]])
            if a[1] in ('REVIVE', 'MAX REVIVE'): q['hp'] = q['hpmax'] // (2 if a[1] == 'REVIVE' else 1); q['status'] = ''
            if any(a[1] in v for v in CURA_ST.values()): q['status'] = ''
def _recusou(mem, a):
    """O jogo não aceitou a (nada mudou na tela e ninguém agiu): desfaz a conta e não repete por 2 turnos."""
    L = mem['luta']; p = mem['time'][L['ativo']] if L['ativo'] is not None else None
    if a[0] == 'item':
        mem['bolsa'][a[1]] = mem['bolsa'].get(a[1], 0) + 1; L['sem'][a[1]] = L['turno'] + 2; L['pend'] = None
        if len(a) > 2 and a[2] is not None and a[2] != L['ativo'] and a[2] < len(mem['time']): q = mem['time'][a[2]]; q['hp'] = max(q['hp'], 1) if a[1] not in S.CURA else q['hpmax']; q['status'] = ''
    elif a[0] == 'golpe' and p: L['sem'][a[1]] = L['turno'] + 2; p['pp'][a[1]] += a[1] < len(p['pp']) and p['pp'][a[1]] < D.G(p['golpes'][a[1]]).pp
    elif a[0] == 'trocar': L['preso'] = 2
    elif a[0] == 'fugir': L['de_treinador'] = True
def jogador(mem, treinador=None, mapa=None):
    """(pensar, substituto, golpe_novo, nomes) para menus.lutar(e, pensar, d, substituto, golpe_novo, True, nomes).
    treinador = id da rota; None = selvagem ou alguém que me viu no caminho (o id sai do texto "... would like to battle!" e do mapa)."""
    comecar_luta(mem, treinador); vistos = {}
    def quem(d):
        if mem['luta']['treinador'] is None and d.treinador and not mem['luta'].get('procurei'):
            import rota
            mem['luta']['procurei'] = True; t = next((a.get('treinador') for a in d.eventos if a['tipo'] == 'desafio'), None); mem['luta']['treinador'] = rota.treinador(t, mapa) if t else None
    def sincroniza(d):
        mem['mensagens'] = (mem.get('mensagens') or []) + list(d.mensagens())
        for p in mem['time']:
            n = p['nome']
            if n not in d.golpes and n not in d.pp and n not in d.subiu: continue
            gs = d.golpes.get(n)
            if gs and gs != p['golpes']: velho = dict(zip(p['golpes'], p['pp'])); p['golpes'] = list(gs); p['pp'] = [velho.get(g, D.G(g).pp) for g in gs]
            for g, (a, b) in d.pp.get(n, {}).items():
                if g in p['golpes'] and vistos.get((n, g)) != a: vistos[(n, g)] = a; i = p['golpes'].index(g); p['pp'][i] = a - (1 if mem.get('_usou') == (n, g) else 0)
            if n in d.subiu:
                nv, at = d.subiu[n]
                if at and p.get('_nv') != nv: p.update(_nv=nv, nivel=nv, hpmax=at['hpmax'], atr=(at['atk'], at['dfs'], at['vel'], at['spa'], at['spd']))
        mem['_usou'] = None
    ult = [None, None]                                                     # última decisão e a tela em que foi tomada
    def pensar(s, d):
        quem(d); mem['luta']['de_treinador'] |= bool(d.treinador); f, m = s['inimigo'], s['eu']; tela = (m.get('nome'), m.get('hp'), m.get('status'), f.get('nome'), f.get('nivel'), f.get('hp_frac'), f.get('status')); novas = list(d.mensagens())
        if ult[0] and ult[1] == tela and not novas: _recusou(mem, ult[0])
        mem['mensagens'] = (mem.get('mensagens') or []) + novas; sincroniza(d); est = {k: v for k, v in s.items() if k != 'golpes'}; a = decidir(est, mem); L = mem['luta']
        if a == ('fugir',):
            L['fugas'] += 1
            if L['fugas'] > 3: L['de_treinador'] = True; a = decidir(est, mem)                # três fugas negadas: é de treinador, ou compensa derrubar logo
        _feito(mem, a); ult[:] = [a, tela]; return a
    def substituto(s, d):
        sincroniza(d)
        resto = list({id(p): p for p in mem['time']}.values())
        for t in s.get('time') or ():
            p = _tira(resto, t['nome'])
            if p: _vida(p, t)
        i = proximo(mem); T = mem['time']; L = mem['luta']
        if T[i]['hp'] <= 0 or i in L['pedidos']:                              # o jogo já recusou este, ou a memória diz que caíram todos: qualquer outro que ainda não tentei
            i = next((k for k in sorted(range(len(T)), key=lambda k: -(T[k]['hp'] or 0)) if k not in L['pedidos']), i)
        L['pedidos'].append(i); return T[i]['nome']
    def golpe_novo(nome, golpes, novo):
        p = next((x for x in mem['time'] if x['nome'] == nome), None); gs = golpes or (p and p['golpes']) or []; i = aprender(nome, list(gs), novo) if len(gs) == 4 else None
        if p and i is not None: p['golpes'] = list(gs); p['golpes'][i] = novo; p['pp'][i] = D.G(novo).pp
        return i
    return pensar, substituto, golpe_novo, lambda: [p['nome'] for p in mem['time']]
