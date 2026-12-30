"""Quebra-cabeças do FireRed, só pela tela e com botões. Todas devolvem 'feito' | 'luta' | 'texto' | 'preso' (motivo em `enigmas.motivo`).

    pedras(e, 'vr1')                       Victory Road: liga STRENGTH e empurra a pedra do rota.PEDRAS até o interruptor/buraco
    lixeiras(e)                            ginásio de Vermilion: as duas travas
    quiz(e)                                ginásio de Cinnabar: abre as portas até o Blaine respondendo certo
    mansao(e, destino)                     Mansão: chega a qualquer tile mexendo nas estátuas que precisar (sem destino: vira para a SECRET KEY)
    ir(e, destino, **op)                   andar.ir que também abre as portas de cartão da Silph (precisa da CARD KEY)
    elevador(e, painel, andar)             entra no elevador, escolhe o andar no painel e sai pela porta

'luta' e 'texto' = alguém me parou (treinador): quem chamou resolve e chama a mesma função de novo; ela continua de onde parou.
**op são as opções de andar.ir (correr, repel, lutas...).
"""
import heapq, re
import mapas, olho_mapa as olho, andar, menus, olho_texto as ot, rota
from mapas import DIRS
from olho_mapa import Lugar

motivo = ''

class Parou(Exception):
    """Algo interrompeu: args[0] = 'luta' | 'texto' | 'preso'."""

def _fim(r, m=''):
    raise Parou(r, m)

def _funcao(f):
    """Transforma Parou no valor devolvido."""
    def g(*a, **k):
        global motivo; motivo = ''
        try: return f(*a, **k) or 'feito'
        except Parou as p: motivo = p.args[1]; return p.args[0]
    g.__name__ = f.__name__; g.__doc__ = f.__doc__; return g

def _ir(e, destino, **op):
    r = andar.ir(e, destino, **op)
    if r != 'chegou': _fim(r, 'andar: %s' % (andar.ULTIMO.get('motivo') or r))

def _onde(e):
    l = andar.localizar(e)
    if l is None:
        for _ in range(12):                                         # transição de tela
            e.rodar(10); l = andar.localizar(e)
            if l: break
    if l is None:
        if olho.caixa_luta(olho.codigo(e.tela())): _fim('luta', 'tela de luta')
        _fim('preso', 'não sei onde estou')
    return l

def _enxugar():
    """menus corta a lista de falas ao passar de 200, e quem guardou um índice (menus.campo, menus.curar, _conversa) perde o que leu: corto antes."""
    if len(menus.falas) > 80: del menus.falas[:-20]

def _conversa(e, respostas=(), maxq=2400):
    """Aperta A no que está na frente, responde e devolve tudo o que foi dito (minúsculas, numa linha)."""
    _enxugar(); menus.falas.append(''); n = len(menus.falas) - 1
    if not menus.falar(e): return ''
    ok = menus.avancar_texto(e, respostas, maxq); t = ' '.join(' '.join(menus.falas[n:]).split()).lower()
    if not ok:
        if menus.motivo == 'luta': _fim('luta', t)
        _fim('texto', menus.motivo)
    return t

def _encostar(e, alvo, **op):
    r = andar.encostar(e, alvo, **op)
    if r != 'chegou': _fim(r, 'andar: %s' % (andar.ULTIMO.get('motivo') or r))


# ================================================================== pedras (Strength)
# portas que cada interruptor abre
BARREIRAS = {'vr1': ((1, 39), ((12, 14), (12, 15))), 'vr2': ((1, 40), ((13, 10), (13, 11))), 'vr3': ((1, 41), ((12, 12), (12, 13))), 'vr5': ((1, 40), ((33, 16), (33, 17)))}
_PEDRA = {}                      # nome -> tile da pedra na última vez que a vi (vale enquanto eu não sair do mapa)
_FORCA = [None]                  # mapa em que STRENGTH está ligado
Q_PUXAO, Q_VER = 32, 25          # empurrão: 32 quadros; no 26º a pedra já aparece no tile novo

def _teclas(txt):
    """'L5 U2 D*' -> [('Left', False)] * 5 + [('Up', False)] * 2 + [('Down', True)]"""
    out = []
    for t in txt.split():
        d = {'L': 'Left', 'R': 'Right', 'U': 'Up', 'D': 'Down'}[t[0]]
        out += [(d, True)] if t[1:] == '*' else [(d, False)] * int(t[1:] or 1)
    return out

def _fixos(mid, pedra):
    """Tiles tapados por outros objetos do mapa (pedras, itens e gente parada)."""
    return {(o['x'], o['y']) for o in mapas.MAPAS[mid].objetos if (o['x'], o['y']) != pedra and (mid, o['id']) not in andar.AUSENTES
            and (o['gfx'] in mapas.DUROS or (mid, o['id']) in andar.PRESENTES or o['mov'] in mapas.FICAM)}

