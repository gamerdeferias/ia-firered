"""O "detonado": tudo o que dá para estudar ANTES da corrida, lido da ROM (firered.gba, USA Rev 1). Nada aqui lê memória do jogo.

Uso rápido:
  import dados_rom as D
  D.E('SQUIRTLE') -> Especie        D.G('SURF') -> Golpe          D.item('POTION') -> Item
  D.TREINADORES[414] -> Treinador   D.aprende('SQUIRTLE') -> [(nivel, golpe)]
  D.mapa((3, 1)) -> Mapa (tamanho, colisão, portas, pessoas, placas, itens escondidos, gatilhos)
  D.selvagens((1, 0)) -> {'grama': (taxa, [(chance, especie, nmin, nmax)...]), ...}
  D.scripts(ptr) -> instruções do script de evento (quem dá item, quem luta, que flag liga)
  python dados_rom.py            confere valores conhecidos do jogo
  python dados_rom.py treinador BROCK | mapa 3 1 | loja | especie SQUIRTLE | item TM13
"""
import functools, os, struct, sys
from collections import namedtuple
import config

with open(config.ROM, 'rb') as _f: R = _f.read()
def u8(a): return R[a & 0x1FFFFFF]
def u16(a): return struct.unpack_from('<H', R, a & 0x1FFFFFF)[0]
def s16(a): return struct.unpack_from('<h', R, a & 0x1FFFFFF)[0]
def u32(a): return struct.unpack_from('<I', R, a & 0x1FFFFFF)[0]
def ponteiro(v): return 0x08000000 <= v < 0x09000000

# ---------------- endereços da Rev 1 ----------------
A_NOMES_ESP, A_NOMES_GOLPE = 0x245F5B - 11, 0x247111 - 13
A_GOLPES, A_BASE, A_TIPOS = 0x250C74, 0x2547F4, 0x24F0C0
A_XP, A_NATUREZA = 0x253B54, 0x252BB8
A_APRENDE, A_EVOLUI = 0x25D824, 0x2597C4
A_TREINADORES, A_ITENS = 0x23EB38, 0x3DB098
A_MT_GOLPES, A_MT_APRENDE = 0x45A604, 0x252C38
A_SELVAGENS, A_MAPAS, A_SECOES = 0x3C9D28, 0x352718, 0x3F1D1C
A_IA, A_NOMES_HAB = 0x1D9C64, 0x24FCB0

# ---------------- texto ----------------
_CH = {0x00: ' ', 0xAB: '!', 0xAC: '?', 0xAD: '.', 0xAE: '-', 0xB0: '…', 0xB1: '“', 0xB2: '”', 0xB3: "'", 0xB4: "'", 0xB5: '♂', 0xB6: '♀',
       0xB7: '$', 0xB8: ',', 0xBA: '/', 0x1B: 'é', 0x2D: '&', 0xF0: ':', 0x5C: '(', 0x5D: ')', 0x5B: '%', 0x2E: '+', 0x35: '=',
       0xFA: '\n', 0xFB: '\n\n', 0xFE: '\n', 0x34: 'Lv', 0x53: 'PK', 0x54: 'MN'}
for _i in range(26): _CH[0xBB + _i] = chr(65 + _i); _CH[0xD5 + _i] = chr(97 + _i)
for _i in range(10): _CH[0xA1 + _i] = str(_i)
_VAR = {1: '{JOGADOR}', 2: '{V1}', 3: '{V2}', 4: '{V3}', 6: '{RIVAL}'}

def texto(a, n=2000):
    """Texto do jogo a partir do endereço a (as quebras de linha viram \\n)."""
    a &= 0x1FFFFFF; s = []; fim = a + n
    while a < fim and R[a] != 0xFF:
        c = R[a]
        if c == 0xFD: s.append(_VAR.get(R[a + 1], '{%d}' % R[a + 1])); a += 2; continue
        if c == 0xFC: a += 3 if R[a + 1] in (1, 2, 3, 5, 6, 8, 0xD, 0x11, 0x12, 0x13, 0x14) else 5 if R[a + 1] == 4 else 4 if R[a + 1] in (0xB, 0x10) else 2; continue
        if c == 0xF9: s.append({5: 'Lv', 8: 'No'}.get(R[a + 1], '#')); a += 2; continue
        s.append(_CH.get(c, '~')); a += 1
    return ''.join(s)

# ---------------- tipos, naturezas ----------------
TIPOS = ['NORMAL', 'FIGHT', 'FLYING', 'POISON', 'GROUND', 'ROCK', 'BUG', 'GHOST', 'STEEL', '???', 'FIRE', 'WATER', 'GRASS', 'ELECTR', 'PSYCHC', 'ICE', 'DRAGON', 'DARK']
T = {n: i for i, n in enumerate(TIPOS)}
def especial(tipo): return tipo >= 9            # na 3ª geração a categoria vem do TIPO (fogo, água, planta, elétrico, psíquico, gelo, dragão, sombrio)

def _tipos():
    ef = {}; i = A_TIPOS
    while R[i] != 0xFF:
        if R[i] != 0xFE: ef[(R[i], R[i + 1])] = R[i + 2]          # x10: 0, 5, 20
        i += 3
    return ef
