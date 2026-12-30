"""Simulador de luta da 3ª geração (FireRed), fiel o bastante para decidir: dano com variação, crítico, precisão, prioridade,
velocidade, status, atributos alterados, clima, itens, insígnias, XP e EVs. A IA dos treinadores é a VERDADEIRA: os scripts
são lidos da ROM e interpretados (mesmas notas, mesmos sorteios), mais as regras de troca e de item do jogo.

  import simulador as S
  eu = S.Mon('WARTORTLE', 21, iv=..., nat=...); r = S.lutar([eu], S.time_do_treinador(415), S.politica_simples, insignias={1})
  r.venceu, r.turnos, r.segundos, eu.nivel, eu.hp

Uma luta curta leva ~1 ms, a do campeão ~15 ms.
"""
import random, struct
import dados_rom as D
from dados_rom import T, GOLPES, R

ATK, DEF, VEL, SPA, SPD, PREC, EVA = range(7)
NOMES_ATR = ['ATTACK', 'DEFENSE', 'SPEED', 'SP. ATK', 'SP. DEF', 'accuracy', 'evasiveness']      # como a tela mostra
OK, SONO, VENENO, QUEIMA, GELO, PARAL, TOXICO = range(7)
SIGLA = {OK: '', SONO: 'SLP', VENENO: 'PSN', QUEIMA: 'BRN', GELO: 'FRZ', PARAL: 'PAR', TOXICO: 'PSN'}
_BIT = {OK: 0, SONO: 7, VENENO: 8, QUEIMA: 0x10, GELO: 0x20, PARAL: 0x40, TOXICO: 0x80}
_PREC = [(33, 100), (36, 100), (43, 100), (50, 100), (60, 100), (75, 100), (1, 1), (133, 100), (166, 100), (2, 1), (233, 100), (133, 50), (3, 1)]
_EST = [(10, 40), (10, 35), (10, 30), (10, 25), (10, 20), (10, 15), (10, 10), (15, 10), (20, 10), (25, 10), (30, 10), (35, 10), (40, 10)]
_CRIT = [16, 8, 4, 3, 2]
def _est(v, n): a, b = _EST[n + 6]; return v * a // b

H = {n: i for i, n in enumerate(D.HABILIDADES)}
EF = [[D.EFETIVIDADE.get((a, d), 10) for d in range(18)] for a in range(18)]
CURA = {'POTION': 20, 'SUPER POTION': 50, 'HYPER POTION': 200, 'MAX POTION': 9999, 'FULL RESTORE': 9999, 'FRESH WATER': 50, 'SODA POP': 60, 'LEMONADE': 80,
        'ORAN BERRY': 10, 'SITRUS BERRY': 30, 'BERRY JUICE': 20, 'MOOMOO MILK': 100}
TIRA_STATUS = {'FULL HEAL': (1, 2, 3, 4, 5, 6), 'FULL RESTORE': (1, 2, 3, 4, 5, 6), 'ANTIDOTE': (2, 6), 'PARLYZ HEAL': (5,), 'AWAKENING': (1,), 'BURN HEAL': (3,), 'ICE HEAL': (4,),
               'LUM BERRY': (1, 2, 3, 4, 5, 6), 'CHERI BERRY': (5,), 'CHESTO BERRY': (1,), 'PECHA BERRY': (2, 6), 'RAWST BERRY': (3,), 'ASPEAR BERRY': (4,), 'LAVA COOKIE': (1, 2, 3, 4, 5, 6)}
ITEM_X = {'X ATTACK': ATK, 'X DEFEND': DEF, 'X SPEED': VEL, 'X SPECIAL': SPA, 'X ACCURACY': PREC}
ETER = {'ETHER': (10, False), 'MAX ETHER': (99, False), 'ELIXIR': (10, True), 'MAX ELIXIR': (99, True)}


class Mon:
    """Um Pokémon em luta. iv/ev na ordem das bases do jogo: hp, atk, def, VEL, spa, spd."""
    __slots__ = ('e', 'nome', 'nivel', 'xp', 'iv', 'ev', 'nat', 'hab', 'tipos', 'golpes', 'pp', 'ppmax', 'hpmax', 'hp', 'atr', 'status', 'sono', 'tox', 'item', 'traduzido',
                 'est', 'confuso', 'semente', 'preso', 'sub', 'foco', 'carrega', 'recarga', 'furia', 'flinch', 'desab', 'desab_n', 'medo', 'bocejo', 'pesadelo', 'maldito',
                 'protegeu', 'protege_n', 'invul', 'tormento', 'provocado', 'atraido', 'fogo', 'primeiro', 'ultimo', 'recebeu', 'dano_fis', 'dano_esp', 'lutou', 'usados', 'crescido', 'eu')

    def __init__(s, e, nivel, iv=(15,) * 6, nat=0, golpes=None, ev=(0,) * 6, hab=None, item=None, xp=None):
        s.e = D.E(e); s.nome = s.e.nome; s.nivel = nivel; s.iv = tuple(iv); s.ev = list(ev); s.nat = nat; s.hab = s.e.habs[0] if hab is None else hab
        s.tipos = s.e.tipos; s.xp = D.xp_do_nivel(s.e.curva, nivel) if xp is None else xp; s.item = item; s.eu = False
        s.golpes = [D.G(g) for g in (golpes if golpes is not None else D.golpes_no_nivel(s.e.id, nivel))]
        s.ppmax = [g.pp for g in s.golpes]; s.pp = list(s.ppmax); s.status = OK; s.sono = s.tox = 0; s.atr = None; s.hpmax = 0; s.recalcular(); s.hp = s.hpmax
        s.lutou = False; s.traduzido = False; s.entrar()

    def recalcular(s):
        a = D.atributos(s.e, s.nivel, s.iv, s.ev, s.nat); antes = s.hpmax; s.hpmax = a[0]; s.atr = list(a[1:])       # atk def vel spa spd
        if antes and s.hp > 0: s.hp = min(s.hpmax, s.hp + s.hpmax - antes)

    def entrar(s):
        """Zera o que some ao sair de campo."""
        s.est = [0] * 7; s.confuso = 0; s.semente = False; s.preso = 0; s.sub = 0; s.foco = False; s.carrega = None; s.recarga = False; s.furia = None; s.flinch = False
        s.desab = None; s.desab_n = 0; s.medo = False; s.bocejo = 0; s.pesadelo = False; s.maldito = False; s.protegeu = False; s.protege_n = 0; s.invul = 0; s.tormento = False
        s.provocado = 0; s.atraido = False; s.fogo = False; s.primeiro = True; s.ultimo = None; s.recebeu = None; s.dano_fis = s.dano_esp = 0; s.usados = []; s.crescido = False
        if s.status == TOXICO: s.tox = 1

    def copia(s):
        n = Mon.__new__(Mon)
        for k in Mon.__slots__:
            v = getattr(s, k); setattr(n, k, list(v) if type(v) is list else v)
        return n
    def curar(s): s.hp = s.hpmax; s.pp = list(s.ppmax); s.status = OK; s.sono = s.tox = 0
    def vivo(s): return s.hp > 0
    def tem(s, tipo): return tipo in s.tipos
    def __repr__(s): return '%s Nv%d %d/%d %s' % (s.nome, s.nivel, s.hp, s.hpmax, [g.nome for g in s.golpes])


def sortear_iv(rng): return tuple(rng.randrange(32) for _ in range(6))
def time_do_treinador(t):
    t = D.TREINADORES[t] if isinstance(t, int) else t
    return [Mon(p.especie, p.nivel, (p.iv,) * 6, p.natureza, p.golpes, hab=p.hab, item=p.item.nome if p.item else None) for p in t.time]


# ---------------- dano ----------------
def tipo_poder_oculto(iv):
    h, a, d, v, sa, sd = iv; t = (h & 1) | (a & 1) << 1 | (d & 1) << 2 | (v & 1) << 3 | (sa & 1) << 4 | (sd & 1) << 5; t = t * 15 // 63 + 1
    return t + 1 if t >= 9 else t

def velocidade(L, m):
    v = m.atr[VEL]
    if (m.hab == H['SWIFT SWIM'] and L.clima == 'chuva') or (m.hab == H['CHLOROPHYLL'] and L.clima == 'sol'): v *= 2
    v = _est(v, m.est[VEL])
    if m.eu and 3 in L.insignias: v = v * 110 // 100
    if m.item == 'MACHO BRACE': v //= 2
    if m.status == PARAL: v //= 4
    return v