def planejar_pedra(mid, eu, pedra, alvo, inicial=None, fim=None, max_nos=300000):
    """Sokoban de uma pedra só: [(direção, empurra?)] mais rápido de (eu, pedra) até a pedra no alvo (e eu em `fim`), ou None."""
    G = mapas._grafos.setdefault((True, False, False, False), mapas._Grafo(True, False, False, False)); i = mapas._IDX[mid]; M = mapas.MAPAS[mid]
    fixos = _fixos(mid, inicial or pedra); zp = int(M.alt[pedra[1], pedra[0]]); zp = 0 if zp == 15 else zp; z0 = int(M.alt[eu[1], eu[0]]); z0 = 0 if z0 == 15 else z0
    def h(p): return 40 * (abs(p[0] - alvo[0]) + abs(p[1] - alvo[1]))
    ini = (pedra, G.no(i, eu[0], eu[1], z0)); dist = {ini: 0}; ant = {ini: None}; fila = [(h(pedra), 0, ini)]; feitos = 0
    while fila:
        _, c, s = heapq.heappop(fila)
        if c > dist[s]: continue
        p, n = s; _, x, y = G.pos(n)
        if p == alvo and (fim is None or (x, y) == fim):
            out = []
            while ant[s]: s, d, emp = ant[s]; out.append((d, emp))
            return out[::-1]
        feitos += 1
        if feitos > max_nos: return None
        for d, (dx, dy) in DIRS.items():
            if (x + dx, y + dy) == p:                               # empurrar
                a, b = p[0] + dx, p[1] + dy
                if not M.dentro(a, b) or (a, b) in fixos or (a, b) in M.warps and (a, b) != alvo or G.entrar(i, a, b, zp, d) is None: continue
                t = ((a, b), n); k = c + Q_PUXAO
                if k < dist.get(t, 1e9): dist[t] = k; ant[t] = (s, d, True); heapq.heappush(fila, (k + h((a, b)), k, t))
        for j, q, d, tp in G.viz(n):
            if j >> 20 != i or tp != 0: continue
            _, a, b = G.pos(j)
            if (a, b) == p or (a, b) in fixos: continue
            t = (p, j); k = c + q
            if k < dist.get(t, 1e9): dist[t] = k; ant[t] = (s, d, False); heapq.heappush(fila, (k + h(p), k, t))
    return None

