"""Mapas do FireRed tirados SÓ da ROM (o "detonado" do jogador): desenho, colisão, altura, comportamento, warps, conexões,
objetos, treinadores, placas, itens e metatiles que os scripts trocam (portas de cartão, barreiras de ginásio...).

Uso rápido:
    import mapas
    M = mapas.mapa((3, 1))                    # Viridian City: M.nome, M.w, M.h, M.warps, M.objetos, M.placas, M.itens...
    mapas.achar('SILPH')                      # [(mapa, nome)] pelo nome que aparece no jogo
    mapas.caminho((( 3, 0), 6, 8), ((3, 1), 20, 20))         # lista de teclas; .passos tem os detalhes e .quadros o tempo previsto
    mapas.treinadores((3, 21))                # treinadores do mapa, com os tiles que cada um enxerga
Primeira importação gera o cache na pasta de dados (mapas_*.*) (uns 20 s); depois carrega em menos de 1 s.
Coordenadas: tiles de 16x16 do próprio mapa, (0,0) no canto de cima à esquerda; mapa = (grupo, número) da ROM.
"""
import heapq, os, pickle, struct
from collections import namedtuple
import numpy as np
import config

VERSAO = 12                      # mude ao alterar o que vai para o cache
CACHE = os.path.join(config.DADOS, 'mapas_v%d_dados.pkl' % VERSAO)
CACHE_VIS = os.path.join(config.DADOS, 'mapas_v%d_visual.npz' % VERSAO)
MARGEM = 9                       # tiles de borda/mapa vizinho desenhados em volta de cada mapa (a tela alcança 7,5)

# --- endereços da ROM (FireRed USA Rev 1) ---
GRUPOS, N_GRUPOS = 0x352718, 43
LAYOUTS = 0x34EBFC               # tabela de layouts (índice = id - 1)
NOMES_SEC = 0x3F1D1C             # nomes dos lugares (mapsec - 0x58)
SPRITES, N_SPRITES = 0x39FE20, 152    # tabela de gráficos dos personagens
PALETAS_SPR = 0x3A51C8           # paletas dos personagens (ponteiro, etiqueta)
# tiles animados: (tileset, primeiro tile, quantos, primeiro quadro na ROM, quantos quadros); tiles seguidos de 32 bytes
ANIM = {0x2D4B04: [(508, 4, 0x3A7450, 5), (416, 48, 0x3A76E4, 8), (464, 18, 0x3AA6E4, 8)],
        0x2D4BAC: [(744, 8, 0x3AB904, 5)], 0x2D4F3C: [(976, 8, 0x3ABE38, 4)], 0x2D505C: [(896, 8, 0x3AC268, 4)],
        0x2D4DA4: [(880, 7, 0x3AC678, 2)], 0x2D4DBC: [(739, 4, 0x3AC840, 3)]}

# --- comportamento dos metatiles ---
GRAMA = {0x02, 0xD1}
AGUA = {0x10, 0x11, 0x12, 0x13, 0x15, 0x1A, 0x1B, 0x50, 0x51, 0x52, 0x53}
CACHOEIRA = 0x13
SALTO = {0x38: 'Right', 0x39: 'Left', 0x3A: 'Up', 0x3B: 'Down'}
SO_ANDA = {0x0A}                                                # não deixa correr
FORCADO = {0x40: 'Right', 0x41: 'Left', 0x42: 'Up', 0x43: 'Down', 0x44: 'Right', 0x45: 'Left', 0x46: 'Up', 0x47: 'Down',
           0x50: 'Right', 0x51: 'Left', 0x52: 'Up', 0x53: 'Down'}
GIRA = {0x54: 'Right', 0x55: 'Left', 0x56: 'Up', 0x57: 'Down'}
PARA_GIRO, GELO = 0x58, 0x23
PORTA = 0x69
WARP_PISAR = {0x60, 0x61, 0x66, 0x67, 0x68, 0x6A, 0x6B, 0x71}   # entra só de pisar
WARP_EMPURRAR = {0x62: 'Right', 0x63: 'Left', 0x64: 'Up', 0x65: 'Down', 0x6C: 'Right', 0x6E: 'Right', 0x6D: 'Left', 0x6F: 'Left'}
SAI_ANDANDO = {0x60, 0x69}                                      # quem chega por porta/entrada de caverna dá um passo para baixo sozinho
# lado bloqueado do próprio tile: leste, oeste, norte, sul e cantos
_BLOQ = {0x30: 'R', 0x31: 'L', 0x32: 'U', 0x33: 'D', 0x34: 'UR', 0x35: 'UL', 0x36: 'DR', 0x37: 'DL'}
DIRS = {'Up': (0, -1), 'Down': (0, 1), 'Left': (-1, 0), 'Right': (1, 0)}
OPOSTA = {'Up': 'Down', 'Down': 'Up', 'Left': 'Right', 'Right': 'Left'}
_DIR_CON = {1: 'Down', 2: 'Up', 3: 'Left', 4: 'Right'}

GFX_ITEM, GFX_ARVORE, GFX_ROCHA, GFX_PEDRA = 92, 95, 96, 97      # bola de item, árvore de Cut, rocha (Rock Smash), pedra (Strength)
FICAM = {0, 1, 7, 8, 9, 10} | set(range(13, 25)) | set(range(57, 63)) | set(range(63, 82))     # tipos de movimento que não saem do tile
_OLHA = {7: 'U', 8: 'D', 9: 'L', 10: 'R', 13: 'DU', 14: 'LR', 15: 'UL', 16: 'UR', 17: 'DL', 18: 'DR', 19: 'DUL', 20: 'DUR', 21: 'ULR', 22: 'DLR',
         25: 'UD', 26: 'UD', 27: 'LR', 28: 'LR', 3: 'UD', 4: 'UD', 5: 'LR', 6: 'LR'}
_LETRA = {'U': 'Up', 'D': 'Down', 'L': 'Left', 'R': 'Right'}

# --- tempo de cada coisa, em quadros (medido no jogo a 60 quadros/s) ---
Q_ANDAR, Q_CORRER, Q_BICI, Q_PULO = 16, 8, 6, 32
Q_WARP = {'porta': 122, 'warp': 125, 'escada': 76}                # medido: do último passo até andar do outro lado
Q_SAIR_PORTA = 43                # a mais quando se sai por uma porta (o jogador ainda dá um passo sozinho)
Q_SURF, Q_CORTE = 330, 260
CUSTO_LUTA = 700                 # tempo médio perdido numa luta selvagem (entrar, fugir, sair)
CUSTO_TREINADOR = 1800           # idem para luta de treinador evitável

Passo = namedtuple('Passo', 'tecla de para quadros tipo')        # de/para = (mapa, x, y); tipo: andar, pular, borda, porta, warp, girar, surf, cortar


class Rota(list):
    """Lista de teclas (interface combinada) com os detalhes: passos (lista de Passo) e quadros (tempo previsto)."""
    def __init__(self, passos=(), custo=0):
        super().__init__(p.tecla for p in passos); self.passos = list(passos); self.quadros = sum(p.quadros for p in passos); self.custo = custo