FISICO = [not D.especial(t) for t in range(18)]
def dano_base(L, a, d, g, poder, tipo, crit=False):
    """CalculateBaseDamage: sem variação, sem tipo, sem STAB."""
    at, df = a.atr[ATK], d.atr[DEF]; sa, sd = a.atr[SPA], d.atr[SPD]; h = a.hab; ins = L.insignias
    if a.eu:
        if 1 in ins: at = at * 110 // 100
        if 7 in ins: sa = sa * 110 // 100
    if d.eu:
        if 5 in ins: df = df * 110 // 100
        if 7 in ins: sd = sd * 110 // 100
    if h == H['HUGE POWER'] or h == H['PURE POWER']: at *= 2
    it = a.item
    if it:
        k = ITEM_TIPO.get(it)
        if k and k[0] == tipo:
            if FISICO[tipo]: at = at * (100 + k[1]) // 100
            else: sa = sa * (100 + k[1]) // 100
    if d.hab == H['THICK FAT'] and tipo in (T['FIRE'], T['ICE']): sa //= 2
    if h == H['HUSTLE']: at = at * 150 // 100
    if a.status and h == H['GUTS']: at = at * 150 // 100
    if d.status and d.hab == H['MARVEL SCALE']: df = df * 150 // 100
    if a.hp <= a.hpmax // 3 and HAB_APERTO.get(h) == tipo: poder = poder * 150 // 100
    if g.efeito == 7: df //= 2
    nv = 2 * a.nivel // 5 + 2
    if FISICO[tipo]:
        n = a.est[ATK]; x = _est(at, n) if not crit or n > 0 else at
        x = x * poder * nv; n = d.est[DEF]; x = x // max(1, (_est(df, n) if not crit or n < 0 else df)) // 50
        if a.status == QUEIMA and h != H['GUTS']: x //= 2
        if L.reflect[d.eu] and not crit: x //= 2
        x = max(1, x)
    elif tipo == 9: x = 0
    else:
        n = a.est[SPA]; x = _est(sa, n) if not crit or n > 0 else sa
        x = x * poder * nv; n = d.est[SPD]; x = x // max(1, (_est(sd, n) if not crit or n < 0 else sd)) // 50
        if L.tela[d.eu] and not crit: x //= 2
        if L.clima == 'chuva': x = x // 2 if tipo == T['FIRE'] else x * 15 // 10 if tipo == T['WATER'] else x
        elif L.clima == 'sol': x = x * 15 // 10 if tipo == T['FIRE'] else x // 2 if tipo == T['WATER'] else x
        if g.efeito == 151 and L.clima and L.clima != 'sol': x //= 2
        if a.fogo and tipo == T['FIRE']: x = x * 15 // 10
    return x + 2
HAB_APERTO = {H['OVERGROW']: T['GRASS'], H['BLAZE']: T['FIRE'], H['TORRENT']: T['WATER'], H['SWARM']: T['BUG']}
ITEM_TIPO = {'MYSTIC WATER': (T['WATER'], 10), 'BLACKGLASSES': (T['DARK'], 10), 'SEA INCENSE': (T['WATER'], 5), 'NEVERMELTICE': (T['ICE'], 10), 'SOFT SAND': (T['GROUND'], 10),
             'BLACK BELT': (T['FIGHT'], 10), 'SILK SCARF': (T['NORMAL'], 10), 'CHARCOAL': (T['FIRE'], 10), 'MAGNET': (T['ELECTR'], 10), 'SHARP BEAK': (T['FLYING'], 10), 'POISON BARB': (T['POISON'], 10)}

def com_tipo(a, d, tipo, x):
    """Aplica STAB, Levitate e a tabela de tipos. Devolve (dano, multiplicador x10 acumulado: 0..40)."""
    if tipo in a.tipos: x = x * 15 // 10
    if d.hab == LEVITA and tipo == TERRA: return 0, 0
    m = EF[tipo][d.tipos[0]]; ef = m
    if m != 10: x = x * m // 10 if m == 0 or x == 0 else max(1, x * m // 10)
    if d.tipos[1] != d.tipos[0]:
        m = EF[tipo][d.tipos[1]]; ef = ef * m // 10 if ef * m % 10 == 0 else ef * m / 10
        if m != 10: x = x * m // 10 if m == 0 or x == 0 else max(1, x * m // 10)
    if d.hab == H_WGUARD and ef <= 10: return 0, 0
    return x, ef
LEVITA, TERRA, H_WGUARD = H['LEVITATE'], T['GROUND'], H['WONDER GUARD']