class _Empurra:
    """Executa os lances olhando a tela a cada um: o meu tile e o da pedra."""
    def __init__(s, e, nome, lugar, pedra):
        s.e = e; s.nome = nome; s.mid = lugar.mapa; s.eu = lugar[1:3]; s.vir = lugar.virado; s.pedra = pedra; s.n = 0; s.vel = 2
    def olhar(s, dica, raio=2):
        s.t = s.e.tela(); o = olho.olhar(s.t, dica, raio); s.o = o
        if o.texto: _fim('texto', 'caixa de texto na tela')
        if o.lugar is None:
            if olho.caixa_luta(olho.codigo(s.t)): _fim('luta', 'tela de luta')
            return None
        andar._guardar(o.lugar); return o
    def tapado(s, t): return olho.Vista(s.t, s.o).ocupado(*t)
    def lance(s, d, empurra):
        return s.empurrar(d) if empurra else s.passo(d)
    def passo(s, d):
        """Um tile. True = fui; False = não saí do lugar."""
        para = (s.eu[0] + DIRS[d][0], s.eu[1] + DIRS[d][1]); n = s.n; sumiu = 0
        for k in range(26):
            s.e.segurar('B,' + d, n + 5); o = s.olhar(Lugar(s.mid, *para, d))
            if o is None:
                sumiu += 1; n = 3
                if sumiu > 12: s.esperar_mapa()
                continue
            l = o.lugar
            if l[1:3] == para:
                f = o.falta or 0; s.vel = 1 if f > 10 else 2 if f > 4 else s.vel; s.n = max(0, round(f / s.vel) - 1); s.eu = para; s.vir = d; return True
            if l[1:3] != s.eu: s.eu = l[1:3]; s.n = 0; _fora('fui parar em %s' % (s.eu,))
            n = 3 if k == 0 and s.vir != d else 0; s.vir = l.virado or s.vir
            if k > 2 and k % 6 == 0: s.e.rodar(8)                   # alguém passando ou campo travado
        return False
    def empurrar(s, d):
        """Pedra um tile para d; eu fico. True = foi; False = não andou."""
        dx, dy = DIRS[d]; velho = (s.eu[0] + dx, s.eu[1] + dy); novo = (velho[0] + dx, velho[1] + dy); n = s.n; sumiu = 0
        for k in range(7):
            if n == 0 and s.vir != d: n = 8                          # parado e virado para outro lado: 8 quadros só virando
            s.e.segurar('B,' + d, n + 1 + Q_VER); passou = 0
            while passou <= 8:                                       # a pedra saindo ainda tapa o tile velho: não solta nem conclui antes da hora
                o = s.olhar(Lugar(s.mid, *s.eu, d))
                if o is None:
                    sumiu += 1; s.e.rodar(8)
                    if sumiu > 12: s.esperar_mapa()
                    continue
                if o.lugar[1:3] != s.eu:                             # o empurrão começou tarde e emendou um passo: a pedra foi e eu entrei no tile dela
                    if o.lugar[1:3] == velho and s.tapado(novo) is not False: s.pedra = _PEDRA[s.nome] = novo
                    s.eu = o.lugar[1:3]; s.n = 0; _fora('andei para %s em vez de empurrar' % (s.eu,))
                a, b = s.tapado(velho), s.tapado(novo)
                if b and not a: s.pedra = _PEDRA[s.nome] = novo; s.vir = d; s.n = max(0, Q_PUXAO - Q_VER - 1 - passou); return True
                if a is False and passou >= 8: s.pedra = _PEDRA[s.nome] = novo; s.vir = d; s.n = 0; return True      # caiu no buraco
                s.e.segurar('B,' + d, 2); passou += 2
            s.vir = d; n = 0; s.e.rodar(10)                          # solta e deixa terminar o que tiver começado
            o = s.olhar(Lugar(s.mid, *s.eu, d))
            if o and s.tapado(velho) is False and s.tapado(novo): s.pedra = _PEDRA[s.nome] = novo; s.n = 0; return True
            if k == 0 and _FORCA[0] != s.mid or k == 3: s.ligar()    # na 4ª tentativa: talvez a memória do STRENGTH ligado estivesse errada
        return False
    def ligar(s):
        """STRENGTH: falar com a pedra e aceitar."""
        s.e.rodar(8); _enxugar()
        if not menus.campo(s.e, 'STRENGTH'): _fim('luta' if menus.motivo == 'luta' else 'preso', 'STRENGTH: ' + menus.motivo)
        _FORCA[0] = s.mid; s.n = 0
        for _ in range(20):
            if olho.caixa_texto(olho.codigo(s.e.tela())): s.e.rodar(4)
            else: break
    def esperar_mapa(s, maxq=900):
        """A tela deixou de ser o mapa: luta começando, texto, ou só um piscar. Se o mapa voltar, recomeça de onde estou."""
        q = s.e.quadros
        while s.e.quadros - q < maxq:
            s.e.rodar(8)
            if s.olhar(None, 4): _fora('a tela sumiu e voltou')
        _fim('preso', 'a tela não voltou para o mapa')

class _Fora(Exception): pass
def _fora(m): raise _Fora(m)

def _leva(mid, de, pedra, alvo, lances):
    """O roteiro, no papel, leva a pedra ao alvo sem bater em nada?"""
    G = mapas._grafos.setdefault((True, False, False, False), mapas._Grafo(True, False, False, False)); i = mapas._IDX[mid]; M = mapas.MAPAS[mid]; fixos = _fixos(mid, pedra)
    z = lambda x, y: 0 if int(M.alt[y, x]) == 15 else int(M.alt[y, x])
    n = G.no(i, *de, z(*de)); zp = z(*pedra); p = pedra
    for d, emp in lances:
        if p == alvo: break
        (dx, dy), (_, x, y) = DIRS[d], G.pos(n); q = (x + dx, y + dy)
        if emp:
            if q != p: return False
            p = (p[0] + dx, p[1] + dy)
            if not M.dentro(*p) or p in fixos or p in M.warps and p != alvo or G.entrar(i, *p, zp, d) is None: return False
        else:
            v = next((j for j, _, k, tp in G.viz(n) if k == d and tp == 0 and G.pos(j)[1:] == q), None)
            if v is None or q == p or q in fixos: return False
            n = v
    return p == alvo

def _procurar_pedra(e, nome, mid):
    """Onde está a pedra: o último tile em que a vi (senão o inicial), conferido na tela se estiver à vista. None = não está onde devia."""
    ini = rota.PEDRAS[nome]['pedra']; p = _PEDRA.get(nome, ini); t = e.tela(); o = olho.olhar(t, andar.ONDE)
    if not o.lugar or o.lugar.mapa != mid: return p
    v = olho.Vista(t, o)
    if v.ocupado(*p) is not False: return p
    M = mapas.MAPAS[mid]; fixos = _fixos(mid, ini) | {o.lugar[1:3]}     # errei por pouco? procura em volta
    perto = [(p[0] + dx, p[1] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0), (0, 2), (0, -2))]
    perto = [q for q in perto if M.dentro(*q) and M.col[q[1], q[0]] == 0 and q not in fixos and v.ocupado(*q)]
    if len(perto) == 1: _PEDRA[nome] = perto[0]; return perto[0]
    _PEDRA.pop(nome, None); return ini if p != ini and v.ocupado(*ini) is not False else None       # saí do mapa: ela voltou

