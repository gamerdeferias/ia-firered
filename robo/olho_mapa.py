"""Onde estou? Só pela imagem: casa a tela com o mapa desenhado a partir da ROM (mapas.py).

Como funciona: a tela é cortada em células de 8x8; cada célula conhecida do jogo tem um número (impressão digital exata dos 64 pixels,
com todos os quadros da água/flores valendo o mesmo número). Achar o lugar vira comparar uma grade de ~550 números com a grade do mapa.
O jogador fica sempre no centro (tile em x 112-127, y 72-87); no meio do passo a grade aparece deslocada alguns pixels, e isso também sai.

    onde(tela, dica=None) -> Lugar | None      None = não é o mapa, ou há empate (aí candidatos() diz entre quais)
    olhar(tela, dica=None) -> Olhar            tudo: lugar, empates, fração do passo, caixa de texto, nota
    gente(tela, lugar) -> [(x, y)]             tiles ocupados por personagens/objetos agora
Nunca chuta: se dois lugares do jogo mostram a mesma imagem e a dica não decide, devolve None e a lista de empates.
"""
import struct
from collections import namedtuple
import cv2
import numpy as np
import mapas
from mapas import DIRS, MARGEM

Lugar = namedtuple('Lugar', 'mapa x y virado')
CX, CY = 112, 72                      # canto do tile do jogador na tela

with np.load(mapas.CACHE_VIS) as _z: _v = {k: _z[k] for k in _z.files}
PIX, _HS, _HID, _MAPAS, _TODAS, _ORDEM, _INI = (_v[k] for k in ('pix', 'hs', 'hid', 'mapas', 'todas', 'ordem', 'ini'))
_CONT = np.diff(_INI)
_LISO = (PIX.reshape(len(PIX), 64) == PIX[:, :1, 0]).all(1)       # célula de uma cor só: pouca informação
_BASE = np.concatenate([[0], np.cumsum(_MAPAS[:, 3].astype(np.int64) * _MAPAS[:, 4])])
GRADES = {}                                                       # (mapa, variante de layout) -> grade de células com margem
for _i, (_g, _n, _k, _h, _w) in enumerate(_MAPAS.tolist()): GRADES[((_g, _n), _k)] = _TODAS[_BASE[_i]:_BASE[_i + 1]].reshape(_h, _w)
_CHAVES = [((g, n), k) for g, n, k, _, _ in _MAPAS.tolist()]
PRETO = int(_HID[np.searchsorted(_HS, 0.0)]) if _HS[0] == 0 else -9


class Olhar:
    """Resultado completo. lugar (ou None), empates (lista de Lugar quando há mais de um possível), desvio (dx, dy em pixels já andados
    do tile anterior para o atual, 0 parado), falta (pixels que faltam para completar o passo; None = não dá para saber), texto (caixa embaixo), nota (0 a 1), motivo."""
    __slots__ = ('lugar', 'empates', 'desvio', 'falta', 'texto', 'nota', 'motivo', 'cam', 'variante', 'acertos', 'conflitos', 'escuro', 'ids', 'orig')
    def __init__(s): s.lugar = None; s.empates = []; s.desvio = (0, 0); s.falta = 0; s.texto = False; s.nota = 0.0; s.motivo = ''; s.cam = None; s.variante = 0; s.acertos = s.conflitos = 0; s.escuro = False; s.ids = None; s.orig = (0, 0)
    def __repr__(s): return 'Olhar(%s empates=%d desvio=%s texto=%s nota=%.2f %s)' % (s.lugar, len(s.empates), s.desvio, s.texto, s.nota, s.motivo)


def codigo(tela):
    """Imagem RGB -> cor de 15 bits do GBA."""
    t = (tela >> 3).astype(np.uint16); return t[:, :, 0] | t[:, :, 1] << 5 | t[:, :, 2] << 10

def celulas(cod, ox=0, oy=0):
    """Números das células 8x8 inteiras a partir do pixel (ox, oy); -1 = desenho que não existe em nenhum mapa."""
    ny, nx = (160 - oy) // 8, (240 - ox) // 8
    b = cod[oy:oy + 8 * ny, ox:ox + 8 * nx].reshape(ny, 8, nx, 8).transpose(0, 2, 1, 3).reshape(-1, 64)
    h = b.astype(np.float64) @ mapas._PESOS; i = np.searchsorted(_HS, h); i[i == len(_HS)] = 0
    return np.where(_HS[i] == h, _HID[i], -1).reshape(ny, nx)

def caixa_texto(cod):
    """Caixa de mensagem ou de placa aberta embaixo: reconhece a moldura (linhas y 116 e 155 inteiras na cor dela)."""
    a, b = cod[116, 20:220], cod[155, 20:220]; return bool(((a == 0x7354).all() and (b == 0x7354).all()) or ((a == 0x6F39).all() and (b == 0x6F39).all()))


