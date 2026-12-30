"""O formato da transmissão: um segundo de tela numa mensagem de poucos KB.

A tela do GBA tem 240x160 pontos e cores de 15 bits. Cada mensagem leva os quadros de ~1 s e o que mudou no painel:

  1 byte   tipo: 1 = continua a anterior, 2 = chave (não depende de nada, dá para começar a assistir por ela)
  resto    deflate (zlib) de:
    u16    tamanho do JSON              JSON em UTF-8 ({} se nada mudou no painel)
    u8     quantos quadros
    por quadro: u16 ms desde o anterior, u16 botões, u8 rolou?, i8 dx, i8 dy
    u16    quantas cores                cada cor em u16 (5 bits por canal)
    por quadro, 38400 símbolos: 0 = igual ao previsto; n = cor n da lista. Um byte cada, ou dois se houver mais de 255 cores (todos os bytes baixos, depois os altos)

Previsto = o quadro anterior, deslocado de (dx, dy) quando a tela rolou (o personagem andando), dando a volta nas bordas.
Quase tudo vira zero, e uma sequência de zeros some na compressão. O decodificador do navegador está em site/public/decodifica.js.
"""
import json, struct, zlib
import numpy as np

A, L = 160, 240
CONTINUA, CHAVE = 1, 2


def rolagem(ant, q, palpite=(0, 0), alcance=40):
    """(dx, dy) que melhor explica q a partir de ant. O jogo só rola em linha reta: testa um eixo de cada vez, primeiro o palpite."""
    if np.count_nonzero(ant != q) < 4000: return 0, 0
    c = q[24:136, 40:200][::3, ::3]; melhor = ((ant[24:136, 40:200][::3, ::3] == c).mean() + .08, (0, 0))       # rolar só compensa se ganhar com folga
    def nota(dx, dy): return (np.roll(ant, (dy, dx), (0, 1))[24:136, 40:200][::3, ::3] == c).mean() if abs(dx) > 40 or abs(dy) > 24 else (ant[24 - dy:136 - dy, 40 - dx:200 - dx][::3, ::3] == c).mean()
    if palpite != (0, 0):
        n = nota(*palpite)
        if n > .8: return palpite
    for k in range(1, alcance + 1):
        for d in ((k, 0), (-k, 0), (0, k), (0, -k)):
            n = nota(*d)
            if n > melhor[0]: melhor = (n, d)
    return melhor[1]


class Codificador:
    def __init__(s): s.ant = None; s.rola = (0, 0)

    def mensagem(s, quadros, painel=None, chave=False):
        """quadros = [(ms, botões, cor15)]. A primeira mensagem é sempre chave."""
        chave = chave or s.ant is None; ant = np.zeros((A, L), np.uint16) if chave else s.ant; cab = []; difs = []
        for k, (ms, bot, q) in enumerate(quadros):
            dx, dy = (0, 0) if chave and k == 0 else rolagem(ant, q, s.rola); s.rola = (dx, dy)
            prev = np.roll(ant, (dy, dx), (0, 1)) if dx or dy else ant
            m = np.ones((A, L), bool) if chave and k == 0 else prev != q
            cab.append(struct.pack('<HHBbb', min(int(ms), 65535), bot, 1 if dx or dy else 0, dx, dy)); difs.append((m, q)); ant = q
        if quadros: s.ant = ant
        todas = np.concatenate([q[m] for m, q in difs]) if difs else np.zeros(0, np.uint16); cores = np.unique(todas); n = len(cores); grande = n > 255
        simb = np.zeros((len(difs), A, L), np.uint16)
        if n:
            tab = np.zeros(32768, np.uint16); tab[cores] = np.arange(1, n + 1)
            for k, (m, q) in enumerate(difs): simb[k][m] = tab[q[m]]
        corpo = (simb & 255).astype(np.uint8).tobytes() + ((simb >> 8).astype(np.uint8).tobytes() if grande else b'')
        j = json.dumps(painel or {}, ensure_ascii=False, separators=(',', ':')).encode()
        cru = struct.pack('<H', len(j)) + j + bytes([len(difs)]) + b''.join(cab) + struct.pack('<H', n) + cores.astype('<u2').tobytes() + corpo
        return bytes([CHAVE if chave else CONTINUA]) + zlib.compress(cru, 7)


class Decodificador:
    """O mesmo caminho de volta, para os testes (o do navegador é JavaScript)."""
    def __init__(s): s.ant = None

    def mensagem(s, b):
        if b[0] == CHAVE: s.ant = np.zeros((A, L), np.uint16)
        elif s.ant is None: raise ValueError('falta a mensagem chave')
        d = zlib.decompress(b[1:]); n = struct.unpack_from('<H', d)[0]; painel = json.loads(d[2:2 + n]); p = 2 + n; nq = d[p]; p += 1; cab = [struct.unpack_from('<HHBbb', d, p + 7 * k) for k in range(nq)]; p += 7 * nq
        nc = struct.unpack_from('<H', d, p)[0]; p += 2; cores = np.frombuffer(d, '<u2', nc, p); p += 2 * nc; t = np.concatenate([[0], cores]).astype(np.uint16); out = []
        simb = np.frombuffer(d, np.uint8, nq * A * L, p).astype(np.uint16)
        if nc > 255: simb = simb | np.frombuffer(d, np.uint8, nq * A * L, p + nq * A * L).astype(np.uint16) << 8
        for k, (ms, bot, _, dx, dy) in enumerate(cab):
            q = simb[k * A * L:(k + 1) * A * L].reshape(A, L); prev = np.roll(s.ant, (dy, dx), (0, 1)); s.ant = np.where(q > 0, t[q], prev); out.append((ms, bot, s.ant))
        return painel, out