def _recomecar(e, nome, op):
    """Sai do mapa pela passagem mais perto e volta: as pedras voltam ao lugar."""
    mid = rota.PEDRAS[nome]['de'][:2]; M = mapas.MAPAS[mid]; l = _onde(e)
    vizinhos = {w[0] for w in M.warps.values() if w and w[0] != mid}
    saidas = [(mapas.caminho(l, m, repel=True, vencidos=andar.VENCIDOS, ausentes=andar.AUSENTES, presentes=andar.PRESENTES), m) for m in vizinhos]
    saidas = [((m == (3, 42) and nome != 'vr1', r.quadros), m) for r, m in saidas if r]      # a Rota 23 desfaz os interruptores: só em último caso
    if not saidas: _fim('preso', 'pedra fora do plano e sem saída por perto')
    _PEDRA.clear(); _FORCA[0] = None; _ir(e, min(saidas)[1], **op); _ir(e, tuple(rota.PEDRAS[nome]['de']), **op)

def aberta(nome):
    """A passagem que esse interruptor abre já foi vista aberta?"""
    if nome not in BARREIRAS: return False
    mid, ts = BARREIRAS[nome]; i = mapas._IDX[mid]; return all(mapas.MUDA.get((i,) + t) == 0 for t in ts)

@_funcao
def pedras(e, nome, roteiro=True, **op):
    """Leva a pedra rota.PEDRAS[nome] ao alvo. Segue o roteiro; se a pedra ou eu sairmos dele, recalcula de onde estamos; sem solução, sai e volta."""
    P = rota.PEDRAS[nome]; mid = P['de'][:2]; de, alvo = P['de'][2:], P['alvo']; op.setdefault('repel', False); tentou = 0
    buraco = int(mapas.MAPAS[mid].beh[alvo[1], alvo[0]]) == 0x66
    if aberta(nome): return
    if nome in BARREIRAS:                                           # até o interruptor, a passagem dele está fechada
        for t in BARREIRAS[nome][1]: mapas.mudar(BARREIRAS[nome][0], *t, 1)
    l = _onde(e)
    if l.mapa != mid:
        _PEDRA.clear(); _FORCA[0] = None; _ir(e, (mid,) + de, **op); l = _onde(e)
    while tentou < 4:
        pedra = _procurar_pedra(e, nome, mid)
        if pedra == alvo: break
        if pedra is None and buraco: _ir(e, mapas.MAPAS[mid].warps[alvo][0], **op); return        # já caiu: é só descer atrás dela
        if pedra is None: _recomecar(e, nome, op); l = _onde(e); tentou += 1; continue
        inicial = pedra == P['pedra']; seguir = roteiro and inicial and tentou == 0
        if seguir and l[1:3] != de:
            _ir(e, (mid,) + de, **op); l = _onde(e)
            if _procurar_pedra(e, nome, mid) != pedra: continue
        lances = _teclas(P['teclas']) if seguir else None
        if lances is None or not _leva(mid, de, pedra, alvo, lances): lances = planejar_pedra(mid, l[1:3], pedra, alvo, P['pedra'])
        if lances is None:
            if inicial: _fim('preso', 'sem solução para a pedra em %s' % (pedra,))
            _recomecar(e, nome, op); l = _onde(e); tentou += 1; continue
        x = _Empurra(e, nome, l, pedra)
        try:
            for k, (d, emp) in enumerate(lances):
                if x.pedra == alvo and not buraco: break
                if x.pedra == alvo: return _cair(e, mid, alvo, d)
                if not x.lance(d, emp): _fora('não consegui %s em %s' % ('empurrar para ' + d if emp else 'andar para ' + d, x.eu))
            if x.pedra == alvo: break
        except _Fora as f:
            tentou += 1; andar._guardar(None); global motivo; motivo = str(f); e.rodar(8); l = _onde(e)
    if _PEDRA.get(nome) != alvo: _fim('preso', 'a pedra não chegou: ' + motivo)
    e.rodar(40)                                                     # o interruptor abre a passagem e só depois devolve o controle
    for _ in range(30):
        if andar.localizar(e): break
        e.rodar(8)
    if nome in BARREIRAS:
        for t in BARREIRAS[nome][1]: mapas.mudar(BARREIRAS[nome][0], *t, 0)