# ------------------------------------------------------------------ leitura da ROM (só na geração do cache)
_CH = {0x00: ' ', 0xAB: '!', 0xAC: '?', 0xAD: '.', 0xAE: '-', 0xB4: "'", 0xB8: ',', 0xBA: '/', 0x1B: 'é', 0xF0: ':'}
_CH.update({0xBB + i: chr(65 + i) for i in range(26)}); _CH.update({0xD5 + i: chr(97 + i) for i in range(26)}); _CH.update({0xA1 + i: str(i) for i in range(10)})

class _Rom:
    def __init__(self): self.b = open(config.ROM, 'rb').read()
    def u8(self, a): return self.b[a & 0x1FFFFFF]
    def u16(self, a): return struct.unpack_from('<H', self.b, a & 0x1FFFFFF)[0]
    def u32(self, a): return struct.unpack_from('<I', self.b, a & 0x1FFFFFF)[0]
    def tira(self, f, a): return struct.unpack_from('<' + f, self.b, a & 0x1FFFFFF)
    def texto(self, a):
        s = ''; a &= 0x1FFFFFF
        while self.b[a] != 0xFF and len(s) < 60: s += _CH.get(self.b[a], '?'); a += 1
        return s
    def lz(self, a):
        """LZ77 da BIOS do GBA."""
        b = self.b; a &= 0x1FFFFFF; n = b[a + 1] | b[a + 2] << 8 | b[a + 3] << 16; a += 4; o = bytearray()
        while len(o) < n:
            f = b[a]; a += 1
            for i in range(8):
                if len(o) >= n: break
                if f & (0x80 >> i):
                    c = b[a] << 8 | b[a + 1]; a += 2; d = (c & 0xFFF) + 1
                    for _ in range((c >> 12) + 3): o.append(o[-d])
                else: o.append(b[a]); a += 1
        return bytes(o[:n])


# tamanho dos argumentos de cada comando de script (para seguir os scripts e achar trocas de metatile, itens e treinadores)
_ARGS = {0x04: 4, 0x05: 4, 0x06: 5, 0x07: 5, 0x08: 1, 0x09: 1, 0x0A: 2, 0x0B: 2, 0x0E: 1, 0x0F: 5, 0x10: 2, 0x11: 5, 0x12: 5, 0x13: 5, 0x14: 2, 0x15: 8,
         0x16: 4, 0x17: 4, 0x18: 4, 0x19: 4, 0x1A: 4, 0x1B: 2, 0x1C: 2, 0x1D: 5, 0x1E: 5, 0x1F: 5, 0x20: 8, 0x21: 4, 0x22: 4, 0x23: 4, 0x24: 4, 0x25: 2,
         0x26: 4, 0x28: 2, 0x29: 2, 0x2A: 2, 0x2B: 2, 0x2C: 4, 0x2F: 2, 0x31: 2, 0x33: 3, 0x34: 2, 0x36: 2, 0x37: 1, 0x38: 1, 0x39: 7, 0x3A: 7, 0x3B: 7,
         0x3C: 2, 0x3D: 7, 0x3E: 7, 0x3F: 7, 0x40: 7, 0x41: 7, 0x42: 4, 0x44: 4, 0x45: 4, 0x46: 4, 0x47: 4, 0x48: 2, 0x49: 4, 0x4A: 4, 0x4B: 2, 0x4C: 2,
         0x4D: 2, 0x4E: 2, 0x4F: 6, 0x50: 8, 0x51: 2, 0x52: 4, 0x53: 2, 0x54: 4, 0x55: 2, 0x56: 4, 0x57: 6, 0x58: 4, 0x59: 4, 0x5B: 3, 0x60: 2, 0x61: 2,
         0x62: 2, 0x63: 6, 0x64: 2, 0x65: 3, 0x67: 4, 0x6E: 2, 0x6F: 5, 0x70: 5, 0x71: 5, 0x73: 4, 0x74: 4, 0x75: 4, 0x77: 1, 0x78: 4, 0x79: 14, 0x7A: 2,
         0x7B: 4, 0x7C: 2, 0x7D: 3, 0x7E: 1, 0x7F: 3, 0x80: 3, 0x81: 3, 0x82: 3, 0x83: 3, 0x84: 3, 0x85: 5, 0x86: 4, 0x87: 4, 0x88: 4, 0x89: 2, 0x8A: 3,
         0x8F: 2, 0x90: 5, 0x91: 5, 0x92: 5, 0x93: 3, 0x94: 2, 0x95: 3, 0x96: 2, 0x97: 1, 0x98: 2, 0x99: 2, 0x9A: 1, 0x9B: 4, 0x9C: 2, 0x9D: 3, 0x9E: 2,
         0x9F: 2, 0xA1: 4, 0xA2: 8, 0xA4: 2, 0xA6: 1, 0xA7: 2, 0xA8: 5, 0xA9: 4, 0xAA: 8, 0xAB: 2, 0xAC: 4, 0xAD: 4, 0xAF: 4, 0xB0: 4, 0xB1: 7, 0xB3: 2,
         0xB4: 2, 0xB5: 2, 0xB6: 5, 0xB8: 4, 0xB9: 4, 0xBA: 4, 0xBB: 5, 0xBC: 5, 0xBD: 4, 0xBE: 4, 0xBF: 5, 0xC0: 2, 0xC1: 2, 0xC2: 2, 0xC3: 1, 0xC4: 7,
         0xC6: 3, 0xC7: 1, 0xC8: 4, 0xCC: 5, 0xCD: 2, 0xCE: 2, 0xD0: 2, 0xD1: 7, 0xD2: 3, 0xD3: 4, 0xD4: 5}
_TB_PTR = {0: 2, 1: 3, 2: 3, 3: 1, 4: 3, 5: 2, 6: 4, 7: 3, 8: 4, 9: 2}

def _seguir(R, ini, achou, visto):
    """Segue um script (calls e gotos incluídos) e chama achou(comando, endereço dos argumentos)."""
    fila = [ini]
    while fila:
        a = fila.pop() & 0x1FFFFFF
        while a not in visto and 0x100 < a < len(R.b) - 32:
            visto.add(a); c = R.b[a]
            if c > 0xD4: break
            if c == 0x5C:
                t = R.b[a + 1]; achou(c, a + 1); n = 5 + 4 * _TB_PTR.get(t, 2)
                for k in range(_TB_PTR.get(t, 2)):                     # continue-script: um dos ponteiros é código; segue os que parecem script
                    p = R.u32(a + 6 + 4 * k)
                    if t in (1, 2, 6, 8) and k == _TB_PTR[t] - 1 and 0x08000000 < p < 0x09000000: fila.append(p)
                a += 1 + n; continue
            achou(c, a + 1)
            if c in (0x04, 0x05): fila.append(R.u32(a + 1))
            elif c in (0x06, 0x07): fila.append(R.u32(a + 2))
            if c in (0x02, 0x03, 0x05, 0x08, 0x0C, 0x0D, 0x24): break
            a += 1 + _ARGS.get(c, 0)