EFETIVIDADE = _tipos()
def efetividade(tipo, alvo):
    """Multiplicador do tipo do golpe contra os tipos do alvo (0, 0.25, 0.5, 1, 2, 4)."""
    m = 1.0
    for t in set(alvo): m *= EFETIVIDADE.get((tipo, t), 10) / 10
    return m

NATUREZAS = ['HARDY', 'LONELY', 'BRAVE', 'ADAMANT', 'NAUGHTY', 'BOLD', 'DOCILE', 'RELAXED', 'IMPISH', 'LAX', 'TIMID', 'HASTY', 'SERIOUS', 'JOLLY', 'NAIVE',
             'MODEST', 'MILD', 'QUIET', 'BASHFUL', 'RASH', 'CALM', 'GENTLE', 'SASSY', 'CAREFUL', 'QUIRKY']
# NAT[n] = (atk, def, vel, spa, spd), cada um -1, 0 ou +1 (= ±10%)
NAT = [tuple(struct.unpack_from('5b', R, A_NATUREZA + 5 * i)) for i in range(25)]

# ---------------- golpes ----------------
Golpe = namedtuple('Golpe', 'id nome efeito poder tipo prec pp chance alvo prio flags')
def _golpe(i):
    b = R[A_GOLPES + 12 * i: A_GOLPES + 12 * i + 12]
    return Golpe(i, texto(A_NOMES_GOLPE + 13 * i, 13), b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7] - 256 if b[7] > 127 else b[7], b[8])
GOLPES = [_golpe(i) for i in range(355)]
_G = {g.nome: g for g in GOLPES[1:]}
def G(x):
    """Golpe pelo nome da tela ('WATER GUN') ou pelo número."""
    if isinstance(x, Golpe): return x
    return GOLPES[x] if isinstance(x, int) else _G[x.upper()]

# ---------------- espécies ----------------
Especie = namedtuple('Especie', 'id nome base tipos captura xp ev itens genero amizade curva habs')
def _especie(i):
    b = R[A_BASE + 28 * i: A_BASE + 28 * i + 28]; ev = b[10] | b[11] << 8
    return Especie(i, texto(A_NOMES_ESP + 11 * i, 11), tuple(b[0:6]), (b[6], b[7]), b[8], b[9], tuple(ev >> 2 * k & 3 for k in range(6)),
                   struct.unpack_from('<HH', b, 12), b[16], b[18], b[19], (b[22], b[23]))
ESPECIES = [_especie(i) for i in range(412)]            # base e ev na ordem: hp, atk, def, VEL, spa, spd
_E = {e.nome: e for e in reversed(ESPECIES[1:])}
def E(x):
    if isinstance(x, Especie): return x
    return ESPECIES[x] if isinstance(x, int) else _E[x.upper()]
HABILIDADES = [texto(A_NOMES_HAB + 13 * i, 13) for i in range(78)]

def xp_do_nivel(curva, n):
    """XP total no começo do nível n. curva: 0 média-rápida, 1 errática, 2 flutuante, 3 média-lenta, 4 rápida, 5 lenta."""
    return u32(A_XP + 4 * (101 * curva + n))
def nivel_do_xp(curva, xp):
    n = 1
    while n < 100 and xp_do_nivel(curva, n + 1) <= xp: n += 1
    return n

@functools.lru_cache(None)
def aprende(e):
    """[(nivel, Golpe)] aprendidos por nível."""
    p = u32(A_APRENDE + 4 * E(e).id); out = []
    while u16(p) != 0xFFFF: out.append((u16(p) >> 9, GOLPES[u16(p) & 0x1FF])); p += 2
    return out
def golpes_no_nivel(e, n):
    """Os 4 golpes com que a espécie aparece no nível n (selvagem ou treinador sem golpes próprios)."""
    g = []
    for nv, m in aprende(E(e).id):
        if nv > n: break
        if m not in g:
            if len(g) == 4: g.pop(0)
            g.append(m)
    return g

# método de evolução: 1/2/3 amizade, 4 nível, 5 troca, 6 troca com item, 7 pedra, 8/9/10 Tyrogue...
def evolui(e): return [(m, p, ESPECIES[d]) for m, p, d in (struct.unpack_from('<HHH', R, A_EVOLUI + 40 * E(e).id + 8 * k) for k in range(5)) if m]

# ---------------- itens ----------------
Item = namedtuple('Item', 'id nome preco hold param bolso importancia')
BOLSOS = {1: 'ITEMS', 2: 'KEY ITEMS', 3: 'POKé BALLS', 4: 'TM CASE', 5: 'BERRY POUCH'}
def _item(i):
    a = A_ITENS + 44 * i
    return Item(i, texto(a, 14), u16(a + 16), R[a + 18], R[a + 19], R[a + 26], R[a + 24])
ITENS = [_item(i) for i in range(375)]
_I = {i.nome: i for i in reversed(ITENS)}
def item(x):
    if isinstance(x, Item): return x
    return ITENS[x] if isinstance(x, int) else _I[x if x in _I else x.upper()]
# MT/MO: item 289 = TM01 ... 338 = TM50, 339 = HM01 ... 346 = HM08
MT_GOLPES = [GOLPES[u16(A_MT_GOLPES + 2 * i)] for i in range(58)]
def mt(nome):
    """'TM28' ou 'HM03' -> Golpe."""
    n = int(nome[2:]); return MT_GOLPES[(n if nome[0] == 'T' else 50 + n) - 1]