def _cair(e, mid, alvo, d):
    """Anda para dentro do buraco em que a pedra caiu e espera o andar de baixo."""
    dest = mapas.MAPAS[mid].warps[alvo]
    for _ in range(60):
        e.segurar('B,' + d, 8); o = olho.olhar(e.tela(), Lugar(*dest, None), 4)
        if o.lugar and o.lugar.mapa == dest[0]:
            _PEDRA.clear(); _FORCA[0] = None; andar._guardar(o.lugar)
            for _ in range(12):                                     # termina de cair
                e.rodar(8); l = andar.localizar(e)
                if l and l.mapa == dest[0]: return
    _fim('preso', 'não caí no buraco')


# ================================================================== lixeiras de Vermilion
_LIXO = {'primeira': None, 'vazias': set()}

def _vizinhas(l): return [v for v in rota.LIXEIRAS['latas'] if abs(v[0] - l[0]) + abs(v[1] - l[1]) == 2]

def _tempos(mid, tiles, ini, dir0):
    """Quadros a pé (16 por tile, 8 para virar parado) de (ini, dir0) até cada (tile, direção)."""
    dist = {(ini, dir0): 0}; fila = [(0, ini, dir0, True)]; out = {}
    while fila:
        c, t, d, parado = heapq.heappop(fila)
        if c > dist.get((t, d), 1e9): continue
        for k, (dx, dy) in DIRS.items():
            v = c + (8 if k != d else 0)
            if v < out.get((t, k), 1e9): out[(t, k)] = v
            q = (t[0] + dx, t[1] + dy); w = c + 16 + (8 if parado and k != d else 0)
            if q in tiles and w < dist.get((q, k), 1e9): dist[(q, k)] = w; heapq.heappush(fila, (w, q, k, False))
    return out

def _varredura(mid, l, alvos, largura=120, parados=()):
    """Ordem de visita que minimiza a espera média até achar a lata certa (todas igualmente prováveis): (lata, tile, direção) da primeira."""
    M = mapas.MAPAS[mid]; gente = {(o['x'], o['y']) for o in M.objetos if o['mov'] in mapas.FICAM or o['gfx'] in mapas.DUROS}
    tiles = {(x, y) for y in range(M.h) for x in range(M.w) if M.col[y, x] == 0 and (x, y) not in gente and (x, y) not in parados} | {l[1:3]}
    nos = [(v, t[1:3], d) for v in alvos for t, d in mapas.ao_lado(mid, *v) if t[1:3] in tiles]; T = {}
    def tempo(de):
        if de not in T: T[de] = _tempos(mid, tiles, *de)
        return T[de]
    feixe = [(0, 0, (l[1:3], l.virado or 'Down'), frozenset(), None)]           # soma das esperas, relógio, onde estou, latas vistas, 1ª escolha
    for _ in alvos:
        novo = {}
        for soma, rel, de, vistas, prim in feixe:
            tt = tempo(de)
            for v, t, d in nos:
                if v in vistas or (t, d) not in tt: continue
                r = rel + tt[(t, d)] + 48; z = (vistas | {v}, t, d); x = (soma + r, r, (t, d), z[0], prim or (v, t, d))
                if z not in novo or x[0] < novo[z][0]: novo[z] = x
        if not novo: break
        feixe = heapq.nsmallest(largura, novo.values(), key=lambda x: (x[0], x[1]))
    return feixe[0][4]

@_funcao
def lixeiras(e, **op):
    """Acha a 1ª trava (qualquer lata) e depois a 2ª (vizinha dela). Errar a 2ª fecha tudo e sorteia de novo."""
    L = rota.LIXEIRAS; mid = L['mapa']; m = _LIXO; parados = set(); saidas = 0             # parados: treinador vencido que ficou no meio das latas
    if _onde(e).mapa != mid: m['primeira'] = None; m['vazias'] = set(); _ir(e, mid, **op)
    for _ in range(400):
        l = _onde(e); alvos = [v for v in (_vizinhas(m['primeira']) if m['primeira'] else L['latas']) if v not in m['vazias']]
        if not alvos: m['primeira'] = None; m['vazias'] = set(); continue
        p = _varredura(mid, l, alvos, parados=parados)
        if p is None:                                               # cercado: sai do ginásio e volta, que cada um reaparece no seu lugar (as latas são sorteadas de novo)
            if saidas > 2: _fim('preso', 'sem caminho até as latas')
            saidas += 1; parados = set(); m['primeira'] = None; m['vazias'] = set(); andar.FIXOS.clear()
            _ir(e, sorted({w[0] for w in mapas.MAPAS[mid].warps.values() if w and w[0] != mid})[0], **op); _ir(e, mid, **op); continue
        v, t, d = p; r = andar.ir(e, (mid,) + t, virado=d, evitar=[(mid,) + x for x in parados], **op)
        if r != 'chegou':
            q = re.search(r'parado no caminho em \(\((\d+), (\d+)\), (\d+), (\d+)\)', andar.ULTIMO.get('motivo') or ''); q = q and tuple(map(int, q.groups()))
            if r == 'preso' and q and q[:2] == mid and q[2:] not in parados: parados.add(q[2:]); continue           # vou por outro lado ou pego a lata por outro tile
            _fim(r, 'andar: %s' % (andar.ULTIMO.get('motivo') or r))
        txt = _conversa(e)
        if L['abriu'] in txt:
            m['primeira'] = None; m['vazias'] = set()
            for x in (4, 5, 6):
                for y in (6, 7): mapas.mudar(mid, x, y, 0)
            return
        if L['primeira'] in txt: m['primeira'] = v; m['vazias'] = {v}
        elif L['errou'] in txt: m['primeira'] = None; m['vazias'] = set()
        elif L['nada'] in txt: m['vazias'].add(v)
        elif not txt: _fim('preso', 'a lata %s não respondeu' % (v,))
        else: _fim('texto', txt)
    _fim('preso', 'lixeiras demais')


