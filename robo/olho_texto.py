"""Olho do texto: OCR exato (pixel a pixel) das telas do FireRed e a classificação da cena.

As letras do jogo são sempre as mesmas (duas fontes, largura variável, frente + sombra), então ler = comparar colunas de pixels com a
tabela tirada da ROM. Não há chute: um pixel errado e a letra não é reconhecida. Só usa a imagem (array 160x240x3 de e.tela()).

  ler(tela, regiao=None)  -> [(x, y, texto)]   regiao = (x0, y0, x1, y1)
  linhas(tela, ...)       -> [Linha(x, y, texto, fonte, cor, larg, certo)]   (mais detalhes; certo=False quando há sujeira no meio)
  cena(tela)              -> nome da cena (ver CENAS)
  caixa(tela)             -> Caixa(texto, seta, tipo, linhas) da caixa de diálogo, ou None. texto cresce letra a letra enquanto o jogo escreve;
                             seta = a setinha vermelha está pedindo botão; tipo = 'fala' | 'placa' | 'luta' | 'janela' | 'preta'
  menu(tela)              -> Menu(itens, cursor, x, y, passo) da lista com a setinha preta, ou None
  sim_nao(tela)           -> 'sim' | 'nao' (onde está a setinha do YES/NO) ou None
Todas aceitam a imagem RGB ou cor15(tela); quem faz várias leituras da mesma tela converte uma vez só. As cores do personagem são as do MENINO.
"""
import os, struct
from collections import namedtuple
import numpy as np
import config

ARQ = os.path.join(config.DADOS, 'fontes.npz')

# ---------- tabela de letras (código do jogo -> texto) ----------
CH = {0x00: ' ', 0x1A: 'è', 0x1B: 'é', 0x06: 'É', 0x2D: '&', 0x2E: '+', 0x34: 'Lv', 0x35: '=', 0x36: ';', 0x51: '¿', 0x52: '¡', 0x53: 'PK', 0x54: 'MN',
      0x5B: '%', 0x5C: '(', 0x5D: ')', 0x79: '↑', 0x7A: '↓', 0x7B: '←', 0x7C: '→', 0x85: '<', 0x86: '>', 0xAB: '!', 0xAC: '?', 0xAD: '.', 0xAE: '-',
      0xAF: '·', 0xB0: '…', 0xB1: '"', 0xB2: '"', 0xB3: "'", 0xB4: "'", 0xB5: '♂', 0xB6: '♀', 0xB7: '$', 0xB8: ',', 0xB9: '×', 0xBA: '/', 0xEF: '▶', 0xF0: ':',
      0x106: 'PP', 0x107: 'ID', 0x108: 'No', 0x109: '_'}
CH.update({0xA1 + i: str(i) for i in range(10)})
CH.update({0xBB + i: chr(65 + i) for i in range(26)}); CH.update({0xD5 + i: chr(97 + i) for i in range(26)})
CH.update({0x10A + i: '⓪①②③④⑤⑥⑦⑧⑨'[i] for i in range(1, 10)})

FONTES_ROM = {'normal': (0x1FF370, 0x207370, 16, 14), 'pequena': (0x1EAF70, 0x1EEF70, 8, 13)}   # glifos, larguras, colunas, linhas (Rev 1)

def gerar_fontes(rom=config.ROM):
    """Tira as duas fontes da ROM e grava fontes.npz na pasta de dados (feito uma vez, antes da corrida)."""
    b = np.frombuffer(open(rom, 'rb').read(), np.uint8); out = {}
    def tile(a): v = b[a:a + 16].view('<u2'); return np.stack([(v >> (14 - 2 * i)) & 3 for i in range(8)], 1)
    for nome, (g, w, cols, lin) in FONTES_ROM.items():
        for c in sorted(CH):
            if cols == 16: a = g + 64 * c; m = np.vstack([np.hstack([tile(a), tile(a + 16)]), np.hstack([tile(a + 32), tile(a + 48)])])
            else: a = g + 32 * c; m = np.vstack([tile(a), tile(a + 16)])
            m = m[:lin, :int(b[w + c])].copy(); m[m == 3] = 0
            if m.any(): out['%s_%d' % (nome, c)] = m
    os.makedirs(os.path.dirname(ARQ), exist_ok=True); np.savez_compressed(ARQ, **out)