def nome_mt(i): return 'TM%02d' % (i + 1) if i < 50 else 'HM%02d' % (i - 49)
def pode_aprender_mt(e, nome):
    n = int(nome[2:]); k = (n if nome[0] == 'T' else 50 + n) - 1
    return bool(struct.unpack_from('<Q', R, A_MT_APRENDE + 8 * E(e).id)[0] >> k & 1)
def mts_de(e): return [(nome_mt(i), MT_GOLPES[i]) for i in range(58) if pode_aprender_mt(e, nome_mt(i))]

# ---------------- treinadores ----------------
PokeT = namedtuple('PokeT', 'especie nivel iv golpes item natureza hab')
Treinador = namedtuple('Treinador', 'id classe nome time itens dupla ia sexo')
CLASSES = [texto(0x23E5C8 - 0 + 13 * i, 13) for i in range(107)]
def _treinador(i):
    a = A_TREINADORES + 40 * i; fl, cl, musica = R[a], R[a + 1], R[a + 2]
    nome = texto(a + 4, 12); itens = [ITENS[u16(a + 16 + 2 * k)] for k in range(4) if u16(a + 16 + 2 * k)]
    dupla, ia, n, p = u8(a + 0x18), u32(a + 0x1C), u8(a + 0x20), u32(a + 0x24)
    base = 0x80 if dupla else 0x78 if musica & 0x80 else 0x88
    soma = 0; time = []
    for k in range(n):
        tam = 16 if fl & 1 else 8; q = p + tam * k
        iv, nv, esp = u16(q), u8(q + 2), u16(q + 4)
        it = ITENS[u16(q + 6)] if fl & 2 and u16(q + 6) else None
        if fl & 1: g = [GOLPES[u16(q + (8 if fl & 2 else 6) + 2 * j)] for j in range(4)]; g = [x for x in g if x.id]
        else: g = golpes_no_nivel(esp, nv)
        # personalidade fixa: soma dos bytes do nome do treinador + dos nomes das espécies (acumulada), como em CreateNPCTrainerParty
        j = a + 4
        while R[j] != 0xFF and j < a + 16: soma += R[j]; j += 1
        j = A_NOMES_ESP + 11 * esp
        while R[j] != 0xFF: soma += R[j]; j += 1
        pers = (base + (soma << 8)) & 0xFFFFFFFF; habs = ESPECIES[esp].habs
        time.append(PokeT(ESPECIES[esp], nv, iv * 31 // 255, tuple(g), it, pers % 25, habs[1] if habs[1] and pers & 1 else habs[0]))
    return Treinador(i, CLASSES[cl] if cl < len(CLASSES) else str(cl), nome, tuple(time), tuple(itens), bool(dupla), ia, 'F' if musica & 0x80 else 'M')
N_TREINADORES = 743
TREINADORES = [_treinador(i) for i in range(N_TREINADORES)]
def treinadores(nome): return [t for t in TREINADORES if t.nome == nome.upper()]
def _premios():
    out = {}; a = 0x24F290                                              # (classe, multiplicador) x 104, fim 0xFF
    while R[a] != 0xFF: out[R[a]] = R[a + 1]; a += 4
    return out
PREMIOS = _premios()
def premio(i): return 4 * TREINADORES[i].time[-1].nivel * PREMIOS.get(R[A_TREINADORES + 40 * i + 1], 5) * (2 if TREINADORES[i].dupla else 1)


# ---------------- selvagens ----------------
_CHANCE = {'grama': (20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1), 'agua': (60, 30, 5, 4, 1), 'pedra': (60, 30, 5, 4, 1), 'pesca': (70, 30, 60, 20, 20, 40, 40, 15, 4, 1)}
def _selvagens():
    out = {}; a = A_SELVAGENS
    while R[a] != 0xFF:
        m = (R[a], R[a + 1]); d = {}
        for k, tipo in enumerate(('grama', 'agua', 'pedra', 'pesca')):
            p = u32(a + 4 + 4 * k)
            if p:
                q = u32(p + 4)
                d[tipo] = (u8(p), [(c, ESPECIES[u16(q + 4 * j + 2)], u8(q + 4 * j), u8(q + 4 * j + 1)) for j, c in enumerate(_CHANCE[tipo])])
        out[m] = d; a += 20
    return out
SELVAGENS = _selvagens()
def selvagens(m): return SELVAGENS.get(tuple(m), {})

# ---------------- mapas ----------------
Pessoa = namedtuple('Pessoa', 'id gfx x y z mov alcance_mov treinador visao script flag')
Porta = namedtuple('Porta', 'i x y z destino porta_destino')
Gatilho = namedtuple('Gatilho', 'x y z var valor script')
Placa = namedtuple('Placa', 'x y z tipo valor')                       # tipo 7 = item escondido; valor = script ou (item, flag, qtd)
LADOS = {1: 'Down', 2: 'Up', 3: 'Left', 4: 'Right'}

class Mapa:
    def __init__(s, g, n):
        s.id = (g, n); h = s.h = u32(u32(A_MAPAS + 4 * g) + 4 * n); s.layout, ev, s.script_mapa, con = (u32(h + 4 * k) for k in range(4))
        s.musica, s.lay_id, s.secao, s.escuro, s.clima, s.tipo, s.bike, s.corre = u16(h + 16), u16(h + 18), u8(h + 20), u8(h + 21), u8(h + 22), u8(h + 23), u8(h + 24), u8(h + 25)
        s.w, s.h_ = u32(s.layout), u32(s.layout + 4); s.alt = s.h_
        _, s.grade, ts1, ts2 = (u32(s.layout + 8 + 4 * k) for k in range(4)); s.at1, s.at2 = u32(ts1 + 20), u32(ts2 + 20)
        s.nome = texto(u32(A_SECOES + 4 * (s.secao - 0x58)), 24) if s.secao >= 0x58 else '?'
        no, nw, nc, nb = (u8(ev + k) for k in range(4)) if ev else (0, 0, 0, 0); po, pw, pc, pb = (u32(ev + 4 + 4 * k) for k in range(4)) if ev else (0,) * 4
        s.pessoas = []
        for k in range(no):
            a = po + 24 * k; r = u16(a + 10)
            s.pessoas.append(Pessoa(u8(a), u8(a + 1), s16(a + 4), s16(a + 6), u8(a + 8), u8(a + 9), (r & 15, r >> 4 & 15), u16(a + 12), u16(a + 14), u32(a + 16), u16(a + 20)))
        s.portas = [Porta(k, s16(pw + 8 * k), s16(pw + 8 * k + 2), u8(pw + 8 * k + 4), (u8(pw + 8 * k + 7), u8(pw + 8 * k + 6)), u8(pw + 8 * k + 5)) for k in range(nw)]
        s.gatilhos = [Gatilho(s16(pc + 16 * k), s16(pc + 16 * k + 2), u8(pc + 16 * k + 4), u16(pc + 16 * k + 6), u16(pc + 16 * k + 8), u32(pc + 16 * k + 12)) for k in range(nc)]
        s.placas = []
        for k in range(nb):
            a = pb + 12 * k; tp, v = u8(a + 5), u32(a + 8)
            s.placas.append(Placa(s16(a), s16(a + 2), u8(a + 4), tp, (ITENS[v & 0xFFFF].nome, 0x3E8 + (v >> 16 & 0xFF), v >> 24 & 0x7F, v >> 31) if tp == 7 else v))
        s.conexoes = []
        if con:
            for k in range(u32(con)):
                a = u32(con + 4) + 12 * k; d = u8(a)
                if d in LADOS: s.conexoes.append((LADOS[d], struct.unpack_from('<i', R, (a + 4) & 0x1FFFFFF)[0], (u8(a + 8), u8(a + 9))))
    def bloco(s, x, y): return u16(s.grade + 2 * (y * s.w + x))
    def colisao(s, x, y): return s.bloco(x, y) >> 10 & 3
    def altura(s, x, y): return s.bloco(x, y) >> 12
    def comportamento(s, x, y):
        mt_ = s.bloco(x, y) & 0x3FF
        return (u32(s.at1 + 4 * mt_) if mt_ < 640 else u32(s.at2 + 4 * (mt_ - 640))) & 0x1FF
    def scripts_mapa(s):
        """[(tipo, script)] do cabeçalho: 1 ao carregar, 3 na transição, 5 ao voltar; 2/4 = tabela (var, valor, script)."""
        out = []; a = s.script_mapa
        while a and u8(a):
            t, p = u8(a), struct.unpack_from('<I', R, (a + 1) & 0x1FFFFFF)[0]
            if t in (2, 4):
                while u16(p): out.append((t, struct.unpack_from('<I', R, (p + 4) & 0x1FFFFFF)[0], u16(p), u16(p + 2))); p += 8
            else: out.append((t, p, None, None))
            a += 5
        return out

@functools.lru_cache(None)
def mapa(m): return Mapa(*m)
N_MAPAS = [5, 123, 60, 66, 4, 6, 8, 10, 6, 8, 20, 10, 8, 2, 10, 4, 2, 2, 2, 1, 1, 2, 2, 3, 2, 3, 2, 1, 1, 1, 1, 7, 5, 5, 8, 8, 5, 5, 1, 1, 1, 2, 1]
TODOS_MAPAS = [(g, n) for g in range(43) for n in range(N_MAPAS[g])]

# ---------------- scripts de evento ----------------
# formato dos argumentos: b=1 byte, h=2, w=4 (ponteiro ou número). Lista de comandos do pokefirered.
_CMD = {0x00: ('nop', ''), 0x01: ('nop1', ''), 0x02: ('end', ''), 0x03: ('return', ''), 0x04: ('call', 'w'), 0x05: ('goto', 'w'), 0x06: ('goto_if', 'bw'),
        0x07: ('call_if', 'bw'), 0x08: ('gotostd', 'b'), 0x09: ('callstd', 'b'), 0x0A: ('gotostd_if', 'bb'), 0x0B: ('callstd_if', 'bb'), 0x0C: ('returnram', ''),
        0x0D: ('endram', ''), 0x0E: ('mystery', 'b'), 0x0F: ('loadword', 'bw'), 0x10: ('loadbyte', 'bb'), 0x11: ('setptr', 'bw'), 0x12: ('loadbytefromptr', 'bw'),
        0x13: ('setptrbyte', 'bw'), 0x14: ('copylocal', 'bb'), 0x15: ('copybyte', 'ww'), 0x16: ('setvar', 'hh'), 0x17: ('addvar', 'hh'), 0x18: ('subvar', 'hh'),
        0x19: ('copyvar', 'hh'), 0x1A: ('setorcopyvar', 'hh'), 0x1B: ('cmp_ll', 'bb'), 0x1C: ('cmp_lv', 'bb'), 0x1D: ('cmp_lp', 'bw'), 0x1E: ('cmp_pl', 'wb'),
        0x1F: ('cmp_pv', 'wb'), 0x20: ('cmp_pp', 'ww'), 0x21: ('compare', 'hh'), 0x22: ('compare_vv', 'hh'), 0x23: ('callnative', 'w'), 0x24: ('gotonative', 'w'),
        0x25: ('special', 'h'), 0x26: ('specialvar', 'hh'), 0x27: ('waitstate', ''), 0x28: ('delay', 'h'), 0x29: ('setflag', 'h'), 0x2A: ('clearflag', 'h'),
        0x2B: ('checkflag', 'h'), 0x2C: ('initclock', 'hh'), 0x2D: ('dotimeevents', ''), 0x2E: ('gettime', ''), 0x2F: ('playse', 'h'), 0x30: ('waitse', ''),
        0x31: ('playfanfare', 'h'), 0x32: ('waitfanfare', ''), 0x33: ('playbgm', 'hb'), 0x34: ('savebgm', 'h'), 0x35: ('fadedefaultbgm', ''), 0x36: ('fadenewbgm', 'h'),
        0x37: ('fadeoutbgm', 'b'), 0x38: ('fadeinbgm', 'b'), 0x39: ('warp', 'bbbhh'), 0x3A: ('warpsilent', 'bbbhh'), 0x3B: ('warpdoor', 'bbbhh'), 0x3C: ('warphole', 'bb'),
        0x3D: ('warpteleport', 'bbbhh'), 0x3E: ('setwarp', 'bbbhh'), 0x3F: ('setdynamicwarp', 'bbbhh'), 0x40: ('setdivewarp', 'bbbhh'), 0x41: ('setholewarp', 'bbbhh'),
        0x42: ('getplayerxy', 'hh'), 0x43: ('getpartysize', ''), 0x44: ('additem', 'hh'), 0x45: ('removeitem', 'hh'), 0x46: ('checkitemspace', 'hh'), 0x47: ('checkitem', 'hh'),
        0x48: ('checkitemtype', 'h'), 0x49: ('addpcitem', 'hh'), 0x4A: ('checkpcitem', 'hh'), 0x4B: ('adddecoration', 'h'), 0x4C: ('removedecoration', 'h'),
        0x4D: ('checkdecor', 'h'), 0x4E: ('checkdecorspace', 'h'), 0x4F: ('applymovement', 'hw'), 0x50: ('applymovementat', 'hwbb'), 0x51: ('waitmovement', 'h'),
        0x52: ('waitmovementat', 'hbb'), 0x53: ('removeobject', 'h'), 0x54: ('removeobjectat', 'hbb'), 0x55: ('addobject', 'h'), 0x56: ('addobjectat', 'hbb'),
        0x57: ('setobjectxy', 'hhh'), 0x58: ('showobjectat', 'hbb'), 0x59: ('hideobjectat', 'hbb'), 0x5A: ('faceplayer', ''), 0x5B: ('turnobject', 'hb'),
        0x5D: ('dotrainerbattle', ''), 0x5E: ('gotopostbattle', ''), 0x5F: ('gotobeaten', ''), 0x60: ('checktrainerflag', 'h'), 0x61: ('settrainerflag', 'h'),
        0x62: ('cleartrainerflag', 'h'), 0x63: ('setobjectxyperm', 'hhh'), 0x64: ('copyobjectxytoperm', 'h'), 0x65: ('setobjectmovementtype', 'hb'), 0x66: ('waitmessage', ''),
        0x67: ('message', 'w'), 0x68: ('closemessage', ''), 0x69: ('lockall', ''), 0x6A: ('lock', ''), 0x6B: ('releaseall', ''), 0x6C: ('release', ''), 0x6D: ('waitbuttonpress', ''),
        0x6E: ('yesnobox', 'bb'), 0x6F: ('multichoice', 'bbbb'), 0x70: ('multichoicedefault', 'bbbbb'), 0x71: ('multichoicegrid', 'bbbbb'), 0x72: ('drawbox', ''),
        0x73: ('erasebox', 'bbbb'), 0x74: ('drawboxtext', 'bbbb'), 0x75: ('showmonpic', 'hbb'), 0x76: ('hidemonpic', ''), 0x77: ('showcontestpainting', 'b'),
        0x78: ('braillemessage', 'w'), 0x79: ('givemon', 'hbhwwb'), 0x7A: ('giveegg', 'h'), 0x7B: ('setmonmove', 'bbh'), 0x7C: ('checkpartymove', 'h'),
        0x7D: ('bufferspeciesname', 'bh'), 0x7E: ('bufferleadmon', 'b'), 0x7F: ('bufferpartynick', 'bh'), 0x80: ('bufferitemname', 'bh'), 0x81: ('bufferdecor', 'bh'),
        0x82: ('buffermovename', 'bh'), 0x83: ('buffernumber', 'bh'), 0x84: ('bufferstd', 'bh'), 0x85: ('bufferstring', 'bw'), 0x86: ('pokemart', 'w'), 0x87: ('pokemartdecor', 'w'),
        0x88: ('pokemartdecor2', 'w'), 0x89: ('playslotmachine', 'h'), 0x8A: ('setberrytree', 'bbb'), 0x8B: ('choosecontestmon', ''), 0x8C: ('startcontest', ''),
        0x8D: ('showcontestresults', ''), 0x8E: ('contestlink', ''), 0x8F: ('random', 'h'), 0x90: ('addmoney', 'wb'), 0x91: ('removemoney', 'wb'), 0x92: ('checkmoney', 'wb'),
        0x93: ('showmoneybox', 'bbb'), 0x94: ('hidemoneybox', ''), 0x95: ('updatemoneybox', 'bbb'), 0x96: ('getpokenews', 'h'), 0x97: ('fadescreen', 'b'), 0x98: ('fadescreenspeed', 'bb'),
        0x99: ('setflashlevel', 'h'), 0x9A: ('animateflash', 'b'), 0x9B: ('messageautoscroll', 'w'), 0x9C: ('dofieldeffect', 'h'), 0x9D: ('setfieldeffectarg', 'bh'),
        0x9E: ('waitfieldeffect', 'h'), 0x9F: ('setrespawn', 'h'), 0xA0: ('checkplayergender', ''), 0xA1: ('playmoncry', 'hh'), 0xA2: ('setmetatile', 'hhhh'), 0xA3: ('resetweather', ''),
        0xA4: ('setweather', 'h'), 0xA5: ('doweather', ''), 0xA6: ('setstepcallback', 'b'), 0xA7: ('setmaplayoutindex', 'h'), 0xA8: ('setobjectsubpriority', 'hbbb'),
        0xA9: ('resetobjectsubpriority', 'hbb'), 0xAA: ('createvobject', 'bbhhbb'), 0xAB: ('turnvobject', 'bb'), 0xAC: ('opendoor', 'hh'), 0xAD: ('closedoor', 'hh'),
        0xAE: ('waitdooranim', ''), 0xAF: ('setdooropen', 'hh'), 0xB0: ('setdoorclosed', 'hh'), 0xB1: ('addelevmenuitem', 'bhhh'), 0xB2: ('showelevmenu', ''), 0xB3: ('checkcoins', 'h'),
        0xB4: ('addcoins', 'h'), 0xB5: ('removecoins', 'h'), 0xB6: ('setwildbattle', 'hbh'), 0xB7: ('dowildbattle', ''), 0xB8: ('setvaddress', 'w'), 0xB9: ('vgoto', 'w'),
        0xBA: ('vcall', 'w'), 0xBB: ('vgoto_if', 'bw'), 0xBC: ('vcall_if', 'bw'), 0xBD: ('vmessage', 'w'), 0xBE: ('vbuffermessage', 'w'), 0xBF: ('vbufferstring', 'bw'),
        0xC0: ('showcoinsbox', 'bb'), 0xC1: ('hidecoinsbox', 'bb'), 0xC2: ('updatecoinsbox', 'bb'), 0xC3: ('incrementgamestat', 'b'), 0xC4: ('setescapewarp', 'bbbhh'),
        0xC5: ('waitmoncry', ''), 0xC6: ('bufferboxname', 'bh'), 0xC7: ('textcolor', 'b'), 0xC8: ('loadhelp', 'w'), 0xC9: ('unloadhelp', ''), 0xCA: ('signmsg', ''),
        0xCB: ('normalmsg', ''), 0xCC: ('comparestat', 'bw'), 0xCD: ('setmodernfateful', 'h'), 0xCE: ('checkmodernfateful', 'h'), 0xCF: ('trywondercard', ''),
        0xD0: ('setworldmapflag', 'h'), 0xD1: ('warpspinenter', 'bbbhh'), 0xD2: ('setmonmetlocation', 'hb'), 0xD3: ('getbraillewidth', 'w'), 0xD4: ('bufferitemplural', 'bhh')}
_TAM = {'b': 1, 'h': 2, 'w': 4}
_NTR = {0: 2, 1: 3, 2: 3, 3: 1, 4: 3, 5: 2, 6: 4, 7: 3, 8: 4, 9: 2}        # quantos ponteiros vêm depois de trainerbattle, por tipo

def bloco_script(a):
    """Instruções a partir de a até end/return/goto: [(endereço, nome, args...)]."""
    out = []; a = 0x08000000 | (a & 0x1FFFFFF)
    for _ in range(600):
        op = u8(a); ini = a; a += 1
        if op == 0x5C:
            tp, tr, lid = u8(a), u16(a + 1), u16(a + 3); a += 5; ps = []
            for _k in range(_NTR.get(tp, 2)): ps.append(struct.unpack_from('<I', R, a & 0x1FFFFFF)[0]); a += 4
            out.append((ini, 'trainerbattle', tp, tr, lid) + tuple(ps)); continue
        if op not in _CMD: out.append((ini, '??%02X' % op)); break
        nome, fmt = _CMD[op]; args = []
        for f in fmt:
            args.append(u8(a) if f == 'b' else u16(a) if f == 'h' else struct.unpack_from('<I', R, a & 0x1FFFFFF)[0]); a += _TAM[f]
        out.append((ini, nome) + tuple(args))
        if nome in ('end', 'return', 'goto', 'gotostd', 'gotonative', 'returnram', 'endram', 'gotopostbattle', 'gotobeaten'): break
    return out

@functools.lru_cache(None)
def scripts(ptr, prof=40):
    """Todos os blocos alcançáveis de um script (segue goto/call/if). Devolve tupla de instruções."""
    vis = set(); fila = [ptr]; out = []
    while fila and len(vis) < 200:
        p = fila.pop(0)
        if not ponteiro(p) or p in vis: continue
        vis.add(p); b = bloco_script(p)
        for ins in b:
            if ins[0] in vis and ins[0] != p: break
            out.append(ins)
            if ins[1] in ('goto', 'call'): fila.append(ins[2])
            elif ins[1] in ('goto_if', 'call_if'): fila.append(ins[3])
            elif ins[1] == 'trainerbattle':
                if ins[2] in (1, 2, 6, 7, 8): fila.append(ins[-1])
    return tuple(out)

def lista_loja(p):
    out = []
    while u16(p): out.append(ITENS[u16(p)]); p += 2
    return out

@functools.lru_cache(None)
def itens_dados(ptr):
    """Itens que o script entrega: [(item, qtd)] (giveitem / finditem / additem)."""
    out = []; v = {}
    for ins in scripts(ptr):
        if ins[1] in ('setorcopyvar', 'setvar') and ins[2] in (0x8000, 0x8001): v[ins[2]] = ins[3]
        elif ins[1] == 'callstd' and ins[2] in (0, 1) and 0 < v.get(0x8000, 0) < 375: out.append((ITENS[v[0x8000]], v.get(0x8001, 1)))
        elif ins[1] in ('additem',) and 0 < ins[2] < 375: out.append((ITENS[ins[2]], ins[3]))
    return list(dict.fromkeys(out))

def treinador_do_script(ptr):
    return next((ins[3] for ins in scripts(ptr) if ins[1] == 'trainerbattle'), None)

@functools.lru_cache(None)
def lojas():
    """{mapa: [(x, y do vendedor, [Item...])]} de todas as lojas."""
    out = {}
    for m in TODOS_MAPAS:
        for p in mapa(m).pessoas:
            if not ponteiro(p.script): continue
            for ins in scripts(p.script):
                if ins[1] == 'pokemart': out.setdefault(m, []).append((p.x, p.y, lista_loja(ins[2])))
    return out

GFX_ITEM, GFX_CORTE, GFX_ROCHA, GFX_PEDRA = 92, 95, 96, 97             # bola no chão, árvore de Cut, rocha de Rock Smash, pedra de Strength
@functools.lru_cache(None)
def itens_no_chao():
    """[(mapa, x, y, Item, 'chao'|'escondido', flag)] do jogo todo."""
    out = []
    for m in TODOS_MAPAS:
        M = mapa(m)
        for p in M.pessoas:
            if p.gfx == GFX_ITEM and ponteiro(p.script):
                for it, _q in itens_dados(p.script): out.append((m, p.x, p.y, it, 'chao', p.flag))
        for b in M.placas:
            if b.tipo == 7: out.append((m, b.x, b.y, item(b.valor[0]) if b.valor[0] in _I else b.valor[0], 'escondido', b.valor[1]))
    return out


# ---------------- atributos ----------------
def atributos(e, nv, iv=(15,) * 6, ev=(0,) * 6, nat=0):
    """(hp, atk, def, vel, spa, spd) pela fórmula da 3ª geração. iv/ev na mesma ordem das bases."""
    b = E(e).base; hp = (2 * b[0] + iv[0] + ev[0] // 4) * nv // 100 + nv + 10; out = [hp]
    for k in range(1, 6):
        v = (2 * b[k] + iv[k] + ev[k] // 4) * nv // 100 + 5; d = NAT[nat][k - 1]
        out.append(v * 110 // 100 if d > 0 else v * 90 // 100 if d < 0 else v)
    return tuple(out)


# ---------------- conferência ----------------
def conferir():
    ok = True
    def c(nome, v, esperado):
        nonlocal ok; certo = v == esperado; ok &= certo
        print('%s %-34s %s%s' % ('ok  ' if certo else 'ERRO', nome, v, '' if certo else '   esperado: %s' % (esperado,)))
    c('Squirtle base', E('SQUIRTLE').base, (44, 48, 65, 43, 50, 64)); c('Charizard base', E('CHARIZARD').base, (78, 84, 78, 100, 109, 85))
    c('Squirtle curva', E('SQUIRTLE').curva, 3); c('XP nível 100 média-lenta', xp_do_nivel(3, 100), 1059860); c('XP nível 100 média-rápida', xp_do_nivel(0, 100), 1000000)
    c('XP nível 100 lenta', xp_do_nivel(5, 100), 1250000); c('XP nível 16 média-lenta', xp_do_nivel(3, 16), 2535)
    c('Surf', (G('SURF').poder, G('SURF').prec, G('SURF').pp, TIPOS[G('SURF').tipo]), (95, 100, 15, 'WATER'))
    c('Earthquake', (G('EARTHQUAKE').poder, G('EARTHQUAKE').pp), (100, 10)); c('Ice Beam', (G('ICE BEAM').poder, G('ICE BEAM').tipo), (95, T['ICE']))
    c('Água x Fogo/Pedra', efetividade(T['WATER'], (T['FIRE'], T['ROCK'])), 4.0); c('Elétrico x Terra', efetividade(T['ELECTR'], (T['GROUND'], T['GROUND'])), 0)
    c('Squirtle aprende', [(n, g.nome) for n, g in aprende('SQUIRTLE')][:6], [(1, 'TACKLE'), (4, 'TAIL WHIP'), (7, 'BUBBLE'), (10, 'WITHDRAW'), (13, 'WATER GUN'), (18, 'BITE')])
    c('Evolução', [(m, n, e.nome) for m, n, e in evolui('SQUIRTLE') + evolui('WARTORTLE')], [(4, 16, 'WARTORTLE'), (4, 36, 'BLASTOISE')])
    c('TM28 / TM26 / HM03', (mt('TM28').nome, mt('TM26').nome, mt('HM03').nome), ('DIG', 'EARTHQUAKE', 'SURF'))
    c('Blastoise pode TM13, TM26, HM04', tuple(pode_aprender_mt('BLASTOISE', x) for x in ('TM13', 'TM26', 'HM04')), (True, True, True))
    c('Blastoise não pode TM24, HM02', tuple(pode_aprender_mt('BLASTOISE', x) for x in ('TM24', 'HM02')), (False, False))
    b = TREINADORES[414]; c('Brock', [(p.especie.nome, p.nivel) for p in b.time], [('GEODUDE', 12), ('ONIX', 14)])
    c('Golpes do Onix', [g.nome for g in b.time[1].golpes], ['TACKLE', 'BIND', 'ROCK TOMB'])
    c('Misty', [(p.especie.nome, p.nivel) for p in TREINADORES[415].time], [('STARYU', 18), ('STARMIE', 21)])
    c('Preços', tuple(item(n).preco for n in ('POTION', 'SUPER REPEL', 'X SPEED', 'FULL RESTORE')), (300, 500, 350, 3000))
    c('Route 1', sorted({e.nome for _, e, _, _ in selvagens((3, 19))['grama'][1]}), ['PIDGEY', 'RATTATA'])
    c('Tamanho de Pallet', (mapa((3, 0)).w, mapa((3, 0)).alt), (24, 20)); c('Nome', mapa((3, 1)).nome, 'VIRIDIAN CITY')
    c('Loja de Pewter', [i.nome for _, _, l in lojas()[(6, 3)] for i in l][:4], ['POKé BALL', 'POTION', 'ANTIDOTE', 'PARLYZ HEAL'])
    print('TUDO CERTO' if ok else 'HÁ DIFERENÇAS'); return ok

def mostrar_treinador(t):
    print('#%d %s %s ia=%d%s %s' % (t.id, t.classe, t.nome, t.ia, ' DUPLA' if t.dupla else '', [i.nome for i in t.itens]))
    for p in t.time:
        print('   %-11s Nv%-3d iv%-2d %-8s %-12s %s %s' % (p.especie.nome, p.nivel, p.iv, NATUREZAS[p.natureza], HABILIDADES[p.hab], ' / '.join(g.nome for g in p.golpes), p.item.nome if p.item else ''))

if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
    a = sys.argv[1:]
    if not a: sys.exit(0 if conferir() else 1)
    if a[0] == 'treinador':
        for t in ([TREINADORES[int(a[1])]] if a[1].isdigit() else treinadores(' '.join(a[1:]))): mostrar_treinador(t)
    elif a[0] == 'especie':
        e = E(a[1]); print(e); print([(n, g.nome) for n, g in aprende(e.id)]); print([(m, p, x.nome) for m, p, x in evolui(e)]); print([(n, g.nome) for n, g in mts_de(e)])
    elif a[0] == 'item':
        for m, x, y, i, k, f in itens_no_chao():
            if getattr(i, 'nome', i) == ' '.join(a[1:]).upper(): print(m, mapa(m).nome, (x, y), k)
        for m in TODOS_MAPAS:
            for p in mapa(m).pessoas:
                if ponteiro(p.script) and p.gfx != GFX_ITEM:
                    for i, q in itens_dados(p.script):
                        if i.nome == ' '.join(a[1:]).upper(): print(m, mapa(m).nome, (p.x, p.y), 'pessoa', p.id, 'dá', q)
    elif a[0] == 'loja':
        for m, l in lojas().items():
            for x, y, it in l: print(m, mapa(m).nome, (x, y), ', '.join('%s %d' % (i.nome, i.preco) for i in it))
    elif a[0] == 'mapa':
        M = mapa((int(a[1]), int(a[2]))); print(M.id, M.nome, M.w, M.alt, 'conexões', M.conexoes)
        for p in M.pessoas:
            t = treinador_do_script(p.script) if ponteiro(p.script) else None
            print(' pessoa', p.id, 'gfx', p.gfx, (p.x, p.y), 'visão', p.visao if p.treinador else '-', 'flag %x' % p.flag, 'TREINADOR %d %s %s' % (t, TREINADORES[t].classe, TREINADORES[t].nome) if t else '',
                  [(i.nome, q) for i, q in itens_dados(p.script)] if ponteiro(p.script) else '')
        for p in M.portas: print(' porta', p.i, (p.x, p.y), '->', p.destino, p.porta_destino, mapa(p.destino).nome if p.destino in set(TODOS_MAPAS) else '')
        for p in M.gatilhos: print(' gatilho', (p.x, p.y), 'var %x == %d' % (p.var, p.valor), hex(p.script))
        for p in M.placas: print(' placa', (p.x, p.y), p.tipo, p.valor if p.tipo == 7 else hex(p.valor))