# ================================================================== quiz de Cinnabar
PORTAS_QUIZ = [((26, 9), (27, 9)), ((17, 9), (18, 9)), ((17, 16), (18, 16)), ((11, 22), (11, 23)), ((5, 17), (6, 17)), ((5, 9), (6, 9))]      # a que cada máquina abre

@_funcao
def quiz(e, destino=(12, 0, 5, 5), **op):
    """Responde às seis máquinas, na ordem, e vai até `destino` (em frente ao Blaine). Porta que já se vê aberta não é perguntada."""
    Q = rota.QUIZ; mid = Q['mapa']; i = mapas._IDX[mid]
    if _onde(e).mapa != mid: _ir(e, mid, **op)
    def aberta(k):
        t = e.tela(); o = olho.olhar(t, andar.ONDE)
        if o.lugar:
            for q, c in olho.mudancas(t, o).items():
                if any(q in p for p in PORTAS_QUIZ): mapas.mudar(mid, *q, c)
        return all(mapas.MUDA.get((i,) + q) == 0 for q in PORTAS_QUIZ[k])
    for k, ((x, y), r) in enumerate(Q['maquinas']):
        if aberta(k): continue
        if not mapas.caminho(_onde(e), [t for t, _ in mapas.ao_lado(mid, x, y)], lutas='indiferente', repel=True): continue      # já passei dela
        _encostar(e, (mid, x, y), **op)
        if aberta(k): continue
        t = _conversa(e, {'': r})
        if not t: _fim('preso', 'a máquina %s não respondeu' % ((x, y),))
        for q in PORTAS_QUIZ[k]: mapas.mudar(mid, *q, 0)
    _ir(e, destino, **op)


# ================================================================== Mansão de Cinnabar
ESTATUAS = [(1, 59, 5, 5), (1, 60, 2, 16), (1, 61, 12, 5), (1, 62, 24, 29), (1, 62, 27, 5)]
# portas por andar, em blocos (x, y, largura, altura): as que fecham e as que abrem quando os interruptores são trocados (tirado do script do jogo)
_BLOCOS = {(1, 59): ([(31, 18, 3, 2)], [(22, 10, 3, 2), (27, 25, 3, 2), (32, 25, 3, 2)]), (1, 60): ([(12, 6, 1, 3)], [(24, 14, 3, 2), (10, 30, 1, 3)]),
           (1, 61): ([(21, 6, 1, 3)], [(17, 11, 3, 2)]), (1, 62): ([(33, 20, 3, 2), (16, 28, 1, 3)], [(12, 10, 1, 3), (20, 22, 3, 2)])}
PORTAS_MANSAO = {m: {(x + i, y + j): ab for bl, ab in ((f, (0, 1)), (a, (1, 0))) for x, y, w, h in bl for i in range(w) for j in range(h)} for m, (f, a) in _BLOCOS.items()}
_MANSAO = {'par': 0}

def _por_paridade(par):
    for mid, ts in PORTAS_MANSAO.items():
        for (x, y), (a, b) in ts.items(): mapas.mudar(mid, x, y, (a, b)[par])

def _ver_paridade(e):
    """Confere na tela qual estado as portas visíveis mostram."""
    t = e.tela(); o = olho.olhar(t, andar.ONDE)
    if not o.lugar: return
    v = [0, 0]
    for q, c in olho.mudancas(t, o).items():
        p = PORTAS_MANSAO.get(o.cam[0], {}).get(q)
        if p and p[0] != p[1]: v[p.index(c)] += 1
    if v[0] != v[1]: _MANSAO['par'] = int(v[1] > v[0])