# ------------------------------------------------------------------ jogador: para onde está virado
def _quadros_jogador():
    gr = {}
    for g in (0, 7, 1, 8, 2, 9):                                   # Red e Leaf: a pé, bicicleta, Surf (a sombra do clima não escurece personagens)
        for d, p, m in mapas.SPR[g]: gr.setdefault((p.shape[1], g in (2, 9)), []).append((d, p, m))
    return [(w, agua, np.stack([x[1] for x in v]), np.stack([x[2] for x in v]), [x[0] for x in v], np.array([x[2].sum() for x in v])) for (w, agua), v in gr.items()]
_JOG = _quadros_jogador()

def jogador(cod):
    """(direção, jeito, nota) do boneco no centro da tela; jeito: 'pe', 'bici' ou 'surf'. Direção None se não reconheceu (nota < 0,5)."""
    melhor = (0.0, None, None)
    for w, agua, P, K, ds, tot in _JOG:
        if agua and melhor[0] > 0.75: break
        x = 120 - w // 2
        for dy in ((0, 1, 2, 3, -1, -2, -3, -4) if agua else (0,)):   # no Surf o boneco balança com a onda
            r = cod[56 + dy:88 + dy, x:x + w]; n = ((r == P) & K).sum((1, 2)) / tot; i = int(n.argmax())
            if n[i] > melhor[0] + 1e-9: melhor = (float(n[i]), ds[i], 'surf' if agua else 'bici' if w == 32 else 'pe')
    return (melhor[1], melhor[2], melhor[0]) if melhor[0] >= 0.5 else (None, None, melhor[0])


# ------------------------------------------------------------------ casar a tela com o mapa
def _janela(G, cy, cx, ny, nx):
    """Recorte da grade; None se sair dela."""
    if cy < 0 or cx < 0 or cy + ny > G.shape[0] or cx + nx > G.shape[1]: return None
    return G[cy:cy + ny, cx:cx + nx]

_TROCA = {}
def _trocaveis(mid, k):
    """Células dos tiles que os scripts trocam (portas, barreiras): lá a tela pode ser diferente do mapa sem ser outro lugar. None se não há."""
    if (mid, k) not in _TROCA:
        G = GRADES[(mid, k)]; T = np.zeros(G.shape, bool)
        for x, y in mapas.MAPAS[mid].variantes: T[2 * (y + MARGEM):2 * (y + MARGEM) + 2, 2 * (x + MARGEM):2 * (x + MARGEM) + 2] = True
        _TROCA[(mid, k)] = T if T.any() else None
    return _TROCA[(mid, k)]

def _nota(S, W, val, T=None):
    """(células iguais, células que contradizem, fração das células COM DESENHO do mapa que bateram). As de cor única (preto em volta das
    salas, branco) não provam nada sozinhas: numa tela preta todas elas "bateriam". T = células trocáveis: iguais contam, diferentes não."""
    ig = (S == W) & val
    if T is not None: val = val & (ig | ~T)
    dif = val & ~ig & (S >= 0) & ~_LISO[np.maximum(S, 0)]; inf = val & ~_LISO[W]; n = int(inf.sum())
    return int(ig.sum()), int(dif.sum()), float((ig & inf).sum() / n) if n >= 10 else 0.0

def _para_tile(cx, cy, ox, oy):
    """Canto da câmera (células da grade com margem, deslocamento em pixels) -> (tile x, y, resto x, resto y) do jogador."""
    px = 8 * cx - ox + CX - 16 * MARGEM; py = 8 * cy - oy + CY - 16 * MARGEM
    return px >> 4, py >> 4, px & 15, py & 15