SEXO = {0xB5: '\x01', 0xB6: '\x02'}                      # marcas internas: símbolo ♂/♀ colorido depois do nome

class _Fonte:
    """Glifos como sequência de colunas de 28 bits (14 de frente + 14 de sombra)."""
    def __init__(self, nome, z, so=None, linhas=None):
        """so = só estes caracteres; linhas = (de, até) da letra que contam (o resto é ignorado na tela e na tabela)."""
        self.masc = (1 << 28) - 1 if not linhas else sum(1 << i | 1 << 14 + i for i in range(*linhas))
        self.nome = nome; self.lin = FONTES_ROM[nome][3]; self.espaco = 6 if nome == 'normal' else 5; self.ini = {}; sem = {}
        for k in z.files:
            f, c = k.split('_')
            if f != nome or so and CH[int(c)] not in so: continue
            m = z[k].astype(np.int64); p = 1 << np.arange(m.shape[0], dtype=np.int64)
            cols = tuple(int(x) & self.masc for x in ((m == 1) * p[:, None]).sum(0) + (((m == 2) * p[:, None]).sum(0) << 14))
            self.ini.setdefault(cols[0], []).append((cols, CH[int(c)], int((m > 0).sum())))
            if nome == 'pequena' and int(c) in (0xB5, 0xB6):                    # símbolo de sexo ao lado do nome: outra cor, só a sombra aparece aqui
                sx = tuple(x >> 14 << 14 for x in cols); self.ini.setdefault(sx[0], []).append((sx, SEXO[int(c)], 1))
            d = next(i for i, x in enumerate(cols) if x)                        # primeira coluna não vazia: a semente da busca
            prox = cols[d + 1] if d + 1 < len(cols) else 0
            sem.setdefault(cols[d] | prox << 28, set()).add(d)
        for v in self.ini.values(): v.sort(key=lambda t: (-len(t[0]), -t[2]))
        ks = sorted(sem); self.sem = np.array(ks, np.int64); self.desl = [sorted(sem[k]) for k in ks]
        lim = 4097; self.filtro = np.zeros(lim, bool); self.filtro[self.sem % lim] = True

if not os.path.exists(ARQ): gerar_fontes()
_z = np.load(ARQ); FONTES = {n: _Fonte(n, _z) for n in FONTES_ROM}
FONTES['digitos'] = _Fonte('pequena', _z, '0123456789/', (2, 11))            # números espremidos entre duas bordas (HP nas caixas)
FONTES['numeros'] = _Fonte('pequena', _z, tuple('0123456789/') + ('Lv',), (4, 12))   # só o miolo dos números (tela do time: a barra encosta em cima)

def rgb15(r, g, b): return (r >> 3) << 10 | (g >> 3) << 5 | b >> 3
def cor15(tela):
    """Tela RGB -> índice de cor de 15 bits (as cores do GBA), int64 (160, 240)."""
    t = tela.astype(np.int32); return (t[..., 0] >> 3) << 10 | (t[..., 1] >> 3) << 5 | t[..., 2] >> 3

Linha = namedtuple('Linha', 'x y texto fonte cor larg certo')