def plano_mansao(origem, destino, par, **op):
    """Quais estátuas tocar, na ordem, para o caminho mais rápido: lista de estátuas (mapa, x, y), ou None."""
    fila = [(0, 0, tuple(origem)[:3], par, ())]; vistos = set(); n = 0; guardado = dict(mapas.MUDA)
    try:
        while fila:
            c, _, l, p, tocadas = heapq.heappop(fila)
            if l == 'fim': return list(tocadas)
            if (l, p) in vistos or len(tocadas) > 5: continue
            vistos.add((l, p)); _por_paridade(p); r = mapas.caminho(l, destino, **op)
            if r is not None: n += 1; heapq.heappush(fila, (c + r.custo, n, 'fim', p, tocadas))
            for s in ESTATUAS:
                lados = [t for t, _ in mapas.ao_lado(s[:2], *s[2:])]
                r = mapas.caminho(l, lados, **op) if lados and l not in lados else None
                if r is None and l not in lados: continue
                n += 1; heapq.heappush(fila, (c + (r.custo if r else 0) + 260, n, r.passos[-1].para if r and r.passos else l, 1 - p, tocadas + (s,)))
    finally:
        mapas.MUDA.clear(); mapas.MUDA.update(guardado); mapas._grafos.clear()
    return None

@_funcao
def mansao(e, destino=None, **op):
    """Chega a `destino` (mapa, x, y) dentro da Mansão, tocando as estátuas necessárias. Sem destino: fica virado para a SECRET KEY.
    Se uma porta não estiver como eu supunha, olha as que estão à vista e refaz o plano."""
    quer = {k: op[k] for k in ('repel', 'lutas') if k in op}; chave = ((1, 62), 5, 7); trocas = 0
    fim = destino if destino else [t for t, _ in mapas.ao_lado(*chave)]
    for _ in range(12):
        l = _onde(e)
        if l.mapa not in PORTAS_MANSAO: _ir(e, (1, 59), **op); _MANSAO['par'] = 0; continue
        _ver_paridade(e); par = _MANSAO['par']; _por_paridade(par)
        plano = plano_mansao(l, fim, par, vencidos=andar.VENCIDOS, ausentes=andar.AUSENTES, presentes=andar.PRESENTES, **quer); _por_paridade(par)
        if plano is None: _fim('preso', 'sem combinação de estátuas que chegue')
        try:
            if not plano:
                _ir(e, fim, **op) if destino else _encostar(e, chave, **op); return
            _encostar(e, (plano[0][:2],) + plano[0][2:], **op)
        except Parou as p:
            _ver_paridade(e)
            if p.args[0] != 'preso' or _MANSAO['par'] == par or trocas > 2: raise
            trocas += 1; continue
        t = _conversa(e, {'switch': 'sim', 'press': 'sim'})
        if 'press' in t: _MANSAO['par'] ^= 1
        else: _fim('preso', 'a estátua %s não respondeu: %r' % (plano[0], t))
    _fim('preso', 'estátuas demais')


# ================================================================== portas de cartão da Silph
SILPH = [m for m, M in mapas.MAPAS.items() if m[0] == 1 and 47 <= m[1] <= 57]
PORTAS_SILPH = {m: {(p[0], p[1]) for p in mapas.MAPAS[m].placas if p[1] > 1 and (p[0], p[1]) not in ((28, 11), (30, 13), (25, 15))} for m in SILPH}

@_funcao
def ir(e, destino, cartao=True, **op):
    """andar.ir que abre as portas de cartão do caminho (A na porta, com a CARD KEY). Fora da Silph é igual a andar.ir."""
    dentro = {k: op[k] for k in ('repel', 'lutas', 'surf', 'cortar') if k in op}
    for _ in range(12):
        l = _onde(e)
        if l.mapa in PORTAS_SILPH and not cartao:                    # sem a CARD KEY toda porta que não vi aberta está fechada
            for m, ts in PORTAS_SILPH.items():
                for t in ts:
                    if mapas.MUDA.get((mapas._IDX[m],) + t) != 0: mapas.mudar(m, *t, 1)
        if l.mapa not in PORTAS_SILPH or not cartao: _ir(e, destino, **op); return
        fechadas = {}                                               # as que não sei se estão abertas entram no plano com o custo de abrir
        for m, ts in PORTAS_SILPH.items():
            i = mapas._IDX[m]
            for t in ts:
                if mapas.MUDA.get((i,) + t) != 0: fechadas[(m,) + t] = mapas.MUDA.pop((i,) + t, None)
        mapas._grafos.clear()
        r = mapas.caminho(l, destino, vencidos=andar.VENCIDOS, ausentes=andar.AUSENTES, presentes=andar.PRESENTES, **dentro)
        for (m, x, y), c in fechadas.items():
            if c is not None: mapas.MUDA[(mapas._IDX[m], x, y)] = c
        mapas._grafos.clear()
        if r is None: _fim('preso', 'sem caminho nem abrindo as portas')
        k = next((k for k, p in enumerate(r.passos) if p.para in fechadas), None)
        if k is None: _ir(e, destino, **op); return
        p = r.passos[k]
        if l[:3] != p.de: _ir(e, p.de, **op)
        _abrir(e, p, op)
    _fim('preso', 'portas demais')