def _mascara(ny, nx, ox, oy, texto):
    """Células que contam: fora o boneco do jogador (x 104-135, y 56-87), o letreiro do nome do lugar não é excluído (vira desconhecido)."""
    v = np.ones((ny, nx), bool); v[(56 - oy) // 8:(88 - oy + 7) // 8, (104 - ox) // 8:(136 - ox + 7) // 8] = False
    if texto: v[(112 - oy) // 8:] = False
    return v

class _Cand:
    __slots__ = ('mapa', 'k', 'x', 'y', 'rx', 'ry', 'ig', 'dif', 'fr', 'cx', 'cy', 'ox', 'oy')
    def __init__(s, mapa, k, cx, cy, ox, oy, ig, dif, fr):
        s.mapa, s.k, s.cx, s.cy, s.ox, s.oy, s.ig, s.dif, s.fr = mapa, k, cx, cy, ox, oy, ig, dif, fr; s.x, s.y, s.rx, s.ry = _para_tile(cx, cy, ox, oy)
    @property
    def valor(s): return s.ig - 2 * s.dif

def _perto(S, val, ox, oy, mid, x, y, raio):
    """Candidatos em volta do tile (x, y) do mapa mid, até raio tiles (inclui meio de passo). Só devolve os melhores."""
    out = []
    ny, nx = S.shape
    for k in range(1 + len(mapas.MAPAS[mid].alternativas)):
        G = GRADES[(mid, k)]
        c0 = 2 * (x + MARGEM) - 14; l0 = 2 * (y + MARGEM) - 9; r = 2 * raio
        ca, cb = max(0, c0 - r), min(G.shape[1] - nx, c0 + r + 1); la, lb = max(0, l0 - r), min(G.shape[0] - ny, l0 + r + 1)
        if ca > cb or la > lb: continue
        T = _trocaveis(mid, k); W = np.lib.stride_tricks.sliding_window_view(G[la:lb + ny, ca:cb + nx], (ny, nx)); ig = ((W == S) & val).sum((2, 3)); m = ig.max()
        for cy, cx in zip(*np.nonzero(ig >= max(m - 12, 8))):
            c = _Cand(mid, k, int(cx) + ca, int(cy) + la, ox, oy, *_nota(S, W[cy, cx], val, None if T is None else T[cy + la:cy + la + ny, cx + ca:cx + ca + nx]))
            if _vale(c): out.append(c)
    return out

def _vale(c):
    """O jogador anda em um eixo só e fica dentro do mapa."""
    if c.rx and c.ry: return False
    M = mapas.MAPAS[c.mapa]
    return -1 <= c.x <= M.w and -1 <= c.y <= M.h and any(M.dentro(a, b) for a, b in ((c.x, c.y), (c.x + (c.rx > 0), c.y + (c.ry > 0))))

def _longe(S, val, ox, oy, maxc=80):
    """Busca no jogo inteiro: as células mais raras da tela votam em (mapa, posição da câmera)."""
    ny, nx = S.shape; L, C = np.nonzero(val & (S >= 0)); ids = S[L, C]; n = _CONT[ids]; o = np.argsort(n, kind='stable')
    chaves = []; tot = 0; vistos = {}
    for j in o.tolist():
        i = int(ids[j])
        if vistos.get(i, 0) >= 3: continue
        vistos[i] = vistos.get(i, 0) + 1; tot += int(n[j])
        if len(chaves) >= 6 and tot > 60000 or len(chaves) >= 28: break
        p = _ORDEM[_INI[i]:_INI[i + 1]].astype(np.int64); m = np.searchsorted(_BASE, p, 'right') - 1
        q = p - _BASE[m]; w = _MAPAS[m, 4]; cy, cx = q // w - L[j], q % w - C[j]; ok = (cy >= 0) & (cx >= 0) & (cy + ny <= _MAPAS[m, 3]) & (cx + nx <= w)
        chaves.append((m[ok] << 32) | (cy[ok] << 16) | cx[ok])
    if not chaves: return []
    u, c = np.unique(np.concatenate(chaves), return_counts=True); bons = np.argsort(-c, kind='stable')[:maxc]; bons = bons[c[bons] >= max(2, 0.4 * c.max())]
    out = []
    for z in u[bons].tolist():
        mid, k = _CHAVES[z >> 32]; cy, cx = (z >> 16) & 0xFFFF, z & 0xFFFF
        T = _trocaveis(mid, k)
        x = _Cand(mid, k, cx, cy, ox, oy, *_nota(S, GRADES[(mid, k)][cy:cy + ny, cx:cx + nx], val, None if T is None else T[cy:cy + ny, cx:cx + nx]))
        if _vale(x): out.append(x)
    return out

def _vizinhanca(dica):
    """Pontos do jogo colados na dica por porta, escada ou borda: [(mapa, x, y, raio)]."""
    M = mapas.MAPAS[dica.mapa]; out = []; vistos = set()
    for (wx, wy), dest in M.warps.items():
        if dest and abs(wx - dica.x) + abs(wy - dica.y) <= 5 and dest[0] in mapas.MAPAS and dest not in vistos: vistos.add(dest); out.append((dest[0], dest[1], dest[2], 3))
    for d, off, vid in M.conexoes:
        V = mapas.MAPAS[vid]
        if d == 'Down' and M.h - dica.y <= 5: out.append((vid, dica.x - off, dica.y - M.h, 6))
        if d == 'Up' and dica.y <= 5: out.append((vid, dica.x - off, V.h + dica.y, 6))
        if d == 'Left' and dica.x <= 5: out.append((vid, V.w + dica.x, dica.y - off, 6))
        if d == 'Right' and M.w - dica.x <= 5: out.append((vid, dica.x - M.w, dica.y - off, 6))
    return out

_ALINH = [(0, 0)] + [(o, 0) for o in range(1, 8)] + [(0, o) for o in range(1, 8)]
def _melhores_alinhamentos(cod, texto, n=2):
    """Deslocamentos (0-7 pixels num eixo) em que mais células da tela são conhecidas."""
    r = []
    for ox, oy in _ALINH:
        S = celulas(cod, ox, oy); v = _mascara(*S.shape, ox, oy, texto); b = v & (S >= 0) & ~_LISO[np.maximum(S, 0)]; r.append((b.sum() / v.sum(), ox, oy, S, v))
    r.sort(key=lambda t: -t[0]); return r[:n]

MIN_NOTA = 0.5                                                     # fração das células com desenho que precisa bater (acertos reais: 0,61 ou mais)
BOA = 0.75                                                         # acima disto (e quase sem contradição) a busca perto da dica basta
EMPATE = 3                                                         # diferença (em células) abaixo da qual dois lugares contam como iguais

def _normal(mid, x, y):
    """Tile fora do mapa -> tile do mapa vizinho (None se não houver)."""
    M = mapas.MAPAS[mid]
    if M.dentro(x, y): return mid, x, y
    for d, off, vid in M.conexoes:
        V = mapas.MAPAS[vid]
        a, b = (x - off, y - M.h) if d == 'Down' else (x - off, V.h + y) if d == 'Up' else (V.w + x, y - off) if d == 'Left' else (x - M.w, y - off)
        if V.dentro(a, b) and (y >= M.h if d == 'Down' else y < 0 if d == 'Up' else x < 0 if d == 'Left' else x >= M.w): return vid, a, b
    return None

_DICA_VIR = [None]                                                  # direção da dica, para quando o boneco não é reconhecido (pulo, efeito por cima)
def _destino(mid, x, y, rx, ry, vir):
    """Meio de passo: o tile para onde o jogador está indo (é o que o jogo já considera como posição) e quantos pixels faltam."""
    vir = vir or _DICA_VIR[0]
    if rx: x, falta = (x + 1, 16 - rx) if vir == 'Right' or (vir != 'Left' and rx > 8) else (x, rx)
    elif ry: y, falta = (y + 1, 16 - ry) if vir == 'Down' or (vir != 'Up' and ry > 8) else (y, ry)
    else: falta = 0
    n = _normal(mid, x, y); return None if n is None else n + (falta,)

def _pisavel(mid, x, y):
    M = mapas.MAPAS[mid]
    return M.dentro(x, y) and bool(M.col[y, x] == 0 or int(M.beh[y, x]) in mapas.SALTO or (x, y) in M.warps or (x, y) in M.variantes)

def _resolver(o, cands, dica, raio, vir):
    """Escolhe o melhor candidato e preenche o Olhar. Se houver outro indistinguível é empate; a dica só desempata quando é inequívoca."""
    if not cands: o.motivo = o.motivo or 'nada parecido'; return False
    cands.sort(key=lambda c: -c.valor); m = cands[0]
    if m.fr < MIN_NOTA or m.dif > 12 + 0.06 * m.ig: o.motivo = 'nada parecido'; return False
    iguais = {}
    for c in cands:
        if m.valor - c.valor >= EMPATE: break
        d = _destino(c.mapa, c.x, c.y, c.rx, c.ry, vir)
        if d and d[:3] not in iguais: iguais[d[:3]] = (c, d[3])
        elif d and iguais[d[:3]][1] != d[3]: iguais[d[:3]] = (iguais[d[:3]][0], None)      # tile certo, mas não dá para saber quantos pixels faltam
    if not iguais: o.motivo = 'fora do mapa'; return False
    return _fechar(o, iguais, dica, raio, vir)

def _fechar(o, iguais, dica, raio, vir):
    L = list(iguais)
    if len(L) > 1: L = [d for d in L if d[0] != (3, 11)] or L       # (3, 11) = cópia de Saffron que só serve de paisagem para as rotas vizinhas
    if len(L) > 1: L = [d for d in L if _pisavel(*d)] or L      # dentro de parede não dá para estar
    if len(L) > 1 and dica is not None and len({d[0] for d in L}) == len(L):      # interiores idênticos: o mapa da dica ou o único ligado a ela por porta
        D = [d for d in L if d[0] == dica.mapa and abs(d[1] - dica.x) + abs(d[2] - dica.y) <= 2 * raio + 4]
        if not D: lig = {w[0] for w in mapas.MAPAS[dica.mapa].warps.values() if w}; D = [d for d in L if d[0] in lig]
        if len(D) == 1: L = D; o.motivo = 'interior repetido: resolvido pela dica'
    d = L[0]; c, o.falta = iguais[d]
    o.variante, o.cam, o.acertos, o.conflitos, o.nota = c.k, (c.mapa, 8 * c.cx - c.ox - 16 * MARGEM, 8 * c.cy - c.oy - 16 * MARGEM), c.ig, c.dif, c.fr
    if len(L) > 1: o.empates = [Lugar(*e, vir) for e in L]; o.motivo = 'empate'; return True
    o.lugar = Lugar(*d, vir); return True


# ------------------------------------------------------------------ caverna escura (Rock Tunnel sem Flash) e névoa (Pokémon Tower)
_ESCURAS = [k for k, M in mapas.MAPAS.items() if M.escura]
_NEVOA = [k for k, M in mapas.MAPAS.items() if M.clima == 6]
_YY, _XX = np.mgrid[0:48, 0:48]
_CIRC = ((_XX - 23.5) ** 2 + (_YY - 23.5) ** 2 < 22.5 ** 2) & ~((_XX >= 15) & (_XX < 33) & (_YY >= 6) & (_YY < 32))      # disco visível, sem o jogador
_CI = np.nonzero(_CIRC)
# alguém encostado em mim (treinador que acabou de lutar) tapa um lado do disco: máscaras sem esse lado (esquerda, direita, cima, baixo) e sem dois lados
_LADO = [(_XX < 17) & (_YY >= 6) & (_YY < 36), (_XX >= 31) & (_YY >= 6) & (_YY < 36), (_YY < 20) & (_XX >= 13) & (_XX < 35), (_YY >= 22) & (_XX >= 13) & (_XX < 35)]
_CIS = [np.nonzero(_CIRC & ~l) for l in _LADO] + [np.nonzero(_CIRC & ~l & ~q) for i, l in enumerate(_LADO) for q in _LADO[i + 1:]]

def _desenho(mid, k, x0, y0, w, h):
    """Mapa desenhado em pixels (15 bits) a partir do pixel (x0, y0) do mapa (pode ser negativo, até a margem); fora da margem fica preto."""
    G = GRADES[(mid, k)]; a, b = (y0 + 16 * MARGEM) // 8, (x0 + 16 * MARGEM) // 8
    c, d = (y0 + 16 * MARGEM + h + 7) // 8, (x0 + 16 * MARGEM + w + 7) // 8
    I = np.full((c - a, d - b), PRETO, np.int32); ya, xa = max(a, 0), max(b, 0); yb, xb = min(c, G.shape[0]), min(d, G.shape[1])
    if yb > ya and xb > xa: I[ya - a:yb - a, xa - b:xb - b] = G[ya:yb, xa:xb]
    p = PIX[I].transpose(0, 2, 1, 3).reshape(8 * (c - a), 8 * (d - b)); oy, ox = (y0 + 16 * MARGEM) - 8 * a, (x0 + 16 * MARGEM) - 8 * b
    return p[oy:oy + h, ox:ox + w]

def escuro(cod):
    """Só um disco em volta do jogador aparece (caverna escura)."""
    return not cod[28:54].any() and not cod[107:112].any() and not cod[56:104, 0:94].any() and not cod[56:104, 146:].any() and int((cod[60:100, 100:140] != 0).sum()) > 600

class _Px:
    """Candidato em pixels (mesmos campos que _fechar usa)."""
    __slots__ = ('mapa', 'k', 'x', 'y', 'rx', 'ry', 'ig', 'dif', 'fr', 'cx', 'cy', 'ox', 'oy')
    def __init__(s, mid, px, py, fr):
        s.mapa, s.k, s.ig, s.dif, s.fr = mid, 0, 0, 0, fr; s.x, s.y, s.rx, s.ry = px >> 4, py >> 4, px & 15, py & 15
        X, Y = px - CX + 16 * MARGEM, py - CY + 16 * MARGEM; s.cx, s.cy = -(-X // 8), -(-Y // 8); s.ox, s.oy = 8 * s.cx - X, 8 * s.cy - Y

def _no_escuro(o, cod, dica, raio, vir):
    disco = cod[56:104, 96:144]; cs = []; ci = _CI
    def testar(mid, xs, ys, ci=_CI, minimo=0.8):
        """xs, ys: pixels do jogador (canto do tile) a testar."""
        x0, y0 = int(xs.min()), int(ys.min()); w, h = int(xs.max()) - x0 + 48, int(ys.max()) - y0 + 48
        D = _desenho(mid, 0, x0 - 16, y0 - 16, w, h).ravel(); base = ci[0] * w + ci[1]; al = disco[ci]
        for a in range(0, len(xs), 1024):
            X, Y = xs[a:a + 1024], ys[a:a + 1024]; n = (D[((Y - y0) * w + (X - x0))[:, None] + base] == al).mean(1)
            for i in np.nonzero(n > minimo)[0].tolist(): cs.append((float(n[i]), mid, int(X[i]), int(Y[i])))
    def perto(ci, minimo, r0, so=False):
        for mid, x, y, r in [(dica.mapa, dica.x, dica.y, r0)] + ([] if so else _vizinhanca(dica)):
            if mid not in _ESCURAS: continue
            r = min(r, r0); p = np.arange(-16 * r - 15, 16 * r + 16); t = np.arange(-16 * r, 16 * r + 1, 16)
            A, B = (z.ravel() for z in np.meshgrid(p, t)); f = A % 16 != 0
            testar(mid, np.concatenate([A, B[f]]) + 16 * x, np.concatenate([B, A[f]]) + 16 * y, ci, minimo)
    if dica is not None: perto(_CI, 0.8, raio)
    if not cs:
        for mid in _ESCURAS:
            Y, X = np.nonzero(mapas.MAPAS[mid].col == 0); testar(mid, X * 16, Y * 16)
    if not cs and dica is not None and dica.mapa in _ESCURAS:          # último recurso, só ao lado de onde eu estava: alguém encostado tapando um lado do disco
        for ci in _CIS:
            perto(ci, 0.94, 1, True)
            if cs: break
    if not cs: o.motivo = 'escuro: nada parecido'; return
    m = max(c[0] for c in cs); iguais = {}
    for n, mid, px, py in sorted(cs, reverse=True):
        if n < m - 0.02: break
        c = _Px(mid, px, py, n); d = _destino(mid, c.x, c.y, c.rx, c.ry, vir)
        if d and _pisavel(*d[:3]): iguais.setdefault(d[:3], (c, d[3]))
    if len(iguais) > 1 and ci is not _CI:                              # vi só um pedaço do disco: entre lugares iguais fica o mais perto de onde eu estava
        perto = sorted((abs(k[1] - dica.x) + abs(k[2] - dica.y), k) for k in iguais)
        if perto[0][0] <= 2 and perto[1][0] > perto[0][0]: iguais = {perto[0][1]: iguais[perto[0][1]]}
    if iguais: _fechar(o, iguais, None, raio, vir)

def _cinza(c):
    g = ((c & 31) * 2 + ((c >> 5) & 31) * 5 + (c >> 10 & 31)).astype(np.float32); return g - cv2.blur(g, (9, 9))

def _na_nevoa(o, cod, dica, raio, vir, texto):
    """A névoa muda todas as cores, então aqui vale a correlação do relevo da imagem (sem o jogador nem o letreiro). 206 de 206 na amostra."""
    if dica is None: areas = [(m, None) for m in _NEVOA]
    else: areas = [(m, (x, y, r)) for m, x, y, r in [(dica.mapa, dica.x, dica.y, raio)] + _vizinhanca(dica) if m in _NEVOA]
    g = _cinza(cod)[:112 if texto else 160]; h = g.shape[0]; cs = []
    a, b = _letreiro(cod); g[:a, :b] = 0
    g[52:92, 100:140] = 0
    for mid, a in areas:
        M = mapas.MAPAS[mid]
        if a: x0, y0, nx, ny = 16 * (a[0] - a[2]), 16 * (a[1] - a[2]), 32 * a[2] + 1, 32 * a[2] + 1
        else: x0, y0, nx, ny = 0, 0, 16 * M.w - 15, 16 * M.h - 15
        D = _cinza(_desenho(mid, 0, x0 - CX, y0 - CY, nx + 239, ny + h - 1))
        r = cv2.matchTemplate(D, g, cv2.TM_CCORR_NORMED)
        for _ in range(3):
            iy, ix = np.unravel_index(int(r.argmax()), r.shape); cs.append((float(r[iy, ix]), mid, int(ix) + x0, int(iy) + y0)); r[max(0, iy - 5):iy + 6, max(0, ix - 5):ix + 6] = -1
    cs.sort(reverse=True)
    if not cs or cs[0][0] < 0.38: o.motivo = 'névoa: nada parecido' if cs else 'nada parecido'; return
    iguais = {}
    for n, mid, px, py in cs:
        if n < cs[0][0] - 0.03: break
        c = _Px(mid, px, py, n); d = None if c.rx and c.ry else _destino(mid, c.x, c.y, c.rx, c.ry, vir)
        if d: iguais.setdefault(d[:3], (c, d[3]))
    if iguais: _fechar(o, iguais, None, raio, vir)


# ------------------------------------------------------------------ interface
def olhar(tela, dica=None, raio=4):
    """Tudo o que dá para saber da posição nesta imagem. dica = Lugar provável (o último visto); raio = até quantos tiles dela procurar primeiro."""
    o = Olhar(); cod = codigo(tela); o.texto = t = caixa_texto(cod)
    if dica is not None and dica.mapa not in mapas.MAPAS: dica = None
    _DICA_VIR[0] = dica.virado if dica is not None and len(dica) > 3 else None
    if escuro(cod): o.escuro = True; _no_escuro(o, cod, dica, raio, jogador(cod)[0]); return o
    S = celulas(cod); v = _mascara(*S.shape, 0, 0, t); conhecidas = (v & (S >= 0)).sum() / v.sum(); alin = None
    if dica is not None:
        viz = None
        for passo in (0, 1):                                       # 1º grade alinhada (parado), 2º no meio do passo
            if passo and alin is None: alin = _melhores_alinhamentos(cod, t)
            for _, ox, oy, s, vv in (alin if passo else [(0, 0, 0, S, v)]):
                cs = _perto(s, vv, ox, oy, dica.mapa, dica.x, dica.y, raio)
                if not cs or max(c.fr for c in cs) < 0.55:   # não está mais neste mapa: porta, escada ou borda ali perto
                    if viz is None: viz = _vizinhanca(dica)
                    for m, x, y, r in viz: cs += _perto(s, vv, ox, oy, m, x, y, r)
                if cs and max(c.fr for c in cs) >= (MIN_NOTA if passo else 0.6):
                    m = max(cs, key=lambda c: c.valor)
                    if m.fr < BOA or m.dif > 12: cs += _longe(s, vv, ox, oy)          # duvidoso: confere se o jogo inteiro não tem lugar melhor
                    vir = jogador(cod)[0]; o.ids = s; o.orig = (ox, oy)
                    if _resolver(o, cs, dica, raio, vir): return o
        if conhecidas < 0.15 and (dica.mapa in _NEVOA or any(m in _NEVOA for m, _, _, _ in viz or ())):
            _na_nevoa(o, cod, dica, raio, jogador(cod)[0], t)
            if o.lugar or o.empates: return o
    for _, ox, oy, s, vv in alin or _melhores_alinhamentos(cod, t):
        if (vv & (s >= 0) & ~_LISO[np.maximum(s, 0)]).sum() < 12: continue             # quase nada reconhecível: luta, menu, tela preta
        cs = _longe(s, vv, ox, oy)
        if cs:
            vir = jogador(cod)[0]; o.ids = s; o.orig = (ox, oy)
            if _resolver(o, cs, dica, raio, vir): return o
    if dica is None and conhecidas < 0.15 and jogador(cod)[0]: _na_nevoa(o, cod, None, raio, jogador(cod)[0], t)
    if o.lugar is None and not o.empates: o.motivo = o.motivo or 'não é o mapa'
    return o

def onde(tela, dica=None):
    """Lugar(mapa, x, y, virado) ou None. None = não é o mapa, ou empate (use candidatos() para ver entre quais)."""
    return olhar(tela, dica).lugar

def candidatos(tela, dica=None):
    """Lista de Lugares possíveis: vazia (não é o mapa), 1 (certeza) ou vários (imagem repetida no jogo)."""
    o = olhar(tela, dica); return [o.lugar] if o.lugar else o.empates


# ------------------------------------------------------------------ quem está na tela
def _como_olhar(tela, lugar):
    if isinstance(lugar, Olhar): return lugar
    return olhar(tela, lugar, 1)

def caixa_luta(cod):
    """Tela de luta: caixa azul-escura de moldura dourada embaixo."""
    f = cod[118:152, 10:230]; return bool((cod[113:116, 20:220] == 9913).mean() > 0.5) or bool((f == 13637).mean() > 0.6)

def _letreiro(cod):
    """Letreiro com o nome do lugar no canto de cima (desce e sobe ao entrar no mapa): (altura, largura) cobertas, em pixels; (0, 0) se não há."""
    f = cod[:26, 8:236] == 0x7FFF; l = f[:, :4].all(1); h = 0          # a margem esquerda do letreiro é toda branca
    while h < 26 and l[h]: h += 1
    if h < 2 or f[:h, :90].mean() < 0.4: return 0, 0
    c = f[:h].any(0); w = 0
    while w < 228 and c[w:w + 10].any(): w += 1
    return h + 5, min(240, w + 13)

def _diferenca(cod, o):
    """(D, V): pixels da tela que não são do mapa desenhado, e pixels onde dá para comparar."""
    mid, X, Y = o.cam; E = _desenho(mid, o.variante, X, Y, 240, 160); D = cod != E; V = np.ones((160, 240), bool); ox, oy = (-X) % 8, (-Y) % 8
    if o.escuro:
        V[:] = False; V[56:104, 96:144] = (_XX - 23.5) ** 2 + (_YY - 23.5) ** 2 < 22.5 ** 2
    else:
        S = celulas(cod, ox, oy); G = GRADES[(mid, o.variante)]; a, b = (Y + oy) // 8 + 2 * MARGEM, (X + ox) // 8 + 2 * MARGEM
        W = _janela(G, a, b, *S.shape)
        if W is not None:
            ig = np.repeat(np.repeat(S == W, 8, 0), 8, 1); D[oy:oy + ig.shape[0], ox:ox + ig.shape[1]] &= ~ig     # água e flores em outro quadro da animação
        V[:oy] = False; V[:, :ox] = False; V[oy + 8 * S.shape[0]:] = False; V[:, ox + 8 * S.shape[1]:] = False
    if o.texto: V[112:] = False
    h, w = _letreiro(cod); V[:h, :w] = False
    return D, V

class Vista:
    """O que dá para perguntar sobre os tiles visíveis de uma tela já localizada (calcula a diferença uma vez só)."""
    def __init__(s, tela, o):
        s.cod = codigo(tela); s.o = o; s.mid, s.X, s.Y = o.cam; s.nevoa = mapas.MAPAS[s.mid].clima == 6; s._modelo = None
        if s.nevoa: return
        s.outros = mapas.VARIANTES_VIS.get(s.mid, {}); s.D, V = _diferenca(s.cod, o); s.V = V; V[64:88, 112:128] = False      # o boné começa em y 66: do tile de cima dá para ver a metade de cima
        j = jogador(s.cod)[1]
        if j in ('bici', 'surf'): V[64 if j == 'bici' else 56:88, 104:136] = False
    def ocupado(s, tx, ty):
        """True/False, ou None se o tile não está visível (fora da tela, embaixo de texto/letreiro, no escuro). Coordenadas do mapa da câmera."""
        if s.nevoa:
            if s._modelo is None: s._modelo = _por_modelo(s.cod, s.o)
            return any((p['x'], p['y']) == (tx, ty) for p in s._modelo) if 0 <= 16 * tx - s.X <= 224 and 0 <= 16 * ty - s.Y <= (96 if s.o.texto else 144) else None
        px, py = 16 * tx - s.X, 16 * ty - s.Y; a, b, c, d = max(py, 0), min(py + 16, 160), max(px, 0), min(px + 16, 240)
        if b - a < 8 or d - c < 8: return None
        v = s.V[a:b, c:d]; n = int(v.sum())
        if n < 60: return None
        if (tx, ty) in s.outros and s._terreno(tx, ty): return False
        q = s.D[a:b, c:d] & v; k = max(0, py + 8 - a); va = int(v[:k].sum()); vb = n - va; qa = int(q[:k].sum()); qb = int(q.sum()) - qa
        if va < 24: return qb / vb > 0.45
        if vb < 24: return qa / va > 0.3
        return qa / va > 0.14 and qb / vb > 0.3                    # a cabeça de quem está no tile de baixo só pega a metade de baixo deste
    def _terreno(s, tx, ty):
        """O tile mostra uma das outras versões que os scripts põem nele (porta aberta...), e não alguém na frente."""
        px, py = 16 * tx - s.X, 16 * ty - s.Y
        if px < 0 or py < 0 or px > 224 or py > 144: return False
        h = s.cod[py:py + 16, px:px + 16].reshape(2, 8, 2, 8).transpose(0, 2, 1, 3).reshape(4, 64).astype(np.float64) @ mapas._PESOS; i = np.searchsorted(_HS, h); i[i == len(_HS)] = 0
        c = np.where(_HS[i] == h, _HID[i], -1); return any((c == q).sum() >= 3 for _, _, q in s.outros[(tx, ty)])
    def todos(s):
        if s.nevoa: s.ocupado(0, 0); s._modelo = s._modelo or _por_modelo(s.cod, s.o); return [(p['x'], p['y']) for p in s._modelo]
        x0, y0 = s.X // 16, s.Y // 16; eu = (s.o.lugar.x, s.o.lugar.y) if s.o.lugar and s.o.lugar.mapa == s.mid else None
        return [(x, y) for y in range(y0, y0 + 11) for x in range(x0, x0 + 16) if (x, y) != eu and s.ocupado(x, y)]

def gente(tela, lugar):
    """Tiles ocupados agora por personagens, itens, árvores e pedras visíveis: [(x, y)] no mapa de `lugar` (Lugar ou Olhar), fora o jogador.
    Quem está no meio de um passo ocupa os dois tiles. Pode devolver tiles do mapa vizinho (coordenada fora do mapa)."""
    o = _como_olhar(tela, lugar); return Vista(tela, o).todos() if o.lugar else []

def _por_modelo(cod, o):
    """Procura cada personagem do mapa pelo desenho exato dele, perto do lugar da ROM (usado na névoa, que não cobre personagens)."""
    mid, X, Y = o.cam; M = mapas.MAPAS[mid]; out = []; h_t = 112 if o.texto else 160
    for ob in M.objetos:
        fr = mapas.SPR.get(ob['gfx']); melhor = None
        rx, ry = (ob['rx'], ob['ry']) if ob['mov'] not in mapas.FICAM else (0, 0)
        for ty in range(ob['y'] - ry, ob['y'] + ry + 1):
            for tx in range(ob['x'] - rx, ob['x'] + rx + 1):
                for d, p, m in fr or ():
                    h, w = p.shape; x, y = 16 * tx - X + 8 - w // 2, 16 * ty - Y + 16 - h; a, b, c, e = max(y, 0), min(y + h, h_t), max(x, 0), min(x + w, 240)
                    if b <= a or e <= c: continue
                    k = m[a - y:b - y, c - x:e - x]; n = int(k.sum())
                    if n < 40: continue
                    f = float(((cod[a:b, c:e] == p[a - y:b - y, c - x:e - x]) & k).sum() / n)
                    if f > 0.8 and (melhor is None or f > melhor[0]): melhor = (f, tx, ty, d)
        if melhor: out.append(dict(ob, x=melhor[1], y=melhor[2], virado=melhor[3], nota=melhor[0]))
    return out

def pessoas(tela, lugar):
    """Personagens reconhecidos: cópias dos dict de mapas (id, gfx, treinador, visao...) com x, y e virado de AGORA. Não acha quem está entre dois tiles."""
    o = _como_olhar(tela, lugar); return _por_modelo(codigo(tela), o) if o.lugar else []

def mudancas(tela, lugar):
    """Tiles cujo desenho na tela não é o da ROM, mas é uma das versões que os scripts põem lá (porta aberta/fechada, barreira...):
    {(x, y): colisão_agora}. Tiles visíveis com o desenho original também saem, com a colisão original, quando têm versões."""
    cod = codigo(tela); o = _como_olhar(tela, lugar); out = {}
    if o.lugar is None or o.escuro: return out
    mid, X, Y = o.cam; M = mapas.MAPAS[mid]; ox, oy = (-X) % 8, (-Y) % 8; S = celulas(cod, ox, oy); G = GRADES[(mid, 0)]
    for (tx, ty), vs in mapas.VARIANTES_VIS.get(mid, {}).items():
        a, b = (16 * ty - Y - oy) // 8, (16 * tx - X - ox) // 8
        if a < 0 or b < 0 or a + 2 > S.shape[0] or b + 2 > S.shape[1] or o.texto and 16 * ty - Y > 96: continue
        s = S[a:a + 2, b:b + 2].ravel(); org = G[2 * (ty + MARGEM):2 * (ty + MARGEM) + 2, 2 * (tx + MARGEM):2 * (tx + MARGEM) + 2].ravel()
        cs = [((s == org).sum(), int(M.col[ty, tx]))] + [((s == q).sum(), c) for _, c, q in vs]; m = max(c[0] for c in cs)
        if m >= 3 and len({c for n, c in cs if n == m}) == 1: out[(tx, ty)] = next(c for n, c in cs if n == m)
    return out