def _colunas(c, fg, sh, lin):
    """Código de 28 bits da coluna que começa em cada (y, x). Devolve (y0, x0, códigos) só na faixa que tem a cor da frente."""
    f = c == fg; ys = f.any(1).nonzero()[0]
    if not len(ys): return 0, 0, None
    H, W = c.shape; xs = f.any(0).nonzero()[0]; x0 = max(0, int(xs[0]) - 6); x1 = min(W, int(xs[-1]) + 8)
    y0 = int(ys[0]) - lin + 1; y1 = min(H, int(ys[-1]) + lin); n = y1 - y0; t = max(0, -y0); y0b = max(0, y0)      # y0 < 0: a janela corta o topo da letra
    m = np.zeros((n + lin, x1 - x0 + 1), np.int64); m[t:n, :-1] = f[y0b:y1, x0:x1] | (c[y0b:y1, x0:x1] == sh).astype(np.int64) << 14
    k = m[:-1] | m[1:] << 1; k = k[:-2] | k[2:] << 2; k = k[:-4] | k[4:] << 4; r = lin - 8; k = k[:n - 0] if r == 0 else k[:-r] | k[r:] << r
    return y0, x0, k[:n]

def _decodifica(cod, x, fonte, fim):
    """Lê para a direita a partir de x. Devolve (texto, x_final, pixels, letras). Para no primeiro pixel que não é letra."""
    esp = fonte.espaco; s = []; pix = 0; vazio = 0; n = 0; ult = x
    while x < fim:
        achou = None
        for cols, ch, p in fonte.ini.get(cod[x], ()):
            if cod[x:x + len(cols)] == list(cols): achou = (len(cols), ch, p); break
        if achou:
            if n and achou[1] == '▶': break                                       # a setinha sempre começa uma lista: não cola no texto de trás
            if vazio:
                q = (vazio + esp // 2) // esp
                if q > 3: x -= vazio; break
                s.append(' ' * q); vazio = 0
            s.append(achou[1]); pix += achou[2]; n += 1; x += achou[0]; ult = x
        elif cod[x] == 0:
            x += 1; vazio += 1
            if vazio > 4 * esp: break
        else: return ''.join(s), ult, pix, n, vazio >= 3              # lixo colado na letra = leitura duvidosa; longe dela é borda de janela
    return ''.join(s), ult, pix, n, True

def _zero_ou_o(s):
    """Na fonte pequena '0' e 'O' são o mesmo desenho: decide pelos vizinhos."""
    out = list(s)
    for i, ch in enumerate(s):
        if ch not in '0O': continue
        j = i - 1
        while j >= 0 and s[j] in '0O': j -= 1
        k = i + 1
        while k < len(s) and s[k] in '0O': k += 1
        letra = (j >= 0 and s[j].isalpha() and not s[max(0, j - 1):j + 1] == 'Lv') or (k < len(s) and s[k].isalpha())
        out[i] = 'O' if letra else '0'
    return ''.join(out)

_LIDAS = {}
def ler_cor(c, fg, sh, fonte='normal', regiao=None, pula=0):
    """_ler_cor com memória: a leitura só depende de onde estão as duas cores, e o mesmo texto fica muitos quadros na tela."""
    r = c[regiao[1]:regiao[3], regiao[0]:regiao[2]] if regiao else c; f = r == fg
    if not f.any(): return []
    k = (np.packbits(f).tobytes(), np.packbits(r == sh).tobytes(), r.shape, fg, sh, fonte, regiao and tuple(regiao), pula); v = _LIDAS.get(k)
    if v is None:
        if len(_LIDAS) > 6000: _LIDAS.clear()
        v = _LIDAS[k] = _ler_cor(c, fg, sh, fonte, regiao, pula)
    return list(v)
def _ler_cor(c, fg, sh, fonte='normal', regiao=None, pula=0):
    """Todas as linhas de texto da cor (fg, sombra sh) na imagem de cores c (de cor15). Devolve [Linha].
    pula = linhas de cima da letra a ignorar (só acento de maiúscula usa; serve quando a borda da janela encosta no texto)."""
    ft = FONTES[fonte]; ox = oy = 0
    if regiao: ox, oy, x1, y1 = regiao; c = c[oy:y1, ox:x1]
    y0, x0, k = _colunas(c, fg, sh, ft.lin)
    if k is None: return []
    if pula or fonte in ('digitos', 'numeros'): k &= ft.masc & ~(((1 << pula) - 1) * (1 | 1 << 14))
    a = k[:, :-1] | k[:, 1:] << 28
    ys, xs = np.nonzero(ft.filtro[a % 4097] & (k[:, :-1] != 0))
    if not len(ys): return []
    v = a[ys, xs]; i = np.searchsorted(ft.sem, v); i[i == len(ft.sem)] = 0; ok = ft.sem[i] == v
    ys, xs, i = ys[ok], xs[ok], i[ok]; brutas = []; W = k.shape[1] - 1
    ult_y = -1; ate = 0; cod = None
    for y, x, j in zip(ys.tolist(), xs.tolist(), i.tolist()):
        if y != ult_y: ult_y = y; ate = -1; cod = k[y].tolist()
        if x < ate: continue
        for d in ft.desl[j]:
            if x - d < 0: continue
            s, fim, pix, n, certo = _decodifica(cod, x - d, ft, W)
            if n: brutas.append((pix, x - d, y, s, fim, certo)); ate = fim; break
    brutas.sort(key=lambda t: -t[0]); out = []                                    # a mesma mancha pode casar em duas alturas: vale a de mais pixels
    for pix, x, y, s, fim, certo in brutas:
        if any(abs(y - q[2]) < ft.lin - 2 and x < q[4] and q[1] < fim for q in out): continue
        out.append((pix, x, y, s, fim, certo))
    r = []
    for pix, x, y, s, fim, certo in out:
        t = s.strip()
        if t: r.append(Linha(int(x + x0 + ox), int(y + y0 + oy), _zero_ou_o(t) if fonte != 'normal' else t, fonte, (fg, sh), int(fim - x), certo))
    return sorted(r, key=lambda l: (l.y, l.x))

def descobrir_cores(tela, minimo=25):
    """Ferramenta de estudo: pares (frente, sombra) que formam letras nesta tela, com o que leram."""
    c = cor15(tela); f = c[:, :-1].ravel(); s = c[:, 1:].ravel(); d = f != s; p = f[d] << 15 | s[d]; u, n = np.unique(p, return_counts=True); out = []
    for v in u[np.argsort(-n)][:60].tolist():
        for fonte in FONTES:
            ls = ler_cor(c, v >> 15, v & 0x7FFF, fonte); t = sum(len(l.texto.replace(' ', '')) for l in ls if len(l.texto) > 1)
            if t >= 2: out.append((t, fonte, v >> 15, v & 0x7FFF, [(l.x, l.y, l.texto) for l in ls if len(l.texto) > 1]))
    return sorted(out, key=lambda t: -t[0])


# ---------- leitura geral ----------
# Pares de cores do jogo, em dois grupos. Escuro sobre claro: a mesma sombra para as três cores de fala (cinza, mulher, homem) e a dos menus de luta.
ESCURAS = (12684, 28705, 6489, 9513); SOMBRA = 27481; BRANCO = 32767; TINTA = 12684; SETA_MENU = 5318
CLARAS = ((32767, 12684), (32767, 13678), (32767, 14798), (32767, 21140))      # descrições/títulos, luta, time, "Previously on your quest"
_LUT = np.zeros(32768, np.int32); _LUT[:] = np.arange(32768)
for _v in ESCURAS: _LUT[_v] = TINTA
_LUT[21278] = SOMBRA                                                              # item especial (azul) da bolsa

def _cor(tela): return tela if tela.ndim == 2 else cor15(tela)
def une(c): """Todas as tintas escuras viram uma só: uma passada de leitura serve para qualquer fala ou menu."""; return _LUT[c]

def linhas(tela, regiao=None, fontes=('normal', 'pequena')):
    c = _cor(tela); u = une(c); r = []
    for f in fontes:
        r += ler_cor(u, TINTA, SOMBRA, f, regiao)
        for fg, sh in CLARAS: r += ler_cor(c, fg, sh, f, regiao)
    r = [l for l in r if len(l.texto) > 1 or l.fonte == 'normal' and l.texto.isalnum()]
    r.sort(key=lambda l: (-l.larg if l.certo else 0)); out = []                    # a fonte pequena às vezes reconhece pedaço de letra da normal: vale a leitura mais larga
    for l in r:
        if not any(abs(l.y - q.y) < 9 and l.x < q.x + q.larg and q.x < l.x + l.larg for q in out): out.append(l)
    return sorted(out, key=lambda l: (l.y, l.x))

def ler(tela, regiao=None): return [(l.x, l.y, l.texto) for l in linhas(tela, regiao)]

# ---------- caixa de fala ----------
Caixa = namedtuple('Caixa', 'texto seta tipo linhas')                              # tipo: 'fala', 'placa', 'luta', 'janela' (telas de menu), 'preta' (texto em tela preta)

def _tipo_caixa(c):
    if c[118, 30] == 29564 and c[120, 12] == 5453: return 'luta'
    if c[115, 60] == 9684 and c[156, 60] == 9684 and c[116, 60] == 21340 and c[119, 60] == BRANCO and c[153, 200] == BRANCO: return 'fala'
    if c[114, 60] == 17977 and c[115, 60] == 14768 and c[119, 60] == BRANCO and c[151, 200] == BRANCO and c[155, 60] == 14768 and c[130, 158] != SETA_MENU and c[119, 180] == BRANCO: return 'janela'
    if c[114, 60] == 13775 and c[116, 60] == 26427 and c[155, 60] == 26427 and c[153, 60] == BRANCO: return 'placa'
    return None

def _tem_seta(c, regiao, cores=(28705, 31744)):
    """A setinha vermelha de 'aperte': única mancha com 7 pixels vermelhos seguidos."""
    x0, y0, x1, y1 = regiao; r = c[y0:y1, x0:x1]
    for cor in cores:
        m = r == cor
        if m.any():
            m = m[:, :-1] & m[:, 1:]; m = m[:, :-2] & m[:, 2:]; m = m[:, :-3] & m[:, 3:]
            if m.any(): return True
    return False

def caixa(tela):
    """Caixa de fala aberta: Caixa(texto com \\n entre linhas, seta, tipo, linhas) ou None. texto = None quando algo não foi reconhecido."""
    c = _cor(tela); t = _tipo_caixa(c)
    if t is None:
        if c[0:44].any() or c[100:].any() or not (c[44:100] == BRANCO).any(): return None            # "Fulano scurried to a POKéMON CENTER" em tela preta
        ls = ler_cor(c, BRANCO, TINTA, 'normal', (0, 44, 240, 100))
        return Caixa('\n'.join(l.texto for l in ls), _tem_seta(c, (0, 44, 240, 100)), 'preta', ls) if ls else None
    if t == 'janela': ls = ler_cor(une(c), TINTA, SOMBRA, 'normal', (5, 118, 234, 153)); seta = _tem_seta(c, (5, 118, 234, 153), (28705,))
    elif t == 'luta': ls = ler_cor(c, 32767, 13678, 'normal', (8, 119, 232, 154)); seta = _tem_seta(c, (8, 119, 232, 154), (31744,))
    else: ls = ler_cor(une(c), TINTA, SOMBRA, 'normal', (14, 118, 226, 153)); seta = _tem_seta(c, (14, 119, 226, 153), (28705,))
    ls = [l for l in ls if len(l.texto) > 1 or l.x < 20]
    return Caixa('\n'.join(l.texto for l in ls) if all(l.certo for l in ls) or seta else None, seta, t, ls)

# ---------- lista com setinha ----------
Menu = namedtuple('Menu', 'itens cursor x y passo')                               # itens na ordem da tela; cursor = índice; x, y do primeiro item

def menu(tela, regiao=None):
    """Lista com a setinha preta cheia (a vazada, de janela inativa, não conta). Havendo mais de uma, vale a da direita (janela de cima)."""
    c = une(_cor(tela)); ls = ler_cor(c, TINTA, SOMBRA, 'normal', regiao); cs = [l for l in ls if l.texto.startswith('▶')]
    if not cs: return None
    k = max(cs, key=lambda l: l.x); x = k.x + 8; its = [(l.y, l.texto.lstrip('▶')) for l in ls if l.x == x or l is k]; its.sort()
    i = [y for y, _ in its].index(k.y); passo = min((abs(y - k.y) for y, _ in its if y != k.y), default=16)
    if passo < 11 or passo > 17: passo = 16
    a = b = i                                                                     # só os vizinhos com o mesmo espaçamento são da mesma lista
    while a > 0 and abs(its[a][0] - its[a - 1][0] - passo) <= 1: a -= 1
    while b + 1 < len(its) and abs(its[b + 1][0] - its[b][0] - passo) <= 1: b += 1
    its = its[a:b + 1]; return Menu([t for _, t in its], i - a, int(x), int(its[0][0]), int(passo))

def sim_nao(tela):
    """Cursor da janelinha YES/NO: 'sim', 'nao' ou None (sem janela)."""
    m = menu(tela)
    if m and len(m.itens) >= 2 and [t.upper() for t in m.itens[:2]] == ['YES', 'NO']: return ('sim', 'nao')[m.cursor] if m.cursor < 2 else None
    return None

# ---------- cena ----------
CENAS = ('preto', 'escuro', 'luta', 'pergunta', 'texto', 'menu', 'menu_start', 'time', 'bolsa', 'loja', 'opcoes', 'aprender', 'mt', 'teclado', 'mapa', 'outra')

_HEROI = (24807, 15624, 28238, 7407); _HEROI_SOMBRA = (19621, 12486, 21963, 5292)      # pele, roupa e boné do protagonista (menino) sempre no centro do mapa
def _heroi(c):
    r = c[52:94, 102:138]
    return any(sum(int((r == v).sum()) >= 3 for v in cs) >= 3 for cs in (_HEROI, _HEROI_SOMBRA))

def cena(tela):
    """'mapa' = o boneco aparece no centro com as cores certas (nada de tela clareando ou escurecendo). 'outra' = nada conhecido: animação,
    troca de tela, ou mapa com névoa (Pokémon Tower), em que as cores mudam."""
    c = _cor(tela); mx = int(c.max())
    if mx == 0: return 'preto'
    if c[10, 238] == 9908 and c[7, 238] == 7729 and c[3, 238] == 4524: return 'time'
    if c[1, 60] == 13741 and c[6, 60] == 31534 and c[3, 60] == 30613: return 'bolsa'
    if c[0, 2] == 0 and c[3, 20] == 12751 and c[4, 20] == 26458 and c[6, 20] == BRANCO: return 'loja'
    if c[24, 235] == 0 and c[5, 2] == 504 and c[5, 60] == 504 and c[30, 14] == BRANCO and c[56, 0] == 0: return 'opcoes'
    if c[1, 60] == 29555 and c[12, 200] == 504 and c[16, 200] == 12719: return 'aprender'
    t = _tipo_caixa(c)
    if t == 'luta' or c[116, 30] == 14768 and c[120, 12] == BRANCO and c[120, 170] == BRANCO and c[130, 158] == SETA_MENU:
        return 'luta'
    if c[120, 60] == 334 and c[122, 60] == 2747 and c[123, 60] == 504 and c[158, 60] == 334: return 'menu_start'
    if c[0, 60] == 29693 and c[2, 60] == 25497 and c[1, 200] == 29693: return 'mt'
    if c[14, 100] == 504 and c[17, 100] == 31672 and c[25, 100] == 17968 and c[26, 100] == 25334: return 'teclado'
    if t: return 'pergunta' if sim_nao(c) else 'texto'
    if c[60, 0] == 0 and not c[0:44].any() and not c[100:].any(): return 'texto'
    if mx >> 10 < 22 and int((c & 31).max()) < 22 and int((c >> 5 & 31).max()) < 22: return 'escuro'
    return 'mapa' if _heroi(c) else 'outra'