def _abrir(e, p, op):
    """Porta de cartão em p.para, eu em p.de: vira, vê se já está aberta, aperta A."""
    m, x, y = p.para; _ir(e, p.de, virado=p.tecla, **op); t = e.tela(); o = olho.olhar(t, Lugar(*p.de, p.tecla))
    vis = {q: c for q, c in olho.mudancas(t, o).items() if q in PORTAS_SILPH[m]} if o.lugar else {}
    bloco = [q for q in PORTAS_SILPH[m] if abs(q[0] - x) <= 1 and abs(q[1] - y) <= 1]
    if vis.get((x, y)) != 0:
        txt = _conversa(e)
        if 'opened' not in txt and txt: _fim('preso', 'a porta não abriu: ' + txt)
    for q in bloco: mapas.mudar(m, *q, 0)


# ================================================================== elevadores
def _linha(txt): return ''.join(c for c in txt.upper() if c.isalnum())

@_funcao
def elevador(e, painel, andar_, **op):
    """painel = (g, n, x, y) da parede com os botões; andar_ = 'B4F', '5F'... Entra (se preciso), escolhe e sai pela porta."""
    mid = tuple(painel[:2]); x, y = painel[2:]; o = olho.olhar(e.tela(), andar.ONDE)
    if o.lugar is None and o.empates:                               # os elevadores são todos iguais: se já estou dentro de um, é este
        l = next((c for c in o.empates if c.mapa == mid), None)
        if l: andar._guardar(l)
    if _onde(e).mapa != mid: _ir(e, mid, **op)
    destinos = {_andar_de(m): (m, t) for m, M in mapas.MAPAS.items() for t, w in M.warps.items() if w and w[0] == mid}
    if _linha(andar_) not in destinos: _fim('preso', '%s não está entre %s' % (andar_, sorted(destinos)))
    dm, dt = destinos[_linha(andar_)]
    _encostar(e, (mid, x, y), **op); _enxugar(); menus.falas.append('')
    if not menus.falar(e): _fim('preso', 'o painel não respondeu')
    if not _escolher_andar(e, andar_): _fim('preso', 'menu do elevador: ' + menus.motivo)
    menus.avancar_texto(e, (), 1500)
    M = mapas.MAPAS[mid]; porta = [t for t in M.warps if int(M.beh[t[1], t[0]]) == 0x65]; l = _onde(e)      # 0x65 = tapete de saída para baixo
    r = mapas.caminho(l, [(mid,) + t for t in porta], repel=True)
    if r is None: _fim('preso', 'sem caminho até a porta do elevador')
    if r.passos: _ir(e, r.passos[-1].para, **op)
    for k in range(120):                                            # empurra a porta de baixo até aparecer o andar
        e.segurar('Down', 8); o = olho.olhar(e.tela(), Lugar(dm, *dt, None), 3); l = o.lugar
        if l is None and o.empates: l = next((c for c in o.empates if c.mapa == dm), None)
        if l and l.mapa == dm:
            andar._guardar(l); e.rodar(16); andar.localizar(e, l); return
    _fim('preso', 'saí do elevador num lugar inesperado')

def _andar_de(m):
    """'ROCKET HIDEOUT B1F' -> 'B1F'; 'SILPH CO. 5F' -> '5F'"""
    return _linha(mapas.MAPAS[m].nome.split()[-1])

def _num_andar(t):
    """'11F' -> 11, 'B4F' -> -4 (a setinha de "tem mais" às vezes tapa o F)."""
    m = re.match(r'(B?)(\d+)', _linha(t)); return (-1 if m.group(1) else 1) * int(m.group(2)) if m else None

def _escolher_andar(e, quer, maxq=900):
    """Leva a setinha até o andar e aperta A. A lista vai do mais alto ao mais baixo e rola."""
    q0 = e.quadros; alvo = _num_andar(quer)
    while e.quadros - q0 < maxq:
        m = ot.menu(ot.cor15(e.tela())); its = [_num_andar(t) for t in m.itens] if m else []
        if not m or m.cursor is None or m.cursor >= len(its) or its[m.cursor] is None: e.rodar(1); continue
        if its[m.cursor] == alvo: e.apertar('A', 2, 4); return True
        e.apertar('Up' if alvo > its[m.cursor] else 'Down', 2, 2)
    menus._falha('não achei o andar %s' % quer); return False