class Mapa:
    """Um mapa da ROM. Matrizes [y, x]: col (0 = livre), alt (altura 0-15), beh (comportamento), enc (1 terra, 2 água), mt (metatile).
    warps: {(x, y): (mapa_destino, x, y) | None}; objetos: lista de dict; placas; gatilhos; itens; variantes {(x, y): {(metatile, colisão)}}."""
    def __repr__(self): return '<Mapa %s %s %dx%d>' % (self.id, self.nome, self.w, self.h)
    def dentro(self, x, y): return 0 <= x < self.w and 0 <= y < self.h


def _gerar_dados(R):
    gs = [R.u32(GRUPOS + 4 * i) for i in range(N_GRUPOS)] + [0x08000000 + GRUPOS]
    cab = {(g, n): R.u32(gs[g] + 4 * n) for g in range(N_GRUPOS) for n in range((gs[g + 1] - gs[g]) // 4)}
    out = {}
    for mid, h in cab.items():
        M = Mapa(); M.id = mid; M.cab = h; M.layout = R.u32(h); L = M.layout
        M.w, M.h, bd, mp, M.ts1, M.ts2 = R.tira('IIIIII', L); M.bw, M.bh = R.u8(L + 24), R.u8(L + 25)
        M.layout_id = R.u16(h + 0x12); M.sec = R.u8(h + 0x14); M.escura = bool(R.u8(h + 0x15)); M.clima = R.u8(h + 0x16); M.tipo = R.u8(h + 0x17)
        M.bici = bool(R.u8(h + 0x18)); f = R.u8(h + 0x19); M.escapar = bool(f & 1); M.corre = bool(f & 2); M.mostra_nome = bool(f >> 2)
        M.andar = struct.unpack('b', bytes([R.u8(h + 0x1A)]))[0]
        nome = R.texto(R.u32(NOMES_SEC + 4 * (M.sec - 0x58))) if 0x58 <= M.sec < 0xC5 else ''
        M.lugar = nome; M.nome = nome + ('' if not M.andar else ' B%dF' % -M.andar if M.andar < 0 else ' TERRAÇO' if M.andar == 127 else ' %dF' % M.andar)
        blk = np.frombuffer(R.b, '<u2', M.w * M.h, mp & 0x1FFFFFF).reshape(M.h, M.w)
        M.borda = np.frombuffer(R.b, '<u2', M.bw * M.bh, bd & 0x1FFFFFF).reshape(M.bh, M.bw).copy()
        M.mt = (blk & 0x3FF).astype(np.int16); M.col = ((blk >> 10) & 3).astype(np.uint8); M.alt = (blk >> 12).astype(np.uint8)
        at = _atributos(R, M.ts1, M.ts2); M.beh = (at[M.mt] & 0x1FF).astype(np.uint8); M.enc = ((at[M.mt] >> 24) & 7).astype(np.uint8)
        M.conexoes = []
        c = R.u32(h + 0xC)
        if c:
            for i in range(R.u32(c)):
                d, off, g, n = R.tira('BxxxiBB', R.u32(c + 4) + 12 * i)
                if d in _DIR_CON: M.conexoes.append((_DIR_CON[d], off, (g, n)))
        ev = R.u32(h + 4); no, nw, nc, nb = R.tira('BBBB', ev); po, pw, pc, pb = R.tira('IIII', ev + 4)
        M._w = [R.tira('hhBBBB', pw + 8 * i) for i in range(nw)]
        M.objetos = []; M.placas = []; M.itens = []; M.gatilhos = []; M.variantes = {}; M.layouts_alt = []
        visto = set()
        def achou(c, a, o=None):
            if c == 0xA2:
                x, y, t, k = R.tira('HHHH', a)
                if x < M.w and y < M.h and t < 1024: M.variantes.setdefault((x, y), set()).add((t, 1 if k else 0))
            elif c == 0xA7: M.layouts_alt.append(R.u16(a))
        for i in range(no):
            b = po + 24 * i; lid, gfx, clone, x, y, el, mov, rng, tt, tr, scr, flag = R.tira('BBBxhhBBHHHIH', b)
            if clone == 0xFF: continue                                # cópia de objeto do mapa vizinho
            o = dict(id=lid, gfx=gfx, x=x, y=y, alt=el, mov=mov, rx=rng & 15, ry=(rng >> 4) & 15, treinador=None, visao=tr if tt else 0, tipo_treinador=tt, flag=flag, item=None, script=scr)
            cop = []
            def ach2(c, a):
                achou(c, a)
                if c == 0x5C and o['treinador'] is None: o['treinador'] = R.u16(a + 1)
                if c == 0x1A and R.u16(a) == 0x8000 and gfx == GFX_ITEM: cop.append(R.u16(a + 2))
            if scr: _seguir(R, scr, ach2, set())
            if cop: o['item'] = cop[0]
            M.objetos.append(o)
        for i in range(nc):
            x, y, el, var, idx, scr = R.tira('hhBxHHxxI', pc + 16 * i); M.gatilhos.append((x, y, var, idx, scr))
            if scr > 0x08000000: _seguir(R, scr, achou, visto)
        for i in range(nb):
            x, y, el, kind, v = R.tira('HHBBxxI', pb + 12 * i)
            if kind == 7: M.itens.append((x, y, v & 0xFFFF))          # item escondido
            else:
                M.placas.append((x, y, kind, v))
                if 0x08000000 < v < 0x09000000: _seguir(R, v, achou, visto)
        s = R.u32(h + 8)
        while s and R.u8(s):                                          # scripts do mapa: tipo (1) + ponteiro (4); 2 e 4 são tabelas
            t, p = R.u8(s), R.u32(s + 1) if False else struct.unpack_from('<I', R.b, (s & 0x1FFFFFF) + 1)[0]; s += 5
            if t in (2, 4):
                q = p & 0x1FFFFFF
                while R.u16(q): _seguir(R, struct.unpack_from('<I', R.b, q + 4)[0], achou, visto); q += 8
            elif 0x08000000 < p < 0x09000000: _seguir(R, p, achou, visto)
        for k in list(M.variantes):                                   # tira a variante igual ao original
            v = M.variantes[k]; v.discard((int(M.mt[k[1], k[0]]), int(bool(M.col[k[1], k[0]]))))
            if not v: del M.variantes[k]
        out[mid] = M
    for M in out.values():                                            # resolve os destinos dos warps
        M.warps = {}
        for x, y, el, wid, n, g in M._w:
            D = out.get((g, n))
            if (x, y) in M.warps: continue
            M.warps[(x, y)] = ((g, n),) + tuple(D._w[wid][:2]) if D and wid < len(D._w) else None      # None = dinâmico (elevador...)
    for M in out.values():                                            # layouts alternativos (Seafoam sem correnteza etc.)
        M.alternativas = []; del M._w
        for i in dict.fromkeys(M.layouts_alt):
            if i == M.layout_id: continue
            L = R.u32(LAYOUTS + 4 * (i - 1)); w, hh, _, mp, t1, t2 = R.tira('IIIIII', L)
            if (w, hh) == (M.w, M.h): M.alternativas.append(np.frombuffer(R.b, '<u2', w * hh, mp & 0x1FFFFFF).reshape(hh, w).copy())
    _encontros(R, out)
    return out

def _encontros(R, mapas):
    """Taxa de encontro (terra, água) por mapa: procura a tabela gWildMonHeaders (grupo, número, 4 ponteiros)."""
    for M in mapas.values(): M.taxa = 0; M.taxa_agua = 0
    b = R.b; ptr = lambda v: v == 0 or 0x08000000 < v < 0x09000000
    melhor = (0, 0)
    for a in range(0x3C0000, 0x3E0000, 4):
        n = 0
        while True:
            q = a + 20 * n; g, k, z = struct.unpack_from('<BBH', b, q); ps = struct.unpack_from('<4I', b, q + 4)
            if z or (g, k) not in mapas or not all(map(ptr, ps)) or not any(ps): break
            n += 1
        if n > melhor[0]: melhor = (n, a)
        if n > 100: break
    n, a = melhor
    for i in range(n):
        g, k = b[a + 20 * i], b[a + 20 * i + 1]; terra, agua = struct.unpack_from('<2I', b, a + 20 * i + 4); M = mapas[(g, k)]
        if terra and not M.taxa: M.taxa = R.u8(terra)
        if agua and not M.taxa_agua: M.taxa_agua = R.u8(agua)

_at = {}
def _atributos(R, t1, t2):
    if (t1, t2) not in _at:
        a = np.zeros(1024, np.uint32); a[:640] = np.frombuffer(R.b, '<u4', 640, R.u32(t1 + 20) & 0x1FFFFFF)
        if t2: a[640:] = np.frombuffer(R.b, '<u4', 384, R.u32(t2 + 20) & 0x1FFFFFF)
        _at[(t1, t2)] = a
    return _at[(t1, t2)]


# ------------------------------------------------------------------ desenho dos metatiles
def _tiles(R, ts, n):
    p = R.u32(ts + 4); cru = R.lz(p) if R.u8(ts) else R.b[p & 0x1FFFFFF:(p & 0x1FFFFFF) + 32 * n]
    cru = (cru + bytes(32 * n))[:32 * n]; a = np.frombuffer(cru, np.uint8).reshape(n, 8, 4)
    o = np.empty((n, 8, 8), np.uint8); o[:, :, 0::2] = a & 15; o[:, :, 1::2] = a >> 4
    return o

def _sombra(p):
    """Clima 'sombra' (Viridian Forest, Mansion...): cada canal escurecido como o jogo faz (tabela de gama 3)."""
    c = np.arange(32); t = ((c << 8) - 3 * ((c << 8) // 16)) >> 8
    return (t[p & 31] | t[(p >> 5) & 31] << 5 | t[(p >> 10) & 31] << 10).astype(np.uint16)

class _Desenho:
    """Desenha os metatiles de um par de tilesets. quadros=True devolve também as versões dos tiles animados."""
    def __init__(self, R, t1, t2, sombra):
        self.t = np.zeros((1024, 8, 8), np.uint8); self.t[:640] = _tiles(R, t1, 640)
        if t2: self.t[640:] = _tiles(R, t2, 384)
        pal = np.zeros((16, 16), np.uint16)
        pal[:7] = np.frombuffer(R.b, '<u2', 112, R.u32(t1 + 8) & 0x1FFFFFF).reshape(7, 16); pal[0, 0] = 0
        if t2: pal[7:13] = np.frombuffer(R.b, '<u2', 96, (R.u32(t2 + 8) & 0x1FFFFFF) + 7 * 32).reshape(6, 16)
        pal &= 0x7FFF; self.pal = _sombra(pal) if sombra else pal
        self.mt = np.zeros((1024, 8), np.uint16); self.mt[:640] = np.frombuffer(R.b, '<u2', 5120, R.u32(t1 + 12) & 0x1FFFFFF).reshape(640, 8)
        if t2: self.mt[640:] = np.frombuffer(R.b, '<u2', 3072, R.u32(t2 + 12) & 0x1FFFFFF).reshape(384, 8)
        self.camada = (_atributos(R, t1, t2) >> 29) & 3
        self.anim = [(i, n, np.stack([self._q(R, a + 32 * n * k, n) for k in range(f)])) for ts in (t1, t2) for i, n, a, f in ANIM.get(ts & 0x1FFFFFF, ())]
        self.dono = np.full(1024, -1)
        for k, (i, n, _) in enumerate(self.anim): self.dono[i:i + n] = k
    @staticmethod
    def _q(R, a, n):
        x = np.frombuffer(R.b, np.uint8, 32 * n, a).reshape(n, 8, 4); o = np.empty((n, 8, 8), np.uint8); o[:, :, 0::2] = x & 15; o[:, :, 1::2] = x >> 4; return o
    def _tile(self, e, q=0):
        """(índices de cor, transparência) de uma entrada de tilemap no quadro q da animação."""
        i = e & 1023; k = self.dono[i]
        if k >= 0: ini, n, fr = self.anim[k]; t = fr[q % len(fr), i - ini]
        else: t = self.t[i]
        if e & 0x400: t = t[:, ::-1]
        if e & 0x800: t = t[::-1]
        return self.pal[e >> 12][t], t != 0
    def celula(self, mt, c, qb=0, qt=0):
        """Pixels (8x8, cor de 15 bits) do quadrante c (0..3) do metatile."""
        eb, et = int(self.mt[mt, c]), int(self.mt[mt, 4 + c])
        fundo = self._tile(0x3014)[0] if self.camada[mt] == 0 else np.full((8, 8), self.pal[0, 0])
        b, ob = self._tile(eb, qb); t, ot = self._tile(et, qt)
        return np.where(ot, t, np.where(ob, b, fundo)).astype(np.uint16)
    def versoes(self, mt, c):
        """Todas as aparências do quadrante (1 se não anima)."""
        kb, kt = self.dono[int(self.mt[mt, c]) & 1023], self.dono[int(self.mt[mt, 4 + c]) & 1023]
        nb = len(self.anim[kb][2]) if kb >= 0 else 1; nt = len(self.anim[kt][2]) if kt >= 0 else 1
        if kb == kt and kb >= 0: return [self.celula(mt, c, q, q) for q in range(nb)]
        return [self.celula(mt, c, a, b) for a in range(nb) for b in range(nt)]


# pesos inteiros da impressão digital de uma célula 8x8: soma exata em float64 (32767 * 64 * 2^30 < 2^53)
_PESOS = np.random.default_rng(20261225).integers(1 << 20, 1 << 31, 64).astype(np.float64)

def _grade_mt(M, mapas, blocos=None):
    """Metatiles do mapa com a MARGEM em volta: borda repetida e, por cima, os mapas vizinhos (como o jogo monta)."""
    G = MARGEM; H, W = M.h + 2 * G, M.w + 2 * G
    yy, xx = np.mgrid[-G:M.h + G, -G:M.w + G]
    g = (M.borda[yy % M.bh, xx % M.bw] & 0x3FF).astype(np.int16)
    for d, off, vid in M.conexoes:
        V = mapas[vid]
        ox, oy = (off, M.h) if d == 'Down' else (off, -V.h) if d == 'Up' else (-V.w, off) if d == 'Left' else (M.w, off)
        x0, y0, x1, y1 = max(-G, ox), max(-G, oy), min(M.w + G, ox + V.w), min(M.h + G, oy + V.h)
        if x1 > x0 and y1 > y0: g[y0 + G:y1 + G, x0 + G:x1 + G] = V.mt[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    g[G:-G, G:-G] = M.mt if blocos is None else blocos & 0x3FF
    return g

def _gerar_visual(R, mapas):
    """Numera cada célula 8x8 diferente do jogo e monta a grade de células de todos os mapas."""
    pares = {}
    for M in mapas.values(): pares.setdefault((M.ts1, M.ts2, M.clima == 11), []).append(M)
    pai, imagens, porhash = [], [], {}
    def raiz(i):
        while pai[i] != i: pai[i] = pai[pai[i]]; i = pai[i]
        return i
    def numero(vs):
        """Número da célula com as aparências vs (une as que coincidem com outra já vista)."""
        ids = []; hs = [float(v.reshape(64).astype(np.float64) @ _PESOS) for v in vs]
        for h in hs:
            if h in porhash: ids.append(raiz(porhash[h]))
        if ids: i = ids[0]
        else: i = len(pai); pai.append(i); imagens.append(vs[0])
        for j in ids[1:]: pai[raiz(j)] = raiz(i)
        for h in hs: porhash[h] = i
        return i
    grades, vars_ = {}, {}
    for (t1, t2, sombra), ms in pares.items():
        D = _Desenho(R, t1, t2, sombra); tab = np.full((1024, 4), -1, np.int32)
        gs = [(M, k, _grade_mt(M, mapas, b)) for M in ms for k, b in enumerate([None] + M.alternativas)]
        usados = set(np.unique(np.concatenate([g.ravel() for _, _, g in gs])).tolist()) | {t for M in ms for v in M.variantes.values() for t, _ in v}
        for t in usados:
            for c in range(4): tab[t, c] = numero(D.versoes(t, c))
        for M, k, g in gs:
            q = np.empty((2 * g.shape[0], 2 * g.shape[1]), np.int32)
            q[0::2, 0::2] = tab[g, 0]; q[0::2, 1::2] = tab[g, 1]; q[1::2, 0::2] = tab[g, 2]; q[1::2, 1::2] = tab[g, 3]; grades[(M.id, k)] = q
        for M in ms: vars_[M.id] = {p: [(t, c, tab[t].copy()) for t, c in v] for p, v in M.variantes.items()}
    r = np.array([raiz(i) for i in range(len(pai))]); novo = np.full(len(pai), -1, np.int32); vivos = np.unique(r); novo[vivos] = np.arange(len(vivos)); final = novo[r]
    pix = np.stack([imagens[i] for i in vivos])
    hs = np.array(sorted(porhash)); hid = final[[porhash[h] for h in hs.tolist()]]
    chaves = list(grades); planas = [final[grades[k]] for k in chaves]
    M_ = np.array([k[0] + (k[1],) + p.shape for k, p in zip(chaves, planas)], np.int32)
    todas = np.concatenate([p.ravel() for p in planas]).astype(np.int32)
    ordem = np.argsort(todas, kind='stable').astype(np.int32); ini = np.searchsorted(todas[ordem], np.arange(len(vivos) + 1)).astype(np.int32)
    v2 = {mid: {p: [(t, c, final[q].astype(np.int32)) for t, c, q in v] for p, v in d.items()} for mid, d in vars_.items() if d}
    return dict(pix=pix, hs=hs, hid=hid.astype(np.int32), mapas=M_, todas=todas, ordem=ordem, ini=ini), v2


def _gerar_sprites(R):
    """Quadros de cada personagem: {gfx: [(direção, pixels (h, w) de 15 bits, máscara)]}, parado e andando (e correndo/bicicleta no jogador)."""
    pals = {}; a = PALETAS_SPR
    while 0x08000000 < R.u32(a) < 0x09000000:
        pals.setdefault(R.u16(a + 4), np.frombuffer(R.b, '<u2', 16, R.u32(a) & 0x1FFFFFF) & 0x7FFF); a += 8
    out = {}
    for g in range(N_SPRITES):
        i = R.u32(SPRITES + 4 * g); pal, tam, w, h = R.tira('2xH2xHhh', i); anims, imgs = R.u32(i + 24), R.u32(i + 28)
        tam = w * h // 2
        if pal not in pals: continue
        fr, vistos = [], set(); parado = bool(R.u8(i + 12) & 0x40)  # objeto sem animação (bola, pedra, árvore...)
        for n in range(24 if g in (0, 7) else 1 if parado else 20):                 # ordem padrão: sul, norte, oeste, leste (parado, andando, ..., correndo)
            p = R.u32(anims + 4 * n)
            if not 0x08000000 < p < 0x09000000: break
            for k in range(1 if parado else 8):
                c = R.u32(p + 4 * k); q = c & 0xFFFF
                if q >= 0xFFFD or q > 40: break
                flip = bool(c & 0x400000); im = R.u32(imgs + 8 * q)
                if not 0x08000000 < im < 0x09000000 or R.u16(imgs + 8 * q + 4) < tam: break
                ch = (im, flip, n % 4)
                if ch in vistos: continue
                vistos.add(ch); t = np.frombuffer(R.b, np.uint8, tam, im & 0x1FFFFFF).reshape(h // 8, w // 8, 8, 4)
                x = np.empty((h // 8, w // 8, 8, 8), np.uint8); x[..., 0::2] = t & 15; x[..., 1::2] = t >> 4
                x = x.transpose(0, 2, 1, 3).reshape(h, w); x = x[:, ::-1] if flip else x
                fr.append((('Down', 'Up', 'Left', 'Right')[n % 4], pals[pal][x], x != 0))
        if fr: out[g] = fr
    return out

def _carregar():
    try:
        with open(CACHE, 'rb') as f: d = pickle.load(f)
        if d['versao'] == VERSAO: return d['mapas'], d['variantes_vis'], d['sprites']
    except (OSError, KeyError, EOFError, AttributeError, pickle.UnpicklingError): pass
    R = _Rom(); ms = _gerar_dados(R); vis, vv = _gerar_visual(R, ms); os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = CACHE_VIS + '.%d.npz' % os.getpid(); np.savez(tmp, **vis); os.replace(tmp, CACHE_VIS)
    tmp = CACHE + '.%d' % os.getpid()
    with open(tmp, 'wb') as f: spr = _gerar_sprites(R); pickle.dump(dict(versao=VERSAO, mapas=ms, variantes_vis=vv, sprites=spr), f, 4)
    os.replace(tmp, CACHE)
    return ms, vv, spr

if __name__ == '__main__':                     # para o pickle guardar a classe como mapas.Mapa, e não __main__.Mapa
    import mapas as _m
    print(len(_m.MAPAS), 'mapas'); raise SystemExit

MAPAS, VARIANTES_VIS, SPR = _carregar()

def mapa(mid): return MAPAS[tuple(mid)]
def nome(mid): return '%s %s' % (MAPAS[mid].nome, mid)
def achar(txt):
    """Mapas cujo nome (como aparece no jogo, em inglês) contém txt."""
    return [(k, M.nome) for k, M in MAPAS.items() if txt.upper() in M.nome.upper()]


# ------------------------------------------------------------------ treinadores
DUROS = {GFX_ARVORE, GFX_ROCHA, GFX_PEDRA, 109}                    # nunca saem sozinhos (109 = Snorlax)
_visao = {}
def visao(mid, ob):
    """Tiles que o treinador enxerga (união das direções para onde ele pode olhar), até a primeira parede."""
    ch = (mid, ob['id'])
    if ch not in _visao:
        M = MAPAS[mid]; out = set()
        if ob['tipo_treinador'] in (1, 2, 3):
            lados = _OLHA.get(ob['mov'], 'UDLR') if ob['tipo_treinador'] == 1 else 'UDLR'
            casas = {(ob['x'], ob['y'])}
            if ob['mov'] in (3, 4, 25, 26): casas |= {(ob['x'], ob['y'] + k) for k in range(-ob['ry'], ob['ry'] + 1)}
            elif ob['mov'] in (5, 6, 27, 28): casas |= {(ob['x'] + k, ob['y']) for k in range(-ob['rx'], ob['rx'] + 1)}
            elif ob['mov'] == 2 or 29 <= ob['mov'] <= 52:             # anda solto ou em ronda: qualquer tile da área dele
                casas |= {(ob['x'] + k, ob['y'] + j) for k in range(-ob['rx'], ob['rx'] + 1) for j in range(-ob['ry'], ob['ry'] + 1)}
            for cx, cy in casas:
                if not M.dentro(cx, cy) or M.col[cy, cx] and (cx, cy) != (ob['x'], ob['y']): continue
                for l in lados:
                    dx, dy = DIRS[_LETRA[l]]
                    for k in range(1, ob['visao'] + 1):
                        x, y = cx + k * dx, cy + k * dy
                        if not M.dentro(x, y) or M.col[y, x]: break
                        out.add((x, y))
        _visao[ch] = frozenset(out)
    return _visao[ch]

def treinadores(mid):
    """[(objeto, tiles que ele enxerga)] do mapa. objeto['treinador'] = número do treinador na ROM; objeto['id'] identifica no mapa."""
    return [(o, visao(mid, o)) for o in MAPAS[mid].objetos if o['treinador'] is not None and o['tipo_treinador'] in (1, 2, 3)]


# ------------------------------------------------------------------ caminho
_IDX = {k: i for i, k in enumerate(MAPAS)}; _MID = list(MAPAS)
_L = [(M, M.w, M.h, M.col.tolist(), M.alt.tolist(), M.beh.tolist()) for M in MAPAS.values()]          # listas são mais rápidas que numpy tile a tile
_TIPOS = ('andar', 'pular', 'borda', 'porta', 'warp', 'girar', 'surf', 'cortar')
SAFARI = {(1, 63), (1, 64), (1, 65), (1, 66)}

def _vizinho_fora(i, x, y):
    """Tile fora do mapa i -> (índice, x, y) no mapa conectado, ou None."""
    M = _L[i][0]
    for d, off, vid in M.conexoes:
        if d == 'Down' and y >= M.h: a, b = x - off, y - M.h
        elif d == 'Up' and y < 0: a, b = x - off, MAPAS[vid].h + y
        elif d == 'Left' and x < 0: a, b = MAPAS[vid].w + x, y - off
        elif d == 'Right' and x >= M.w: a, b = x - M.w, y - off
        else: continue
        if MAPAS[vid].dentro(a, b): return _IDX[vid], a, b
    return None

def chegada(dest):
    """Onde o jogador fica parado depois de um warp para dest = (mapa, x, y): portas e entradas de caverna dão um passo para baixo."""
    m, x, y = dest; M = MAPAS[m]
    if M.dentro(x, y) and int(M.beh[y, x]) in SAI_ANDANDO and M.dentro(x, y + 1) and M.col[y + 1, x] == 0: return m, x, y + 1
    return m, x, y

MUDA = {}                                                          # {(índice do mapa, x, y): colisão} de portas e barreiras vistas diferentes da ROM
def mudar(mid, x, y, col):
    """Registra que o tile mudou (porta de cartão aberta, barreira...). Vale para todas as rotas seguintes. True se é novidade."""
    i = _IDX[mid]; ch = (i, x, y); col = int(bool(col))
    if MUDA.get(ch, int(bool(MAPAS[mid].col[y, x]))) == col and (ch in MUDA or not _variavel(mid, x, y)): return False
    MUDA[ch] = col
    for G in _grafos.values(): G.v = {n: v for n, v in G.v.items() if n >> 20 != i}
    return True

def _variavel(mid, x, y):
    """O tile tem uma versão com a outra colisão nos scripts do jogo."""
    v = MAPAS[mid].variantes.get((x, y)); return bool(v) and any(int(bool(MAPAS[mid].col[y, x])) != c for _, c in v)

class _Grafo:
    """Vizinhos de cada nó, calculados na hora e guardados. Nó = índice do mapa << 20 | tile << 4 | altura do jogador."""
    def __init__(s, correr, surf, cortar, bici=False): s.correr, s.surf, s.cortar, s.bici = correr, surf, cortar, bici; s.v = {}
    def no(s, i, x, y, z): return i << 20 | (y * _L[i][1] + x) << 4 | z
    def pos(s, n): i = n >> 20; t = (n >> 4) & 0xFFFF; w = _L[i][1]; return i, t % w, t // w
    def passo(s, i, b): return Q_BICI if s.bici and _L[i][0].bici else Q_CORRER if s.correr and _L[i][0].corre and b not in SO_ANDA else Q_ANDAR
    def entrar(s, i, x, y, z, d):
        """Pisar no tile (já dentro do mapa i) vindo na direção d: (custo, altura nova) ou None."""
        M, w, h, col, alt, beh = _L[i]; b = beh[y][x]; c = MUDA.get((i, x, y), col[y][x])
        if c or OPOSTA[d][0] in _BLOQ.get(b, ''): return None
        e = alt[y][x]
        if z and e and e != 15 and e != z: return None
        if b in AGUA and not (s.surf and b != CACHOEIRA): return None
        return s.passo(i, b), (z if e == 15 else e)
    def viz(s, n):
        r = s.v.get(n)
        if r is None: r = s.v[n] = s._calc(n)
        return r
    def _calc(s, n):
        i, x, y = s.pos(n); z = n & 15; M, w, h, col, alt, beh = _L[i]; b0 = beh[y][x]; out = []; aqui = M.warps.get((x, y))
        for d, (dx, dy) in DIRS.items():
            if aqui and WARP_EMPURRAR.get(b0) == d: out.append(s._warp(aqui, d, 'escada' if b0 >= 0x6C else 'warp')); continue
            j, a, b = i, x + dx, y + dy; tipo = 'andar'
            if not (0 <= a < w and 0 <= b < h):
                q = _vizinho_fora(i, a, b)
                if q is None: continue
                j, a, b = q; tipo = 'borda'
            N, w2, h2, col2, alt2, beh2 = _L[j]; bb = beh2[b][a]; wp = N.warps.get((a, b))
            if bb == PORTA and d == 'Up' and wp: out.append(s._warp(wp, d, 'porta')); continue
            if d[0] in _BLOQ.get(b0, ''): continue
            if SALTO.get(bb) == d:
                a2, b2 = a + dx, b + dy; k = j
                if not N.dentro(a2, b2):
                    q = _vizinho_fora(j, a2, b2)
                    if q is None: continue
                    k, a2, b2 = q
                P = _L[k]
                if P[3][b2][a2] == 0 and P[5][b2][a2] not in AGUA: out.append((s.no(k, a2, b2, P[4][b2][a2] if P[4][b2][a2] != 15 else z), Q_PULO, d, 1))
                continue
            if bb in AGUA and b0 not in AGUA:
                if s.surf and bb != CACHOEIRA and alt[y][x] == 3 and col2[b][a] == 0: out.append((s.no(j, a, b, alt2[b][a]), Q_SURF, d, 6))
                continue
            if b0 in AGUA and bb not in AGUA:                       # desce do Surf: a margem tem altura 3
                if alt2[b][a] == 3 and col2[b][a] == 0: out.append((s.no(j, a, b, 3), Q_PULO, d, 0))
                continue
            r = s.entrar(j, a, b, z, d)
            if r is None: continue
            q, z2 = r
            if wp and bb in WARP_PISAR: t = s._warp(wp, d, 'warp'); out.append((t[0], t[1] + q, d, t[3])); continue
            if wp is None and (a, b) in N.warps and bb in WARP_PISAR: continue              # destino dinâmico (elevador): não atravessa
            if bb in GIRA or bb == GELO or bb in FORCADO: out.append(s._levado(j, a, b, z2, d, q)); continue
            out.append((s.no(j, a, b, z2), q, d, 2 if tipo == 'borda' else 0))
        return tuple(out)
    def _warp(s, dest, d, tipo):
        m, x, y = chegada(dest); i = _IDX[m]; e = _L[i][4][y][x]
        return s.no(i, x, y, e if e != 15 else 0), Q_WARP[tipo] + (Q_SAIR_PORTA if (m, x, y) != dest else 0), d, _TIPOS.index('porta' if tipo == 'porta' else 'warp')
    def _levado(s, i, x, y, z, d, q):
        """Pisou em tile que carrega o jogador (giro da Rocket Hideout, gelo, correnteza): simula até parar."""
        M, w, h, col, alt, beh = _L[i]; tot = q; girando = False; d1 = d
        for _ in range(200):
            b = beh[y][x]
            if b in GIRA: d = GIRA[b]; girando = True
            elif b in FORCADO: d = FORCADO[b]
            elif b == GELO: pass
            elif b == PARA_GIRO or not girando: break
            a, c = x + DIRS[d][0], y + DIRS[d][1]
            if not (0 <= a < w and 0 <= c < h): break
            r = s.entrar(i, a, c, z, d)
            if r is None: break
            x, y, z = a, c, r[1]; tot += 8
        return s.no(i, x, y, z), tot, d1, 5

_grafos = {}
def _tiles_destino(destino):
    if isinstance(destino, (list, set, frozenset)): return [t for d in destino for t in _tiles_destino(d)]
    d = tuple(destino)
    if len(d) == 1: d = d[0]
    if len(d) == 2 and isinstance(d[0], int): return [d]              # mapa inteiro
    if len(d) == 4: d = (d[:2],) + d[2:]                              # (g, n, x, y), como na rota
    return [(tuple(d[0]), int(d[1]), int(d[2]))]

# portarias em que o guarda manda voltar enquanto não se tem a Bicicleta ('bici') ou o chá ('cha')
GUARDAS = {'bici': frozenset((m, g[0], g[1]) for m in ((25, 1), (26, 0)) for g in MAPAS[m].gatilhos if g[2] == 0x4001),
           'cha': frozenset((m, g[0], g[1]) for m in ((17, 1), (18, 0), (19, 0), (20, 0)) for g in MAPAS[m].gatilhos if g[2] == 0x4062)}

def _querer(origem, destino, desvio, op):
    """Rota que passa na vista do treinador ainda não vencido que menos desvia do caminho (no máximo `desvio` quadros a mais)."""
    op = dict(op, lutas='indiferente'); base = caminho(origem, destino, **op)
    if base is None: return None
    melhor = None; m0 = tuple(origem)[0]
    for mid in dict.fromkeys([m0] + [p.para[0] for p in base.passos]):
        for o, v in treinadores(mid):
            if (mid, o['id']) in op['vencidos'] or (mid, o['id']) in op['ausentes']: continue
            t = [(mid, x, y) for x, y in v]
            if not t: continue
            if any(p.para in t for p in base.passos): return base        # já vai encontrar um
            a = caminho(origem, t, **op)
            if a is None or melhor and a.custo > melhor[0] + base.custo or not a.passos: continue
            b = caminho(a.passos[-1].para, destino, **op)
            if b is None: continue
            extra = a.custo + b.custo - base.custo
            if extra <= desvio and (melhor is None or extra < melhor[0]): melhor = (extra, Rota(a.passos + b.passos, a.custo + b.custo))
        if melhor: break                                                 # o mapa mais próximo primeiro
    return melhor[1] if melhor else base

def caminho(origem, destino, ocupados=(), evitar=(), correr=True, surf=False, cortar=False, lutas='evitar', vencidos=(), repel=False,
            ausentes=(), presentes=(), barrados=(), passes=(), desvio=900, bici=False, max_nos=400000):
    """Rota mais rápida de origem (Lugar ou (mapa, x, y)) até destino = (mapa, x, y), um mapa inteiro (grupo, número) ou lista deles.
    Atravessa portas, escadas, bordas, degraus e giros. Devolve Rota (lista de teclas; .passos e .quadros) ou None.
      ocupados: tiles tapados agora, (x, y) no mapa da origem ou (mapa, x, y)       evitar: mapas (g, n) ou tiles (mapa, x, y) proibidos
      correr: tem os tênis      bici: vai de bicicleta onde o mapa deixa      surf / cortar: pode usar a água / cortar árvores     repel: sem custo de encontro selvagem
      lutas: 'evitar' (custo ao entrar na visão de treinador), 'indiferente' ou 'querer' (procura; desvia até `desvio` quadros)       vencidos: {(mapa, id do objeto)} que já lutaram
      ausentes / presentes: {(mapa, id)} de objetos vistos fora / no lugar           barrados: {((mapa, x, y), tecla)} passos que o jogo não deixou
      passes: 'bici' e/ou 'cha', para poder cruzar as portarias da Cycling Road e de Saffron
    Portas e barreiras que mudam: ver mudar()."""
    if lutas == 'querer':
        return _querer(origem, destino, desvio, dict(ocupados=ocupados, evitar=evitar, correr=correr, surf=surf, cortar=cortar, vencidos=vencidos, repel=repel,
                                                     ausentes=ausentes, presentes=presentes, barrados=barrados, passes=passes, bici=bici, max_nos=max_nos))
    m0, x0, y0 = tuple(origem)[:3]; m0 = tuple(m0); alvo_t, alvo_m = set(), set()
    for d in _tiles_destino(destino):
        if len(d) == 2: alvo_m.add(_IDX[d])
        else: alvo_t.add(_IDX[d[0]] << 16 | (d[2] * MAPAS[d[0]].w + d[1]))
    ch = (correr, surf, cortar, bici)
    G = _grafos.setdefault(ch, _Grafo(*ch)); barr = {(_IDX[t[0]] << 16 | (t[2] * MAPAS[t[0]].w + t[1]), d) for t, d in barrados}
    bloq = set(); proib = set()
    for o in ocupados: m, x, y = (m0,) + tuple(o) if len(o) == 2 else o; bloq.add(_IDX[m] << 16 | (y * MAPAS[m].w + x))
    for o in evitar:
        if len(o) == 2: proib.add(_IDX[tuple(o)])
        else: bloq.add(_IDX[o[0]] << 16 | (o[2] * MAPAS[o[0]].w + o[1]))
    for k, L in GUARDAS.items():
        if k not in passes: bloq |= {_IDX[m] << 16 | (y * MAPAS[m].w + x) for m, x, y in L}
    livres = alvo_m | {t >> 16 for t in alvo_t} | {_IDX[m0]}
    if not livres & {_IDX[m] for m in SAFARI}: proib |= {_IDX[m] for m in SAFARI}         # entrar na Safari custa dinheiro: só de propósito
    pena, olhos, prontos = {}, {}, set()
    def preparar(i):
        """Custos extras dos tiles do mapa i: encontros, treinadores e objetos parados."""
        prontos.add(i); M = _L[i][0]; mid = M.id; base = i << 16; w = M.w
        for nome_, tx in ((1, M.taxa), (2, M.taxa_agua)):
            if tx and not repel:
                k = CUSTO_LUTA * tx * 16 / 2880
                for t in np.nonzero((M.enc == nome_).ravel())[0].tolist(): pena[base | t] = k
        for (a, b) in M.variantes:                                      # porta/barreira ainda não vista: pode estar fechada
            if (i, a, b) not in MUDA and M.col[b, a] == 0 and _variavel(mid, a, b): pena[base | (b * w + a)] = pena.get(base | (b * w + a), 0) + 200
        for g in M.gatilhos:                                            # evento ao pisar: não sei se já passou; os de variável temporária valem sempre
            t = base | (g[1] * w + g[0]); pena[t] = max(pena.get(t, 0), (300 if g[2] < 0x4010 else 40) if g[3] == 0 else 20)
        for o in M.objetos:
            t = base | (o['y'] * w + o['x']); k = (mid, o['id'])
            if not M.dentro(o['x'], o['y']) or k in ausentes: continue
            if o['gfx'] == GFX_ARVORE and cortar: pena[t] = pena.get(t, 0) + Q_CORTE
            elif o['gfx'] in DUROS or k in presentes or (o['mov'] in FICAM and not o['flag']): bloq.add(t)
            elif o['mov'] in FICAM: pena[t] = pena.get(t, 0) + 240                         # pode não estar lá (item já pego, evento passado)
            if lutas == 'evitar' and o['treinador'] is not None and k not in vencidos:
                for a, b in visao(mid, o): olhos.setdefault(base | (b * w + a), set()).add(k)
    i0 = _IDX[m0]; z0 = int(MAPAS[m0].alt[y0, x0]) if MAPAS[m0].dentro(x0, y0) else 0
    ini = G.no(i0, x0, y0, 0 if z0 == 15 else z0); dist = {ini: 0}; ant = {ini: None}; fila = [(0, ini)]; fim = None; feitos = 0
    inf = float('inf'); preparar(i0)
    while fila:
        c, n = heapq.heappop(fila)
        if c > dist[n]: continue
        t = n >> 4
        if t in alvo_t or (t >> 16) in alvo_m: fim = n; break
        feitos += 1
        if feitos > max_nos: break
        a0 = ant[n]; veio = a0[1] if a0 else None; meus = olhos.get(t)
        for j, q, d, tp in G.viz(n):
            u = j >> 4
            if u in bloq or barr and (t, d) in barr: continue
            i = u >> 16
            if i not in prontos:
                if i in proib: continue
                preparar(i)
                if u in bloq: continue
            k = c + q + pena.get(u, 0)
            if olhos and u in olhos:
                novos = olhos[u] - meus if meus else olhos[u]
                if novos: k += CUSTO_TREINADOR * len(novos)
            v = dist.get(j, inf)
            if k < v or k == v and d == veio and ant[j] and ant[j][1] != d: dist[j] = k; ant[j] = (n, d, q, tp); heapq.heappush(fila, (k, j))
    if fim is None: return None
    ps = []; n = fim
    def P(n): i, x, y = G.pos(n); return _MID[i], x, y
    while ant[n]:
        a, d, q, tp = ant[n]; para = P(n); tipo = _TIPOS[tp]
        if cortar and any(o['gfx'] == GFX_ARVORE and (o['x'], o['y']) == para[1:] and (para[0], o['id']) not in ausentes for o in MAPAS[para[0]].objetos): tipo = 'cortar'; q += Q_CORTE
        ps.append(Passo(d, P(a), para, q, tipo)); n = a
    r = Rota(ps[::-1], dist[fim]); r.nos = feitos; return r

def ao_lado(mid, x, y):
    """Tiles de onde se fala com quem está em (x, y): [((mapa, x, y), direção para virar)], inclusive do outro lado de um balcão.
    Placa que só responde de um lado (estátua, máquina) devolve só esse lado."""
    M = MAPAS[mid]; out = []; so = next(({1: 'Up', 2: 'Down', 3: 'Right', 4: 'Left'}[p[2]] for p in M.placas if p[:2] == (x, y) and 1 <= p[2] <= 4), None)
    for d, (dx, dy) in DIRS.items():
        if so and d != so: continue
        a, b = x - dx, y - dy
        if M.dentro(a, b) and int(M.beh[b, a]) == 0x80: a, b = a - dx, b - dy                # balcão: um tile a mais
        if M.dentro(a, b) and M.col[b, a] == 0: out.append(((mid, a, b), d))
    return out