def poder_do_golpe(L, a, d, g, rng=None):
    """Poder e tipo de verdade (os golpes que a ROM marca com poder 1)."""
    ef, p, t = g.efeito, g.poder, g.tipo
    if ef == 99:                                                      # Flail / Reversal
        k = a.hp * 48 // a.hpmax; p = 200 if k <= 1 else 150 if k <= 4 else 100 if k <= 9 else 80 if k <= 16 else 40 if k <= 32 else 20
    elif ef == 126:
        r = rng.randrange(100) if rng else 50; p = 10 if r < 5 else 30 if r < 15 else 50 if r < 35 else 70 if r < 65 else 90 if r < 85 else 110 if r < 95 else 150
    elif ef in (121, 123): p = 70 if ef == 121 else 30                # Return: amizade ~175; Frustration baixa
    elif ef == 190: p = max(1, 150 * a.hp // a.hpmax)
    elif ef == 135:
        t = tipo_poder_oculto(a.iv); h, at, df, v, sa, sd = a.iv
        p = ((h >> 1 & 1) | (at >> 1 & 1) << 1 | (df >> 1 & 1) << 2 | (v >> 1 & 1) << 3 | (sa >> 1 & 1) << 4 | (sd >> 1 & 1) << 5) * 40 // 63 + 30
    elif ef == 196: p = 60
    elif ef == 169 and a.status in (VENENO, QUEIMA, PARAL, TOXICO): p *= 2
    elif ef == 203 and L.clima: p *= 2; t = {'chuva': T['WATER'], 'sol': T['FIRE'], 'granizo': T['ICE'], 'areia': T['ROCK']}[L.clima]
    elif ef == 171 and d.status == PARAL: p *= 2
    elif ef == 119: p = min(160, p << a.usados[::-1].index(None) if None in a.usados else p)
    if g.nome == 'WATER GUN' and False: pass
    return p, t

FIXO = {41: lambda a, d: 40, 130: lambda a, d: 20, 87: lambda a, d: a.nivel, 88: lambda a, d: max(1, a.nivel * 100 // 100), 40: lambda a, d: max(1, d.hp // 2)}
def dano_previsto(L, a, d, g, crit=False):
    """(dano máximo do golpe sem variação, multiplicador de tipo x10). O dano real é 85% a 100% disso."""
    if g.poder == 0: return 0, 10
    if g.efeito in FIXO:
        _, ef = com_tipo(a, d, g.tipo, 1); return (FIXO[g.efeito](a, d) if ef else 0), ef
    p, t = poder_do_golpe(L, a, d, g)
    if p <= 1: return 0, 10
    x = dano_base(L, a, d, g, p, t, crit) * (2 if crit else 1); return com_tipo(a, d, t, x)


# ---------------- IA dos treinadores: scripts da ROM ----------------
_FMT = {0x04: 's', 0x15: 'wp', 0x16: 'wp', 0x17: 'wp', 0x18: 'wp', 0x19: 'hp', 0x1A: 'hp', 0x22: 'b', 0x25: 'b', 0x26: 'bp', 0x27: 'bp', 0x28: 'bp', 0x29: 'bp', 0x2C: 'b', 0x2F: 'b',
        0x31: 'bp', 0x34: 'bwp', 0x35: 'bwp', 0x37: 'bp', 0x38: 'bp', 0x3D: 'p', 0x3E: 'p', 0x3F: 'bhp', 0x40: 'bhp', 0x41: 'bbp', 0x42: 'bbp', 0x43: 'bbp', 0x44: 'bp', 0x46: 'p',
        0x48: 'b', 0x49: 'b', 0x4A: 'b', 0x4B: 'b', 0x4D: 'b', 0x51: 'b', 0x58: 'p', 0x59: 'p', 0x5B: 'bp', 0x5C: 'p', 0x5D: 'p', 0x1F: 'p', 0x20: 'p'}
for _k in (0, 1, 2, 3, 0x11, 0x12, 0x13, 0x14): _FMT[_k] = 'bp'
for _k in (5, 6, 7, 8): _FMT[_k] = 'bbp'
for _k in range(9, 0x11): _FMT[_k] = 'bwp'
for _k in range(0x1B, 0x1F): _FMT[_k] = 'pp'
for _k in range(0x39, 0x3D): _FMT[_k] = 'bbbp'
_IA = {}
def _instr(a):
    r = _IA.get(a)
    if r is None:
        op = R[a]; p = a + 1; args = []
        for f in _FMT.get(op, ''):
            if f == 'b': args.append(R[p]); p += 1
            elif f == 's': args.append(R[p] - 256 if R[p] > 127 else R[p]); p += 1
            elif f == 'h': args.append(R[p] | R[p + 1] << 8); p += 2
            else:
                v = struct.unpack_from('<I', R, p)[0]; p += 4; args.append(v & 0x1FFFFFF if f == 'p' else v)
        r = _IA[a] = (op, args, p)
    return r
_SALTA = {}
def _dinamica(a, g, d):
    """Pula as comparações que só dependem do próprio golpe (efeito e id): devolve a 1ª instrução que depende da luta."""
    b = a
    while True:
        op, arg, prox = _instr(b)
        if op == 0x37: b = arg[1] if g.efeito == arg[0] else prox
        elif op == 0x38: b = arg[1] if g.efeito != arg[0] else prox
        elif op == 0x19: b = arg[1] if g.id == arg[0] else prox
        elif op == 0x1A: b = arg[1] if g.id != arg[0] else prox
        elif op == 0x59: b = arg[0]
        else: break
    d[a] = r = (op, arg, prox); return r
_LISTAS = {}
def _lista(a, tam):
    if (a, tam) not in _LISTAS:
        s = set(); p = a; fim = 0xFF if tam == 1 else 0xFFFF
        while True:
            v = R[p] if tam == 1 else R[p] | R[p + 1] << 8
            if v == fim: break
            s.add(v); p += tam
        _LISTAS[(a, tam)] = s
    return _LISTAS[(a, tam)]
_IA_INI = [struct.unpack_from('<I', R, D.A_IA + 4 * k)[0] & 0x1FFFFFF for k in range(32)]
_DESENC = {7, 8, 39, 75, 80, 145, 151, 161, 170, 182, 190, 204}      # efeitos que a IA não compara por poder
_EFVAL = {120: 80, 240: 160, 30: 20, 15: 10}
HOLD = {'SITRUS BERRY': 1, 'ORAN BERRY': 1, 'LEFTOVERS': 42, 'QUICK CLAW': 26, 'CHESTO BERRY': 3}

class IA:
    """Uma decisão da IA: nota de cada golpe pelos scripts da ROM."""
    def __init__(s, L, u, a, flags): s.L, s.u, s.a, s.flags = L, u, a, flags; s.sim = [100 - L.rng.randrange(16) for _ in range(4)]
    def dano(s, g, k):
        x, ef = dano_previsto(s.L, s.u, s.a, g); return x * s.sim[k] // 100, ef
    def efet(s, g):
        x, ef = com_tipo(s.u, s.a, g.tipo, 40); return _EFVAL.get(x, x)
    def escolher(s, usaveis):
        rng = s.L.rng; n = len(s.u.golpes); s.nota = [100 if k in usaveis else 0 for k in range(n)]
        fl = s.flags; k = 0
        while fl:
            if fl & 1:
                for i in range(n):
                    if s.u.pp[i] > 0: s.rodar(_IA_INI[k], i)
                    else: s.nota[i] = 0
            fl >>= 1; k += 1
        m = max(s.nota[i] for i in usaveis); return rng.choice([i for i in usaveis if s.nota[i] == m])
    def rodar(s, a, k):
        L, u, al, g = s.L, s.u, s.a, s.u.golpes[k]; rng = L.rng; pilha = []; res = 0; ops = 0
        quem = (al, u); salta = _SALTA.get(g.id)
        if salta is None: salta = _SALTA[g.id] = {}
        while ops < 3000:
            ops += 1; op, arg, a = salta.get(a) or _dinamica(a, g, salta)
            if op == 0x5A:
                if not pilha: return
                a = pilha.pop()
            elif op == 0x04: s.nota[k] = max(0, s.nota[k] + arg[0])
            elif op == 0x58: pilha.append(a); a = arg[0]
            elif op in (0x13, 0x26):
                if res == arg[0]: a = arg[1]
            elif op in (0x14, 0x27):
                if res != arg[0]: a = arg[1]
            elif op == 0x11:
                if res < arg[0]: a = arg[1]
            elif op == 0x12:
                if res > arg[0]: a = arg[1]
            elif op == 0x15:
                if res < arg[0]: a = arg[1]
            elif op == 0x16:
                if res > arg[0]: a = arg[1]
            elif op == 0x17:
                if res == arg[0]: a = arg[1]
            elif op == 0x18:
                if res != arg[0]: a = arg[1]
            elif op == 0x00:
                if rng.randrange(256) < arg[0]: a = arg[1]
            elif op == 0x01:
                if rng.randrange(256) > arg[0]: a = arg[1]
            elif op == 0x02:
                if rng.randrange(256) == arg[0]: a = arg[1]
            elif op == 0x03:
                if rng.randrange(256) != arg[0]: a = arg[1]
            elif op in (5, 6, 7, 8):
                m = quem[arg[0] & 1]; v = 100 * m.hp // m.hpmax
                if (v < arg[1], v > arg[1], v == arg[1], v != arg[1])[op - 5]: a = arg[2]
            elif op in (9, 10):
                if bool(_BIT[quem[arg[0] & 1].status] & arg[1]) == (op == 9): a = arg[2]
            elif op in (0xB, 0xC):
                if bool(_status2(quem[arg[0] & 1]) & arg[1]) == (op == 0xB): a = arg[2]
            elif op in (0xD, 0xE):
                if bool(_status3(quem[arg[0] & 1]) & arg[1]) == (op == 0xD): a = arg[2]
            elif op in (0xF, 0x10):
                e = quem[arg[0] & 1].eu; b = (1 if L.reflect[e] else 0) | (2 if L.tela[e] else 0) | (0x10 if L.espinhos[e] else 0) | (0x20 if L.salva[e] else 0) | (0x100 if L.nevoa[e] else 0)
                if bool(b & arg[1]) == (op == 0xF): a = arg[2]
            elif op == 0x1B:
                if res in _lista(arg[0], 1): a = arg[1]
            elif op == 0x1C:
                if res not in _lista(arg[0], 1): a = arg[1]
            elif op == 0x1D:
                if res in _lista(arg[0], 2): a = arg[1]
            elif op == 0x1E:
                if res not in _lista(arg[0], 2): a = arg[1]
            elif op == 0x1F:
                if any(x.poder for x in u.golpes): a = arg[0]
            elif op == 0x20:
                if not any(x.poder for x in u.golpes): a = arg[0]
            elif op == 0x21: res = L.turno
            elif op == 0x22: res = (al.tipos[0], u.tipos[0], al.tipos[1], u.tipos[1], g.tipo)[arg[0]]
            elif op == 0x23: res = g.poder
            elif op == 0x24:
                if g.poder > 1 and g.efeito not in _DESENC:
                    ds = [max(1, s.dano(x, i)[0]) if x.poder > 1 and x.efeito not in _DESENC else 0 for i, x in enumerate(u.golpes)]
                    res = 1 if any(v > ds[k] for v in ds) else 2
                else: res = 0
            elif op == 0x25: m = quem[arg[0] & 1].ultimo; res = m.id if m else 0
            elif op == 0x28:
                if (0 if velocidade(L, u) > velocidade(L, al) or (velocidade(L, u) == velocidade(L, al) and rng.random() < .5) else 1) == arg[0]: a = arg[1]
            elif op == 0x29:
                if (0 if velocidade(L, u) > velocidade(L, al) or (velocidade(L, u) == velocidade(L, al) and rng.random() < .5) else 1) != arg[0]: a = arg[1]
            elif op == 0x2C: res = L.banco(quem[arg[0] & 1].eu)
            elif op == 0x2D: res = g.id
            elif op == 0x2E: res = g.efeito
            elif op == 0x2F: res = quem[arg[0] & 1].hab
            elif op == 0x30: res = max([s.efet(x) for x in u.golpes] or [0])
            elif op == 0x31:
                if s.efet(g) == arg[0]: a = arg[1]
            elif op in (0x34, 0x35):
                t = L.time[quem[arg[0] & 1].eu]
                if any(_BIT[m.status] & arg[1] for m in t if m.vivo()) == (op == 0x34): a = arg[2]
            elif op == 0x36: res = {None: 0xFF, 'sol': 0, 'chuva': 1, 'areia': 2, 'granizo': 3}.get(L.clima, 0xFF)
            elif op in (0x39, 0x3A, 0x3B, 0x3C):
                v = quem[arg[0] & 1].est[_IDX_EST[arg[1]]] + 6 if arg[1] else 6
                if (v < arg[2], v > arg[2], v == arg[2], v != arg[2])[op - 0x39]: a = arg[3]
            elif op in (0x3D, 0x3E):
                if g.poder >= 2:
                    mata = max(1, s.dano(g, k)[0]) >= al.hp
                    if mata == (op == 0x3D): a = arg[0]
            elif op in (0x3F, 0x40):
                m = quem[arg[0] & 1]; gs = m.golpes if m is u else m.usados
                if any(x and x.id == arg[1] for x in gs) == (op == 0x3F): a = arg[2]
            elif op in (0x41, 0x42):
                m = quem[arg[0] & 1]; gs = m.golpes if m is u else m.usados
                if any(x and x.efeito == arg[1] for x in gs) == (op == 0x41): a = arg[2]
            elif op == 0x43:
                m = quem[arg[0] & 1]
                if arg[1] == 0 and m.desab: a = arg[2]
            elif op == 0x44:
                if arg[0] == 0 and u.desab is g: a = arg[1]
            elif op == 0x48: res = HOLD.get(quem[arg[0] & 1].item, 0)
            elif op == 0x49: res = 0
            elif op == 0x4A: res = int(quem[arg[0] & 1].primeiro)
            elif op == 0x4B: res = 0
            elif op == 0x4C: res = 0
            elif op == 0x4D: res = 0
            elif op == 0x4E: res = g.tipo
            elif op == 0x4F: res = g.poder
            elif op == 0x50: res = g.efeito
            elif op == 0x51: res = quem[arg[0] & 1].protege_n
            elif op == 0x5B:
                if (u.nivel > al.nivel, u.nivel < al.nivel, u.nivel == al.nivel)[arg[0]]: a = arg[1]
            elif op == 0x5C:
                if al.provocado: a = arg[0]
            elif op == 0x5D:
                if not al.provocado: a = arg[0]
_IDX_EST = [None, ATK, DEF, VEL, SPA, SPD, PREC, EVA]
def _status2(m): return (7 if m.confuso else 0) | (0x8 if m.flinch else 0) | (0xE000 if m.preso else 0) | (0x100000 if m.foco else 0) | (0x1000000 if m.sub else 0) | (0x4000000 if m.medo else 0) \
    | (0x8000000 if m.pesadelo else 0) | (0x10000000 if m.maldito else 0) | (0x80000000 if m.tormento else 0) | (0xF0000 if m.atraido else 0) | (0x400000 if m.recarga else 0) | (0x1000 if m.carrega else 0)
def _status3(m): return (4 if m.semente else 0) | (0x1800 if m.bocejo else 0) | ({1: 0x40, 2: 0x80, 3: 0x40000}.get(m.invul, 0))


# ---------------- a luta ----------------
class Resultado:
    __slots__ = ('venceu', 'turnos', 'segundos', 'itens', 'log', 'motivo', 'fugiu', 'desmaios')
    def __repr__(s): return '%s em %d turnos (%.0f s) itens %s' % ('VENCEU' if s.venceu else 'fugiu' if s.fugiu else 'PERDEU', s.turnos, s.segundos, s.itens)

# tempos medidos/estimados em segundos (100% de velocidade, texto FAST, animação desligada): ver ROTA.md
TEMPO = dict(inicio_treinador=9.0, inicio_selvagem=5.5, menu=0.9, golpe=2.3, extra=1.1, desmaio=2.2, xp=1.6, nivel=2.4, proximo=3.2, item=3.2, troca=3.5, fim_treinador=5.5, fim_selvagem=1.2, status=1.3)

class Luta:
    def __init__(s, eu, ele, politica, treinador=None, insignias=(), bolsa=None, rng=None, memoria=None, registrar=False, aprender=None, clima=None, selvagem=False):
        s.rng = rng or random.Random(); s.time = {True: eu, False: ele}; s.pol = politica; s.insignias = set(insignias); s.bolsa = bolsa if bolsa is not None else {}
        s.tr = D.TREINADORES[treinador] if isinstance(treinador, int) else treinador; s.selvagem = selvagem or s.tr is None; s.itens_ia = [i.nome for i in s.tr.itens] if s.tr else []
        s.ia = s.tr.ia if s.tr else 0; s.clima = clima; s.clima_n = 0; s.reflect = {True: 0, False: 0}; s.tela = {True: 0, False: 0}; s.salva = {True: 0, False: 0}; s.nevoa = {True: 0, False: 0}
        s.espinhos = {True: 0, False: 0}; s.futuro = {True: None, False: None}; s.turno = 0; s.seg = 0.0; s.mem = memoria if memoria is not None else {}; s.reg = [] if registrar else None
        s.msgs = []; s.aprender = aprender; s.fugas = 0; s.gastos = {}; s.fim = None; s.desmaios = 0
        for m in eu: m.eu = True; m.lutou = False
        for m in ele: m.eu = False
        s.campo = {}
        for lado in (True, False):
            m = next(x for x in s.time[lado] if x.vivo()); s.campo[lado] = m; m.entrar()
        s.campo[True].lutou = True

    # --- apoio ---
    def diz(s, t):
        s.msgs.append(t)
        if s.reg is not None: s.reg.append(t)
    def banco(s, lado): return sum(1 for m in s.time[lado] if m.vivo() and m is not s.campo[lado])
    def rotulo(s, m): return m.nome if m.eu else ('Wild ' if s.selvagem else 'Foe ') + m.nome
    def muda(s, m, k, n, por_mim=False):
        """Sobe/desce um atributo; devolve se mudou. por_mim: quem mexe é o próprio dono (não esbarra em névoa etc.)."""
        if n < 0 and not por_mim:
            if s.nevoa[m.eu] or m.hab in (H['CLEAR BODY'], H['WHITE SMOKE']) or (k == PREC and m.hab == H['KEEN EYE']) or (k == ATK and m.hab == H['HYPER CUTTER']): return False
        v = max(-6, min(6, m.est[k] + n))
        if v == m.est[k]: return False
        m.est[k] = v; s.seg += TEMPO['status']
        s.diz("%s's %s %s%s!" % (s.rotulo(m), NOMES_ATR[k], ('sharply ' if n > 1 else 'harshly ' if n < -1 else ''), 'rose' if n > 0 else 'fell')); return True
    def por_status(s, m, st, fonte=None, forca=False):
        if m.status or m.hp <= 0 or (m.sub and not forca): return False
        if s.salva[m.eu]: return False
        if st in (VENENO, TOXICO) and (T['POISON'] in m.tipos or T['STEEL'] in m.tipos or m.hab == H['IMMUNITY']): return False
        if st == QUEIMA and (T['FIRE'] in m.tipos or m.hab == H['WATER VEIL']): return False
        if st == GELO and (T['ICE'] in m.tipos or m.hab == H['MAGMA ARMOR'] or s.clima == 'sol'): return False
        if st == PARAL and m.hab == H['LIMBER']: return False
        if st == SONO and m.hab in (H['INSOMNIA'], H['VITAL SPIRIT']): return False
        m.status = st; s.seg += TEMPO['status']
        if st == SONO: m.sono = s.rng.randrange(4) + 2
        if st == TOXICO: m.tox = 1
        s.diz('%s %s' % (s.rotulo(m), {SONO: 'fell asleep!', VENENO: 'was poisoned!', TOXICO: 'is badly poisoned!', QUEIMA: 'was burned!', GELO: 'was frozen solid!', PARAL: 'is paralyzed! It may be unable to move!'}[st]))
        if fonte and m.hab == H['SYNCHRONIZE'] and st in (VENENO, TOXICO, QUEIMA, PARAL): s.por_status(fonte, VENENO if st == TOXICO else st)
        s.baga(m); return True
    def confundir(s, m):
        if m.confuso or m.sub or m.hab == H['OWN TEMPO'] or m.hp <= 0: return False
        m.confuso = s.rng.randrange(4) + 2; s.seg += TEMPO['status']; s.diz('%s became confused!' % s.rotulo(m)); return True
    def baga(s, m):
        if not m.item or m.hp <= 0: return
        if m.item in ('SITRUS BERRY', 'ORAN BERRY') and m.hp <= m.hpmax // 2: m.hp = min(m.hpmax, m.hp + CURA[m.item]); m.item = None; s.seg += 1.5
        elif m.item in TIRA_STATUS and m.item.endswith('BERRY') and m.status in TIRA_STATUS[m.item]: m.status = OK; m.item = None; s.seg += 1.5
    def ferir(s, m, x, direto=True):
        """Tira x de HP (ou do substituto). Devolve quanto tirou."""
        if m.sub and direto:
            t = min(m.sub, x); m.sub -= t; return t
        x = min(m.hp, x); m.hp -= x
        if m.hp > 0: s.baga(m)
        return x

    # --- entrada e saída ---
    def entra(s, lado, m):
        s.campo[lado] = m; m.entrar()
        if lado: m.lutou = True
        elif s.campo[True].hp > 0:
            for x in s.time[True]: x.lutou = x is s.campo[True]
        if s.espinhos[lado] and T['FLYING'] not in m.tipos and m.hab != LEVITA: m.hp = max(0, m.hp - max(1, m.hpmax // {1: 8, 2: 6, 3: 4}[s.espinhos[lado]]))
        s.habilidade_entrada(m)
    def habilidade_entrada(s, m):
        o = s.campo[not m.eu]
        if m.hab == H['INTIMIDATE'] and o.hp > 0 and not o.sub: s.muda(o, ATK, -1)
        elif m.hab == H['DRIZZLE']: s.clima = 'chuva'; s.clima_n = 0
        elif m.hab == H['DROUGHT']: s.clima = 'sol'; s.clima_n = 0
        elif m.hab == H['SAND STREAM']: s.clima = 'areia'; s.clima_n = 0

    # --- IA: trocar, item ou golpe ---
    def superefetivo(s, g, u, a): return g.poder > 0 and com_tipo(u, a, g.tipo, 40)[1] > 10
    def ia_acao(s):
        u, a = s.campo[False], s.campo[True]; rng = s.rng
        if s.selvagem:
            us = [k for k in range(len(u.golpes)) if u.pp[k] > 0 and u.golpes[k] is not u.desab]; return ('golpe', rng.choice(us)) if us else ('luta',)
        t = s.ia_troca(u, a, rng)
        if t is not None: return ('trocar', t)
        i = s.ia_item(u)
        if i is not None: return ('item', i)
        us = [k for k in range(len(u.golpes)) if u.pp[k] > 0 and u.golpes[k] is not u.desab and not (u.tormento and u.ultimo is u.golpes[k]) and not (u.provocado and not u.golpes[k].poder)]
        if not us: return ('luta',)
        return ('golpe', IA(s, u, a, s.ia).escolher(us))
    def ia_troca(s, u, a, rng):
        time = s.time[False]; outros = [m for m in time if m.vivo() and m is not u]
        if not outros or u.preso or u.medo or a.hab == H['SHADOW TAG'] or (a.hab == H['ARENA TRAP'] and T['FLYING'] not in u.tipos and u.hab != LEVITA): return None
        se = any(s.superefetivo(g, u, a) for g in u.golpes); ult = u.recebeu
        if not (se and rng.randrange(3)) and ult and ult.poder:
            ab = {T['FIRE']: H['FLASH FIRE'], T['WATER']: H['WATER ABSORB'], T['ELECTR']: H['VOLT ABSORB']}.get(ult.tipo)
            if ab and u.hab != ab:
                for m in outros:
                    if m.hab == ab and rng.randrange(2): return time.index(m)
        if u.status == SONO and u.hab == H['NATURAL CURE'] and u.hp >= u.hpmax // 2:
            if not ult and rng.randrange(2): return s.ia_melhor()
        if se and rng.randrange(10): return None
        if sum(v for v in u.est if v > 0) > 3: return None
        if ult and ult.poder:
            for alvo, mod in ((0, 2), (5, 3)):
                for m in outros:
                    ef = com_tipo(a, m, ult.tipo, 40)[1]
                    if (ef == 0) if alvo == 0 else (0 < ef < 10):
                        for g in m.golpes:
                            if s.superefetivo(g, m, a) and rng.randrange(mod) == 0: return time.index(m)
        return None
    def ia_melhor(s):
        """GetMostSuitableMonToSwitchInto, com a esquisitice do jogo (prefere quem APANHA mais do nosso tipo e tem golpe superefetivo)."""
        time = s.time[False]; a = s.campo[True]; inval = set()
        while True:
            best, bd = None, 10
            for i, m in enumerate(time):
                if not m.vivo() or m is s.campo[False] or i in inval: continue
                x = 10
                for ta in a.tipos:                                                    # os dois tipos do nosso, mesmo repetidos
                    for td in dict.fromkeys(m.tipos): x = x * EF[ta][td] // 10
                if x > bd: bd, best = x, i
            if best is None: break
            if any(s.superefetivo(g, time[best], a) for g in time[best].golpes): return best
            inval.add(best)
        best, bd = None, 0
        for i, m in enumerate(time):
            if not m.vivo() or m is s.campo[False]: continue
            for g in m.golpes:
                if g.poder > 1:
                    x = dano_previsto(s, s.campo[False], a, g)[0]                      # usa os atributos de quem está saindo, como no jogo
                    if x > bd: bd, best = x, i
        return best if best is not None else next(i for i, m in enumerate(time) if m.vivo() and m is not s.campo[False])
    def ia_item(s, u):
        vivos = sum(1 for m in s.time[False] if m.vivo())
        for i, it in enumerate(s.itens_ia):
            if not it: continue
            if i and vivos > len([x for x in s.tr.itens]) - i + 1: continue
            usa = False
            if it == 'FULL RESTORE': usa = u.hp < u.hpmax // 4 and u.hp > 0
            elif it in CURA: usa = 0 < u.hp and (u.hp < u.hpmax // 4 or u.hpmax - u.hp > CURA[it])
            elif it in TIRA_STATUS: usa = u.status in TIRA_STATUS[it] or (it == 'FULL HEAL' and u.confuso > 0)
            elif it in ITEM_X: usa = u.primeiro
            if usa: return i
        return None

    # --- estado que a TELA mostra ---
    def estado(s, fase='acao'):
        m, o = s.campo[True], s.campo[False]
        def fr(x): return (max(1, x.hp * 48 // x.hpmax) if x.hp > 0 else 0) / 48
        return dict(fase=fase, treinador=not s.selvagem, inimigo=dict(nome=o.nome, nivel=o.nivel, hp_frac=fr(o), status=SIGLA[o.status]),
                    eu=dict(nome=m.nome, nivel=m.nivel, hp=m.hp, hpmax=m.hpmax, status=SIGLA[m.status], xp_frac=0),
                    golpes=[dict(nome=g.nome, pp=m.pp[k], ppmax=m.ppmax[k]) for k, g in enumerate(m.golpes)])

    # --- o turno ---
    def rodar(s, limite=300):
        s.seg += TEMPO['inicio_selvagem' if s.selvagem else 'inicio_treinador']
        if s.reg is not None: s.reg.append('%s x %s' % (s.campo[True], s.campo[False]))
        ini = getattr(s.pol, 'comecar', None)
        if ini: ini(s)
        for m in sorted(s.campo.values(), key=lambda m: -velocidade(s, m)): s.habilidade_entrada(m)
        while s.fim is None and s.turno < limite: s.um_turno()
        r = Resultado(); r.venceu = s.fim == 'venceu'; r.fugiu = s.fim == 'fugiu'; r.turnos = s.turno; r.motivo = s.fim
        s.seg += TEMPO['fim_selvagem' if s.selvagem else 'fim_treinador']; r.segundos = s.seg; r.itens = s.gastos; r.log = s.reg; r.desmaios = s.desmaios
        for m in s.time[True]: m.entrar()
        return r

    def travado(s, m):
        """Golpe obrigatório (carga, fúria, recarga)."""
        if m.recarga: return ('recarga',)
        if m.carrega: return ('golpe', m.golpes.index(m.carrega))
        if m.furia: return ('golpe', m.golpes.index(m.furia[0]))
        return None

    def um_turno(s):
        m, o = s.campo[True], s.campo[False]; rng = s.rng; m.flinch = o.flinch = False; m.protegeu = o.protegeu = False; m.dano_fis = m.dano_esp = o.dano_fis = o.dano_esp = 0
        s.mem['mensagens'] = s.msgs; s.msgs = []
        ac = s.travado(m)
        if ac is None: ac = s.pol(s, s.mem); s.seg += TEMPO['menu']
        ai = s.travado(o) or s.ia_acao()
        if s.reg is not None: s.reg.append('--- turno %d: %s | %s %s | foe %s %s' % (s.turno + 1, m, ac, '', o, ai))
        ordem = []
        if ac[0] == 'fugir':
            s.fugas += 1; v, w = m.atr[VEL], max(1, o.atr[VEL])
            if v >= w or (v * 128 // w + 30 * s.fugas) % 256 > rng.randrange(256): s.fim = 'fugiu'; return
            s.seg += 2; ac = ('nada',)
        # trocas e itens vêm antes dos golpes
        for quem, x in ((True, ac), (False, ai)):
            if x[0] == 'trocar':
                s.seg += TEMPO['troca']; novo = s.time[quem][x[1]]; s.campo[quem].entrar(); s.entra(quem, novo)
            elif x[0] == 'item':
                s.seg += TEMPO['item']
                if quem: s.usar_item(x[1], x[2] if len(x) > 2 else None)
                else: s.item_ia(x[1])
        m, o = s.campo[True], s.campo[False]; g = {True: None, False: None}
        for quem, x in ((True, ac), (False, ai)):
            if x[0] == 'golpe': g[quem] = s.campo[quem].golpes[x[1]]
            elif x[0] == 'luta': g[quem] = GOLPES[165]                                 # Struggle
            elif x[0] == 'recarga': g[quem] = 'recarga'
        def chave(q):
            x = g[q]; c = s.campo[q]; pr = x.prio if isinstance(x, D.Golpe) else 0
            return (pr, c.item == 'QUICK CLAW' and rng.randrange(5) == 0, velocidade(s, c), rng.random())
        for q in sorted((q for q in (True, False) if g[q] is not None), key=chave, reverse=True):
            c, d = s.campo[q], s.campo[not q]
            if c.hp <= 0 or s.fim: continue
            if g[q] == 'recarga': c.recarga = False; s.seg += TEMPO['extra']; continue
            s.agir(c, d, g[q]); s.checar()
            if s.fim: return
        s.fim_de_turno()
        if s.fim is None: s.repor()
        s.turno += 1; m.primeiro = o.primeiro = False
        for c in s.campo.values():
            if c.crescido: pass

    def usar_item(s, nome, alvo=None):
        if s.bolsa.get(nome, 0) <= 0: return
        s.bolsa[nome] -= 1; s.gastos[nome] = s.gastos.get(nome, 0) + 1; m = s.campo[True] if alvo is None else s.time[True][alvo]
        if nome in CURA and m.hp > 0: m.hp = min(m.hpmax, m.hp + CURA[nome])
        if nome in TIRA_STATUS:
            if m.status in TIRA_STATUS[nome]: m.status = OK
            if nome in ('FULL HEAL', 'FULL RESTORE', 'LUM BERRY'): m.confuso = 0
        if nome in ITEM_X: s.muda(m, ITEM_X[nome], 1, True)
        elif nome == 'GUARD SPEC.': s.nevoa[True] = 5
        elif nome == 'DIRE HIT': m.foco = True
        elif nome in ('REVIVE', 'MAX REVIVE') and m.hp <= 0: m.hp = m.hpmax // (2 if nome == 'REVIVE' else 1); m.status = OK
        elif nome in ETER:
            n, todos = ETER[nome]; ks = range(len(m.pp)) if todos else [min(range(len(m.pp)), key=lambda k: m.pp[k] / m.ppmax[k] - (0.01 if m.golpes[k].poder else 0))]
            for k in ks: m.pp[k] = min(m.ppmax[k], m.pp[k] + n)
    def item_ia(s, i):
        it = s.itens_ia[i]; s.itens_ia[i] = None; u = s.campo[False]; s.diz('%s used %s!' % (s.tr.nome, it))
        if it in CURA: u.hp = min(u.hpmax, u.hp + CURA[it])
        if it in TIRA_STATUS and u.status in TIRA_STATUS[it]: u.status = OK
        if it in ('FULL HEAL', 'FULL RESTORE'): u.confuso = 0
        if it in ITEM_X: s.muda(u, ITEM_X[it], 1, True)

    def checar(s):
        """Desmaios, XP e fim."""
        m, o = s.campo[True], s.campo[False]
        if o.hp <= 0 and not o.crescido:
            o.crescido = True; s.seg += TEMPO['desmaio']; s.diz('%s fainted!' % s.rotulo(o)); s.dar_xp(o)
            if not s.banco(False) and m.hp > 0: s.fim = 'venceu'; return
        if m.hp <= 0 and not m.crescido:
            m.crescido = True; m.status = OK; s.seg += TEMPO['desmaio']; s.desmaios += 1; s.diz('%s fainted!' % m.nome)
            if not s.banco(True): s.fim = 'perdeu'
    def dar_xp(s, o):
        ps = [m for m in s.time[True] if m.lutou and m.hp > 0]
        if not ps: return
        base = o.e.xp * o.nivel // 7; base = max(1, base // len(ps))
        for m in ps: ganhar_xp(m, base * 150 // 100 if not s.selvagem else base, o.e.ev, s)
    def repor(s):
        m, o = s.campo[True], s.campo[False]
        if o.hp <= 0:
            if not s.banco(False): s.fim = 'venceu' if m.hp > 0 or s.banco(True) else 'perdeu'
            if s.fim: return
        if m.hp <= 0:
            if not s.banco(True): s.fim = 'perdeu'; return
            esc = getattr(s.pol, 'proximo', None); vivos = [i for i, x in enumerate(s.time[True]) if x.vivo() and x is not m]
            i = esc(s, s.mem) if esc else vivos[0]; s.seg += TEMPO['troca']; s.entra(True, s.time[True][i if i in vivos else vivos[0]])
        if o.hp <= 0: s.seg += TEMPO['proximo']; s.entra(False, s.time[False][s.ia_melhor()])
        s.checar()

    # --- fim de turno ---
    def fim_de_turno(s):
        for e in (True, False):
            for d in (s.reflect, s.tela, s.salva, s.nevoa):
                if d[e]: d[e] -= 1
        if s.clima and s.clima_n:
            s.clima_n -= 1
            if s.clima_n == 0: s.clima = None
        ordem = sorted(s.campo.values(), key=lambda m: -velocidade(s, m))
        if s.clima in ('granizo', 'areia'):
            for m in ordem:
                if m.hp > 0 and not (s.clima == 'granizo' and T['ICE'] in m.tipos) and not (s.clima == 'areia' and set(m.tipos) & {T['ROCK'], T['GROUND'], T['STEEL']}) and m.invul == 0:
                    s.ferir(m, max(1, m.hpmax // 16), False); s.seg += 1.0
            s.checar()
            if s.fim: return
        for m in ordem:
            o = s.campo[not m.eu]
            if m.hp <= 0: continue
            if m.item == 'LEFTOVERS' and m.hp < m.hpmax: m.hp = min(m.hpmax, m.hp + max(1, m.hpmax // 16)); s.seg += 1.0
            if m.semente and o.hp > 0: x = s.ferir(m, max(1, m.hpmax // 8), False); o.hp = min(o.hpmax, o.hp + x); s.seg += 1.3
            if m.hp > 0 and m.status in (VENENO, QUEIMA): s.ferir(m, max(1, m.hpmax // 8), False); s.seg += 1.2
            if m.hp > 0 and m.status == TOXICO: s.ferir(m, max(1, m.hpmax // 16) * m.tox, False); m.tox = min(15, m.tox + 1); s.seg += 1.2
            if m.hp > 0 and m.pesadelo and m.status == SONO: s.ferir(m, max(1, m.hpmax // 4), False)
            if m.hp > 0 and m.maldito: s.ferir(m, max(1, m.hpmax // 4), False); s.seg += 1.2
            if m.hp > 0 and m.preso:
                m.preso -= 1
                if m.preso: s.ferir(m, max(1, m.hpmax // 16), False); s.seg += 1.2
            if m.provocado: m.provocado -= 1
            if m.desab_n:
                m.desab_n -= 1
                if not m.desab_n: m.desab = None
            if m.bocejo:
                m.bocejo -= 1
                if not m.bocejo: s.por_status(m, SONO, forca=True)
            if m.hab == H['SHED SKIN'] and m.status and s.rng.randrange(3) == 0: m.status = OK
            if m.hab == H['SPEED BOOST'] and not m.primeiro: s.muda(m, VEL, 1, True)
            if not m.protegeu: m.protege_n = 0
            s.checar()
            if s.fim: return
        for e in (True, False):
            f = s.futuro[e]
            if f:
                f[0] -= 1
                if f[0] == 0:
                    s.futuro[e] = None; m = s.campo[e]
                    if m.hp > 0 and s.rng.randrange(100) < 90: s.ferir(m, f[1]); s.seg += 1.5
        s.checar()

    # --- um golpe ---
    def agir(s, a, d, g):
        rng = s.rng; k = a.golpes.index(g) if g in a.golpes else None
        # impedimentos
        if a.status == SONO:
            a.sono -= 2 if a.hab == H['EARLY BIRD'] else 1
            if a.sono > 0: s.seg += TEMPO['extra'] + .4; s.parar(a); return
            a.status = OK; s.diz('%s woke up!' % s.rotulo(a)); s.seg += 1.0
        elif a.status == GELO:
            if rng.randrange(5) and g.efeito != 125 and g.id != 172: s.seg += TEMPO['extra']; s.parar(a); return
            a.status = OK; s.diz('%s was defrosted!' % s.rotulo(a))
        if a.flinch: a.flinch = False; s.seg += TEMPO['extra']; s.parar(a); return
        if a.confuso:
            a.confuso -= 1; s.seg += .8
            if a.confuso:
                if rng.randrange(2):
                    x = max(1, a.atr[ATK] * _EST[a.est[ATK] + 6][0] // _EST[a.est[ATK] + 6][1] * 40 * (2 * a.nivel // 5 + 2) // max(1, a.atr[DEF] * _EST[a.est[DEF] + 6][0] // _EST[a.est[DEF] + 6][1]) // 50) + 2
                    s.ferir(a, x * (100 - rng.randrange(16)) // 100, False); s.seg += TEMPO['golpe']; s.parar(a); return
            else: s.diz('%s snapped out of confusion!' % s.rotulo(a))
        if a.status == PARAL and rng.randrange(4) == 0: s.seg += TEMPO['extra']; s.parar(a); return
        if a.atraido and rng.randrange(2): s.seg += TEMPO['extra']; s.parar(a); return
        if g is a.desab: s.seg += TEMPO['extra']; return
        # PP (não gasta no 2º turno de golpe carregado/fúria)
        if k is not None and a.carrega is not g and not (a.furia and a.furia[0] is g):
            if a.pp[k] <= 0: return
            a.pp[k] -= 2 if d.hab == H['PRESSURE'] and a.pp[k] > 1 else 1
        a.ultimo = g; a.usados.append(g); s.seg += TEMPO['golpe']; s.diz('%s used %s!' % (s.rotulo(a), g.nome)); ef = g.efeito
        # golpes de carga
        if ef in (39, 75, 145, 151, 155) and a.carrega is not g:
            if not (ef == 151 and s.clima == 'sol'):
                a.carrega = g; a.invul = {'FLY': 1, 'BOUNCE': 1, 'DIG': 2, 'DIVE': 3}.get(g.nome, 0) if ef == 155 else 0
                s.diz('%s %s!' % (s.rotulo(a), {39: 'whipped up a whirlwind', 75: 'is glowing', 145: 'lowered its head', 151: 'took in sunlight'}.get(ef) or {'FLY': 'flew up high', 'DIG': 'dug a hole', 'DIVE': 'hid underwater'}.get(g.nome, 'sprang up')))
                if ef == 145: s.muda(a, DEF, 1, True)
                return
        a.carrega = None; a.invul = 0
        f = _STATUS.get(ef)
        if g.poder == 0 and ef not in (0,): s.golpe_status(a, d, g, ef); return
        # acerto
        if d.protegeu: s.seg += .6; s.errou(a, d, g); return
        if ef == 158 and not a.primeiro: return
        if ef == 8 and d.status != SONO: return
        if ef == 92 and a.status != SONO: return
        if not s.acerta(a, d, g): s.seg += .6; s.errou(a, d, g); return
        if ef == 38:
            if d.nivel > a.nivel or d.hab == H['STURDY'] or com_tipo(a, d, g.tipo, 40)[1] == 0: return
            s.ferir(d, d.hp); return
        if ef in FIXO:
            if com_tipo(a, d, g.tipo, 1)[1] == 0: return
            x = FIXO[ef](a, d) if ef != 88 else max(1, a.nivel * (rng.randrange(101) + 50) // 100); d.recebeu = g; s.sofre(d, g, s.ferir(d, x)); return
        if ef == 189: x = max(0, d.hp - a.hp); s.ferir(d, x); return
        if ef == 148:
            if s.futuro[d.eu] is None: s.futuro[d.eu] = [3, dano_base(s, a, d, g, g.poder, 9 if False else g.tipo)]
            return
        if ef in (89, 144):
            x = (a.dano_fis if ef == 89 else a.dano_esp) * 2
            if x and com_tipo(a, d, g.tipo, 1)[1]: s.ferir(d, x)
            return
        p, t = poder_do_golpe(s, a, d, g, rng)
        if d.hab in _ABSORVE and _ABSORVE[d.hab] == t and g.poder:
            if d.hab == H['FLASH FIRE']: d.fogo = True
            else: d.hp = min(d.hpmax, d.hp + d.hpmax // 4)
            d.recebeu = g; s.seg += 1.0; return
        if g.nome in ('EARTHQUAKE', 'MAGNITUDE') and d.invul == 2: p *= 2
        if g.nome == 'STOMP' and False: p *= 2
        vezes = 1
        if ef == 29: r = rng.randrange(4); vezes = r + 2 if r < 2 else rng.randrange(4) + 2
        elif ef in (44, 77): vezes = 2
        elif ef == 104: vezes = 3
        total = 0; ee = 10
        for v in range(vezes):
            crit = s.critico(a, d, g)
            x = dano_base(s, a, d, g, p * (v + 1) if ef == 104 else p, t, crit) * (2 if crit else 1); x, ee = com_tipo(a, d, t, x)
            if ee == 0: s.seg += .8; s.diz("It doesn't affect %s..." % s.rotulo(d)); break
            x = max(1, x * (100 - rng.randrange(16)) // 100)
            if ef == 101: x = min(x, d.hp - 1)
            sub = d.sub > 0; tirou = s.ferir(d, x); total += tirou; d.recebeu = g; s.sofre(d, g, tirou)
            if crit: s.seg += .9; s.diz('A critical hit!')
            if d.hp <= 0 or a.hp <= 0: break
            if v: s.seg += .5
        if ee and ee != 10: s.seg += .9
        if ee == 0:
            if ef == 7: a.hp = 0
            return
        sub = d.sub > 0
        # efeitos depois do dano
        if ef in (3, 8): a.hp = min(a.hpmax, a.hp + max(1, total // 2)) if d.hab != H['LIQUID OOZE'] else max(0, a.hp - total // 2); s.seg += .9
        elif ef == 48 and a.hab != H['ROCK HEAD']: s.ferir(a, max(1, total // 4), False); s.seg += .8
        elif ef == 198 and a.hab != H['ROCK HEAD']: s.ferir(a, max(1, total // 3), False); s.seg += .8
        elif ef == 7: a.hp = 0
        elif ef == 80: a.recarga = True
        elif ef == 27:
            if a.furia is None: a.furia = [g, rng.randrange(2) + 1]
            else:
                a.furia[1] -= 1
            if a.furia and a.furia[1] <= 0: a.furia = None; s.confundir(a)
        elif ef == 42 and d.hp > 0 and not d.preso and not sub: d.preso = rng.randrange(4) + 3
        elif ef == 204: s.muda(a, SPA, -2, True)
        elif ef == 182: s.muda(a, ATK, -1, True); s.muda(a, DEF, -1, True)
        elif ef == 129: a.preso = 0; a.semente = False; s.espinhos[a.eu] = 0
        elif ef == 186: s.reflect[d.eu] = s.tela[d.eu] = 0
        elif ef == 125 and d.status == GELO: d.status = OK
        if d.status == GELO and t == T['FIRE'] and d.hp > 0: d.status = OK
        # contato
        if d.hp >= 0 and g.flags & 1 and a.hp > 0:
            if d.hab == H['STATIC'] and rng.randrange(3) == 0: s.por_status(a, PARAL)
            elif d.hab == H['POISON POINT'] and rng.randrange(3) == 0: s.por_status(a, VENENO)
            elif d.hab == H['FLAME BODY'] and rng.randrange(3) == 0: s.por_status(a, QUEIMA)
            elif d.hab == H['ROUGH SKIN']: s.ferir(a, max(1, a.hpmax // 16), False)
            elif d.hab == H['EFFECT SPORE'] and rng.randrange(10) == 0: s.por_status(a, rng.choice((SONO, VENENO, PARAL)))
        if d.hp <= 0: return
        ch = g.chance * (2 if a.hab == H['SERENE GRACE'] else 1)
        if ef in _SEC and not sub and d.hab != H['SHIELD DUST'] and rng.randrange(100) < ch:
            q, v = _SEC[ef]
            if q == 'st': s.por_status(d, v, a)
            elif q == 'est': s.muda(d, v[0], v[1])
            elif q == 'conf': s.confundir(d)
            elif q == 'flinch' and d.hab != H['INNER FOCUS']: d.flinch = True
            elif q == 'tri': s.por_status(d, rng.choice((QUEIMA, GELO, PARAL)), a)
        elif ef in _PROPRIO and rng.randrange(100) < ch:
            for kk, n in _PROPRIO[ef]: s.muda(a, kk, n, True)
        elif ef == 197 and not sub and rng.randrange(100) < ch: s.por_status(d, PARAL, a)

    def parar(s, a): a.carrega = None; a.invul = 0; a.furia = None
    def sofre(s, d, g, x):
        if FISICO[g.tipo]: d.dano_fis = x
        else: d.dano_esp = x
    def errou(s, a, d, g):
        s.diz("%s's attack missed!" % s.rotulo(a)); a.furia = None
        if g.efeito == 45: x, ef = dano_previsto(s, a, d, g); s.ferir(a, max(1, min(x // 2, d.hpmax // 2)), False) if ef else None
        if g.efeito == 7: a.hp = 0
    def acerta(s, a, d, g):
        if d.invul:
            if not ((d.invul == 1 and g.nome in ('GUST', 'THUNDER', 'TWISTER', 'SKY UPPERCUT')) or (d.invul == 2 and g.nome in ('EARTHQUAKE', 'MAGNITUDE', 'FISSURE')) or (d.invul == 3 and g.nome in ('SURF', 'WHIRLPOOL'))): return False
        if g.prec == 0 or g.efeito in (17, 78): return True
        prec = g.prec
        if g.efeito == 152:
            if s.clima == 'chuva': return True
            if s.clima == 'sol': prec = 50
        if g.efeito == 38: return s.rng.randrange(100) < 30 + max(0, a.nivel - d.nivel)
        n = max(-6, min(6, a.est[PREC] - d.est[EVA])); x, y = _PREC[n + 6]; c = x * prec // y
        if a.hab == H['COMPOUNDEYES']: c = c * 130 // 100
        if d.hab == H['SAND VEIL'] and s.clima == 'areia': c = c * 80 // 100
        if a.hab == H['HUSTLE'] and FISICO[g.tipo]: c = c * 80 // 100
        return s.rng.randrange(100) + 1 <= c
    def critico(s, a, d, g):
        if d.hab in (H['BATTLE ARMOR'], H['SHELL ARMOR']): return False
        n = (2 if a.foco else 0) + (1 if g.efeito in (43, 75, 200, 209) else 0)
        return s.rng.randrange(_CRIT[min(4, n)]) == 0

    def golpe_status(s, a, d, g, ef):
        rng = s.rng
        if ef in _SOBE:
            ok = [s.muda(a, k, n, True) for k, n in _SOBE[ef]]; return
        if ef in _DESCE:
            if d.protegeu or d.sub or not s.acerta(a, d, g): s.seg += .6; s.diz("%s's attack missed!" % s.rotulo(a)); return
            for k, n in _DESCE[ef]: s.muda(d, k, n)
            return
        if ef in (1, 33, 66, 67, 167):
            if g.tipo == T['GRASS'] and False: return
            if d.protegeu or d.sub or not s.acerta(a, d, g): s.seg += .6; s.diz("%s's attack missed!" % s.rotulo(a)); return
            if ef == 67 and com_tipo(a, d, g.tipo, 40)[1] == 0: return
            s.por_status(d, {1: SONO, 33: TOXICO, 66: VENENO, 67: PARAL, 167: QUEIMA}[ef], a)
        elif ef in (49, 118, 166, 199):
            if d.protegeu or not s.acerta(a, d, g): s.seg += .6; s.diz("%s's attack missed!" % s.rotulo(a)); return
            if ef == 118: s.muda(d, ATK, 2, True)
            if ef == 166: s.muda(d, SPA, 1, True)
            s.confundir(d)
        elif ef in (32, 157, 132, 133, 134):
            n = 2
            if ef in (132, 133, 134) and s.clima: a.hp = min(a.hpmax, a.hp + (a.hpmax * 2 // 3 if s.clima == 'sol' else a.hpmax // 4)); return
            a.hp = min(a.hpmax, a.hp + a.hpmax // n)
        elif ef == 37:
            if a.hp < a.hpmax: a.hp = a.hpmax; a.status = SONO; a.sono = 3
        elif ef == 35: s.tela[a.eu] = s.tela[a.eu] or 5
        elif ef == 65: s.reflect[a.eu] = s.reflect[a.eu] or 5
        elif ef == 124: s.salva[a.eu] = s.salva[a.eu] or 5
        elif ef == 46: s.nevoa[a.eu] = 5
        elif ef == 47: a.foco = True
        elif ef == 25: a.est = [0] * 7; d.est = [0] * 7; s.diz('All stat changes were eliminated!')
        elif ef == 136: s.clima, s.clima_n = 'chuva', 5
        elif ef == 137: s.clima, s.clima_n = 'sol', 5
        elif ef == 164: s.clima, s.clima_n = 'granizo', 5
        elif ef == 115: s.clima, s.clima_n = 'areia', 5
        elif ef == 111 or ef == 116:
            if rng.randrange(1 << min(3, a.protege_n)) == 0: a.protegeu = True; a.protege_n += 1
            else: a.protege_n = 0
        elif ef == 84:
            if T['GRASS'] not in d.tipos and not d.sub and s.acerta(a, d, g): d.semente = True
        elif ef == 79:
            if not a.sub and a.hp > a.hpmax // 4: a.sub = a.hpmax // 4; a.hp -= a.sub
        elif ef == 106: d.medo = True
        elif ef == 107:
            if d.status == SONO: d.pesadelo = True
        elif ef == 109:
            if T['GHOST'] in a.tipos: s.ferir(a, max(1, a.hpmax // 2), False); d.maldito = True
            else: s.muda(a, VEL, -1, True); s.muda(a, ATK, 1, True); s.muda(a, DEF, 1, True)
        elif ef == 112: s.espinhos[d.eu] = min(3, s.espinhos[d.eu] + 1)
        elif ef == 28:
            if s.selvagem:
                if a.nivel >= d.nivel: s.fim = 'fugiu'
                return
            b = [m for m in s.time[d.eu] if m.vivo() and m is not d]
            if b and d.hab != H['SUCTION CUPS'] and s.acerta(a, d, g): d.entrar(); s.entra(d.eu, rng.choice(b)); s.seg += 2; s.diz('%s was dragged out!' % s.rotulo(s.campo[d.eu]))
        elif ef == 86:
            if d.ultimo and d.ultimo in d.golpes and not d.desab and s.acerta(a, d, g): d.desab = d.ultimo; d.desab_n = rng.randrange(4) + 2
        elif ef == 187:
            if not d.status and not d.bocejo and d.hab not in (H['INSOMNIA'], H['VITAL SPIRIT']) and not s.salva[d.eu]: d.bocejo = 2
        elif ef == 120:
            if s.mem.get('sexo_oposto', rng.randrange(2)) and d.hab != H['OBLIVIOUS']: d.atraido = True
        elif ef == 165: d.tormento = True
        elif ef == 175: d.provocado = 2
        elif ef == 153:
            if s.selvagem: s.fim = 'fugiu'
        elif ef == 142:
            if a.hp > a.hpmax // 2: a.hp -= a.hpmax // 2; a.est[ATK] = 6
        elif ef == 57: pass

_ABSORVE = {H['WATER ABSORB']: T['WATER'], H['VOLT ABSORB']: T['ELECTR'], H['FLASH FIRE']: T['FIRE']}
_STATUS = {}
_SOBE = {10: [(ATK, 1)], 11: [(DEF, 1)], 12: [(VEL, 1)], 13: [(SPA, 1)], 14: [(SPD, 1)], 15: [(PREC, 1)], 16: [(EVA, 1)], 50: [(ATK, 2)], 51: [(DEF, 2)], 52: [(VEL, 2)], 53: [(SPA, 2)], 54: [(SPD, 2)],
         108: [(EVA, 1)], 156: [(DEF, 1)], 206: [(DEF, 1), (SPD, 1)], 208: [(ATK, 1), (DEF, 1)], 211: [(SPA, 1), (SPD, 1)], 212: [(ATK, 1), (VEL, 1)], 174: [(SPD, 0)], 160: []}
_DESCE = {18: [(ATK, -1)], 19: [(DEF, -1)], 20: [(VEL, -1)], 21: [(SPA, -1)], 22: [(SPD, -1)], 23: [(PREC, -1)], 24: [(EVA, -1)], 58: [(ATK, -2)], 59: [(DEF, -2)], 60: [(VEL, -2)], 61: [(SPA, -2)],
          62: [(SPD, -2)], 205: [(ATK, -1), (DEF, -1)]}
_SEC = {2: ('st', VENENO), 77: ('st', VENENO), 209: ('st', VENENO), 202: ('st', TOXICO), 4: ('st', QUEIMA), 125: ('st', QUEIMA), 200: ('st', QUEIMA), 5: ('st', GELO), 6: ('st', PARAL), 152: ('st', PARAL),
        36: ('tri', 0), 76: ('conf', 0), 31: ('flinch', 0), 150: ('flinch', 0), 146: ('flinch', 0), 75: ('flinch', 0), 158: ('flinch', 0), 92: ('flinch', 0), 68: ('est', (ATK, -1)), 69: ('est', (DEF, -1)),
        70: ('est', (VEL, -1)), 71: ('est', (SPA, -1)), 72: ('est', (SPD, -1)), 73: ('est', (PREC, -1))}
_PROPRIO = {138: [(DEF, 1)], 139: [(ATK, 1)], 140: [(ATK, 1), (DEF, 1), (VEL, 1), (SPA, 1), (SPD, 1)]}


# ---------------- XP, nível, golpes novos, evolução ----------------
def ganhar_xp(m, xp, ev=(0,) * 6, L=None):
    """Soma XP e EVs; sobe de nível (e pergunta ao plano se aprende golpe)."""
    soma = sum(m.ev)
    for k in range(6):
        g = min(ev[k], 255 - m.ev[k], 510 - soma)
        if g > 0: m.ev[k] += g; soma += g
    if m.nivel >= 100: return
    m.xp += xp
    if L is not None: L.seg += TEMPO['xp']
    while m.nivel < 100 and D.xp_do_nivel(m.e.curva, m.nivel + 1) <= m.xp:
        m.nivel += 1; m.recalcular()
        if L is not None: L.seg += TEMPO['nivel']; L.diz('%s grew to LV. %d!' % (m.nome, m.nivel))
        for nv, g in D.aprende(m.e.id):
            if nv == m.nivel and g not in m.golpes: aprender(m, g, L)

def aprender(m, g, L=None, plano=None):
    """Aplica o plano de golpes: L.aprender(mon, golpe) -> índice a esquecer, ou None para recusar."""
    if len(m.golpes) < 4: m.golpes.append(g); m.pp.append(g.pp); m.ppmax.append(g.pp); return True
    f = plano or (L.aprender if L is not None else None); k = f(m, g) if f else None
    if L is not None: L.seg += 6 if k is None else 9
    if k is None: return False
    m.golpes[k] = g; m.pp[k] = m.ppmax[k] = g.pp; return True

def evoluir(m, plano=None):
    """Evolução por nível depois da luta. Devolve se evoluiu."""
    for met, par, novo in D.evolui(m.e.id):
        if met == 4 and m.nivel >= par:
            m.e = novo; m.nome = novo.nome; m.tipos = novo.tipos; m.hab = novo.habs[0]; m.recalcular()
            for nv, g in D.aprende(novo.id):
                if nv == m.nivel and g not in m.golpes: aprender(m, g, None, plano)
            return True
    return False


# ---------------- políticas ----------------
def politica_simples(L, mem):
    """Referência: sempre o golpe que mais tira do HP que resta (sem itens)."""
    m, o = L.campo[True], L.campo[False]; best = None
    for k, g in enumerate(m.golpes):
        if m.pp[k] <= 0 or g is m.desab: continue
        x, ef = dano_previsto(L, m, o, g); v = min(1, x * .92 / max(1, o.hp)) * (g.prec or 100) / 100
        if g.efeito in (7, 80, 39, 75, 145, 151, 155, 148): v *= .4
        if best is None or v > best[0]: best = (v, k)
    return ('golpe', best[1]) if best else ('luta',)

def lutar(eu, ele, politica=politica_simples, **op): return Luta(eu, ele, politica, **op).rodar()

def taxa(monta, n=300, semente=1):
    """monta(rng) -> Luta. Devolve (vitórias/n, média de segundos, média de turnos)."""
    v = t = tt = 0
    for i in range(n):
        L = monta(random.Random(semente * 100003 + i)); r = L.rodar(); v += r.venceu; t += r.segundos; tt += r.turnos
    return v / n, t / n, tt / n


if __name__ == '__main__':
    import time as _t
    def m1(rng): return Luta([Mon('SQUIRTLE', 5, sortear_iv(rng), rng.randrange(25))], time_do_treinador(327), politica_simples, treinador=327, rng=rng)
    t0 = _t.perf_counter(); print('rival 1 com Squirtle:', taxa(m1, 500), '%.1f ms/luta' % ((_t.perf_counter() - t0) * 2))
    def m2(rng): return Luta([Mon('BLASTOISE', 55, sortear_iv(rng), rng.randrange(25), ['SURF', 'ICE BEAM', 'EARTHQUAKE', 'BITE'], hab=H['TORRENT'])], time_do_treinador(439), politica_simples, treinador=439, rng=rng, insignias=range(1, 9))
    t0 = _t.perf_counter(); print('campeão com Blastoise 55 sem itens:', taxa(m2, 200), '%.1f ms/luta' % ((_t.perf_counter() - t0) * 5))
