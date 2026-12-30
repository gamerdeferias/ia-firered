"""Andar até um lugar em laço fechado: planeja na ROM (mapas.py), aperta, OLHA A TELA a cada tile (olho_mapa.py) e corrige.

    ir(e, destino, **op) -> 'chegou' | 'luta' | 'texto' | 'preso'
    encostar(e, (mapa, x, y), **op) -> idem; para ao lado do tile, virado para ele (falar com alguém, pegar item, ler placa)
    localizar(e, dica=None) -> Lugar | None      onde estou agora (guarda em ONDE)

Ritmo do jogo (medido): o direcional só é lido quando um passo termina; correndo cada tile leva 8 quadros, andando 16. Por isso cada
comando cobre exatamente um tile e muda de direção sem parar: a tela é vista com o passo pela metade, quando ainda dá para escolher o próximo.
Depois de 'luta' ou 'texto' quem chamou resolve e chama ir() de novo com o mesmo destino. ULTIMO explica o último resultado.
"""
import mapas, olho_mapa as olho
from mapas import DIRS
from olho_mapa import Lugar

ONDE = None                      # último Lugar visto: é a dica da próxima olhada
CENTRO = None                    # último Centro Pokémon em que entrei: para onde se volta depois de desmaiar
ULTIMO = {}                      # resultado do último ir(): motivo, quadros, previsto, passos, olhadas, replanos
AUSENTES, PRESENTES = set(), set()   # (mapa, id) de objetos vistos fora / no lugar
FIXOS = {}                       # tile -> quadro em que vi alguém parado nele, tapando o caminho
BARRADOS = {}                    # (tile, tecla) -> quadro em que o jogo não deixou passar (vale por ESQUECE quadros)
ESQUECE = 20000
VENCIDOS = set()                 # (mapa, id) de treinadores já vencidos (quem ganha a luta registra aqui)
PASSES = set()                   # 'bici' e 'cha': o que já deixa cruzar as portarias da Cycling Road e de Saffron
CORRE = [True]                   # vira False se a tela mostrar que B não faz correr (ainda sem os tênis)
VEL_BICI = 8 / 3                 # pixels por quadro da bicicleta (6 quadros por tile)
_ATE_OLHAR = 4                   # quadros depois do começo do passo em que olho (metade do tile, correndo)


def esquecer():
    """Zera o que foi aprendido andando (jogo novo ou outro save)."""
    global ONDE, CENTRO
    ONDE = CENTRO = None; AUSENTES.clear(); PRESENTES.clear(); BARRADOS.clear(); VENCIDOS.clear(); PASSES.clear(); CORRE[0] = True
    mapas.MUDA.clear(); mapas._grafos.clear()

def esquecer_portas(mid=None):
    """Depois de mexer num interruptor (Mansion, Silph, Victory Road): esquece as barreiras vistas nesse mapa (ou em todos)."""
    for ch in [k for k in mapas.MUDA if mid is None or mapas._MID[k[0]] == mid]: del mapas.MUDA[ch]
    BARRADOS.clear(); mapas._grafos.clear()

def _olha(e, dica, raio=2):
    t = e.tela(); return t, olho.olhar(t, dica, raio)

def _e_centro(mid):
    M = mapas.MAPAS[mid]; return M.layout_id == mapas.MAPAS[(5, 4)].layout_id

def _guardar(l):
    global ONDE, CENTRO
    if l is None: return
    if _e_centro(l.mapa): CENTRO = l.mapa
    if ONDE is not None and ONDE.mapa != l.mapa:                   # trocou de mapa: árvores cortadas e pedras quebradas/empurradas voltam
        AUSENTES.difference_update([(m, i) for m, i in AUSENTES if m != l.mapa and any(o['id'] == i and o['gfx'] in (95, 96, 97) for o in mapas.MAPAS[m].objetos)])
    ONDE = l

def localizar(e, dica=None):
    """Lugar atual, ou None (não é o mapa, ou há empate que nem a dica nem o último Centro Pokémon resolvem)."""
    t = e.tela(); o = olho.olhar(t, dica or ONDE)
    if o.lugar is None and o.empates and CENTRO:                   # voltou desmaiado: todos os Centros são iguais, mas só se volta para o último
        c = [l for l in o.empates if l.mapa == CENTRO]
        if len(c) == 1: o.lugar = c[0]
    _guardar(o.lugar); return o.lugar


class _Fim(Exception):
    pass

class _Andar:
    def __init__(s, e, destino, op):
        s.e = e; s.destino = destino; s.op = op; s.lutas = op.get('lutas', 'evitar'); s.correr = op.get('correr', True); s.bici = op.get('bici', False); s.montado = False
        s.q0 = e.quadros; s.olhadas = s.replanos = 0; s.previsto = None; s.l = None; s.o = None; s.v = None; s.falta = 0; s.parado = True; s.rota = None; s.i = 0
        s.limite = op.get('limite', 60 * 60 * 5); s.lento = s.esperas = 0; s.esperado = None; s.falhas = {}
    # ---------------- olhar
    def ver(s, dica=None, raio=2):
        """Olha a tela e atualiza lugar/falta. Devolve True se está no mapa. Interrompe (levanta _Fim) em texto ou luta."""
        if s.e.quadros - s.q0 > s.limite: s.fim('preso', 'passou do limite de quadros')
        t, o = _olha(s.e, dica or s.l or ONDE, raio); s.olhadas += 1; s.tela = t; s.o = o; s.v = None
        if o.texto and (o.lugar or o.empates): _guardar(o.lugar); s.fim('texto', 'caixa de texto na tela')
        if o.lugar is None and o.empates and s.l is not None:       # imagem repetida (corredor igual): vale o que os passos previam, se estiver entre os possíveis
            perto = [c for c in o.empates if c.mapa == s.l.mapa and abs(c.x - s.l.x) + abs(c.y - s.l.y) <= (0 if s.parado else 1)]
            alvo = [c for c in perto if s.esperado and c[:3] == s.esperado] or perto
            if not alvo and s.rota:                                # passou do ponto: algum dos possíveis está logo adiante no plano?
                adiante = {q.para for q in s.rota.passos[max(0, s.i - 1):s.i + 4]}; alvo = [c for c in o.empates if c[:3] in adiante]
            if len(alvo) == 1: o.lugar = alvo[0]
        if o.lugar is None: return False
        if s.bici: j = olho.jogador(olho.codigo(t)); s.montado = j[1] == 'bici' if j[0] else s.montado
        s.l = o.lugar; s.falta = o.falta if o.falta is not None else 0; _guardar(o.lugar); return True
    def vista(s):
        if s.v is None: s.v = olho.Vista(s.tela, s.o)
        return s.v
    def ocupado(s, t):
        """O tile (mapa, x, y) está ocupado na tela de agora? None = não dá para ver."""
        X = _para_mapa(t, s.o.cam[0]); return None if X is None else s.vista().ocupado(*X)
    def gente(s):
        out = []
        for x, y in s.vista().todos():
            n = olho._normal(s.o.cam[0], x, y)
            if n: out.append(n)
        return out
    def fim(s, r, motivo): s.r = r; s.motivo = motivo; raise _Fim()
    def tecla(s, d): return 'B,' + d if s.correr and not s.montado else d
    # ---------------- planejar
    def planejar(s, ocupados=()):
        o = s.op; s.replanos += 1; fx = [t for t, q in FIXOS.items() if 0 <= s.e.quadros - q < 3600 and t != s.l[:3]]      # quem ficou parado no caminho há pouco
        s.rota = mapas.caminho(s.l, s.destino, list(ocupados) + fx, o.get('evitar', ()), correr=s.correr and CORRE[0], surf=o.get('surf', False), cortar=o.get('cortar', False),
                               lutas=s.lutas, vencidos=VENCIDOS | set(o.get('vencidos', ())), repel=o.get('repel', False), bici=s.bici, ausentes=AUSENTES, presentes=PRESENTES, passes=PASSES | set(o.get('passes', ())), desvio=o.get('desvio', 900),
                               barrados=[k for k, q in BARRADOS.items() if 0 <= s.e.quadros - q < ESQUECE])
        if s.rota is None and fx: FIXOS.clear(); s.replanos -= 1; return s.planejar(ocupados)
        s.i = 0
        if s.rota is not None and s.previsto is None: s.previsto = s.rota.quadros
        return s.rota is not None
    def aprender(s):
        """Anota objetos parados que estão (ou não) onde a ROM diz e portas/barreiras mudadas. True se muda o plano."""
        mid = s.o.cam[0]; M = mapas.MAPAS[mid]; novo = False
        for ob in M.objetos:
            k = (mid, ob['id'])
            if ob['mov'] in mapas.FICAM and not ob['flag'] and ob['gfx'] not in mapas.DUROS and ob['tipo_treinador'] and mid == s.l.mapa:       # treinador que veio até mim fica onde parou: a casa dele está vazia
                r = s.vista().ocupado(ob['x'], ob['y'])
                if r and k in AUSENTES: AUSENTES.discard(k); novo = True
                elif r is False and k not in AUSENTES and (ob['x'], ob['y']) != (s.l.x, s.l.y) and s.saiu(mid, ob): AUSENTES.add(k); novo = True
                continue
            if ob['mov'] not in mapas.FICAM or not ob['flag'] and ob['gfx'] not in mapas.DUROS: continue
            if k in AUSENTES and k not in PRESENTES and M.id == mid and abs(ob['x'] - s.l.x) > 8: continue
            r = s.vista().ocupado(ob['x'], ob['y'])
            if r is None or (ob['x'], ob['y']) == (s.l.x, s.l.y): continue
            if r and k not in PRESENTES: PRESENTES.add(k); AUSENTES.discard(k); novo = novo or s.no_caminho((mid, ob['x'], ob['y']))
            elif not r and k not in AUSENTES: AUSENTES.add(k); PRESENTES.discard(k); novo = True
        if M.variantes and not s.o.escuro:
            for (x, y), c in olho.mudancas(s.tela, s.o).items():
                if mapas.mudar(mid, x, y, c): novo = True
        return novo
    def saiu(s, mid, ob):
        """Tem alguém parado fora de qualquer casa, na linha ou coluna deste treinador e perto? Então foi ele que andou."""
        casas = {(o['x'], o['y']) for o in mapas.MAPAS[mid].objetos}
        return any(t[0] == mid and t[1:] not in casas and t != s.l[:3] and (t[1] == ob['x'] or t[2] == ob['y']) and abs(t[1] - ob['x']) + abs(t[2] - ob['y']) <= 6 for t in s.gente())
    def no_caminho(s, t, n=999): return any(p.para == t for p in s.rota.passos[s.i:s.i + n]) if s.rota else False
    # ---------------- esperar
    def espera(s, n): s.e.rodar(n)
    def fora_do_mapa(s, maxq=900):
        """A tela deixou de ser o mapa: descobre se é luta, texto ou só transição. Volta quando o mapa reaparecer."""
        q = 0
        while q < maxq:
            cod = olho.codigo(s.tela)
            if olho.caixa_luta(cod): s.fim('luta', 'tela de luta')
            s.espera(8); q += 8
            if s.ver(raio=4): return True
            if s.o.escuro and s.o.empates and q >= 48:            # chão todo igual no escuro e perdi a conta dos passos: anda até onde o desenho muda
                s.desempatar(); return s.l is not None or s.ver(raio=4)
            if s.o.empates and s.l:                                # saiu por uma porta/escada sem querer: vale o lugar para onde ela leva
                L = {mapas.chegada(w)[:3] for (x, y), w in mapas.MAPAS[s.l.mapa].warps.items() if w and abs(x - s.l.x) + abs(y - s.l.y) <= 2} | {w for (x, y), w in mapas.MAPAS[s.l.mapa].warps.items() if w and abs(x - s.l.x) + abs(y - s.l.y) <= 2}
                c = [l for l in s.o.empates if l[:3] in L]
                if len(c) == 1: s.o.lugar = s.l = c[0]; s.falta = 0; _guardar(c[0]); return True
        s.fim('preso', 'a tela não voltou para o mapa')
    # ---------------- mover
    def quadros_ate_decidir(s, p):
        """Quadros até o jogo ler o direcional de novo, com o passo p em andamento e a tela de agora."""
        if s.parado: return 0
        if p.tipo == 'pular': prog = 32 - s.falta if s.l[:3] == p.para else 16 - s.falta; return max(0, 32 - prog - 1)
        return max(0, round(s.falta / s.vel) - 1)
    def desempatar(s):
        """Vários lugares com esta mesma imagem e nenhuma dica (programa reaberto): anda até onde eles deixam de ser iguais ou sai pela porta."""
        C = [l[:3] for l in s.o.empates]
        def imagem(m, x, y):
            G = olho.GRADES[(m, 0)]; a, b = 2 * (y + olho.MARGEM) - 9, 2 * (x + olho.MARGEM) - 14
            return G[max(0, a):a + 20, max(0, b):b + 30].tobytes()
        for _ in range(60):
            def livre(dx, dy): return all(mapas.MAPAS[m].dentro(x + dx, y + dy) and mapas.MAPAS[m].col[y + dy, x + dx] == 0 for m, x, y in C)
            ant = {(0, 0): None}; fila = [(0, 0)]; alvo = porta = pior = None
            while fila and alvo is None:                           # busca em volta: 1º lugar em que as imagens diferem, ou um tapete de saída comum a todos
                q = fila.pop(0)
                if q != (0, 0) and len({imagem(m, x + q[0], y + q[1]) for m, x, y in C}) > 1: alvo = q; break
                w = [(x + q[0], y + q[1]) in mapas.MAPAS[m].warps for m, x, y in C]
                if any(w):
                    if q != (0, 0) and 2 * sum(w) >= len(C):       # passagem comum: melhor a que dá em lugares diferentes (rua) que a que dá em lugares iguais (2º andar)
                        ds = {mapas.chegada(v)[:3] for v in (mapas.MAPAS[m].warps.get((x + q[0], y + q[1])) for m, x, y in C) if v}
                        if len({imagem(*v) for v in ds}) > 1: porta = porta or q
                        else: pior = pior or q
                    if q != (0, 0): continue
                for d, (dx, dy) in mapas.DIRS.items():
                    n = (q[0] + dx, q[1] + dy)
                    if n not in ant and livre(*n): ant[n] = (q, d); fila.append(n)
            q = fim = alvo or porta or pior
            if q is None: break
            while ant[q][0] != (0, 0): q = ant[q][0]
            d = ant[q][1]; dx, dy = mapas.DIRS[d]; vir = olho.jogador(olho.codigo(s.tela))[0]
            s.e.segurar(d, 4 if vir == d else 11); s.espera(20); s.l = None
            if fim == (dx, dy) and alvo is None:                   # pisei na passagem: escada leva sozinha; tapete só com Baixo
                pes = {mapas.chegada(mapas.MAPAS[m].warps[(x + dx, y + dy)])[:3] for m, x, y in C if mapas.MAPAS[m].warps.get((x + dx, y + dy))}
                for k in range(24):
                    if s.ver(None, 4) and (s.l[0] in {p[0] for p in pes} or s.l[0] not in {c[0] for c in C}): return True
                    L = {l[:3] for l in s.o.empates} & pes
                    if L and not s.o.lugar and k > 2: break
                    s.l = None; s.e.segurar('Down', 8); s.espera(8)
                C = list(L) or [l[:3] for l in s.o.empates] or C; s.espera(24); continue
            if s.ver(None, 4): return True
            L = [l[:3] for l in s.o.empates]; foi = [(m, x + dx, y + dy) for m, x, y in C if (m, x + dx, y + dy) in L]
            C = foi or [c for c in C if c in L] or L
            if len(C) == 1: s.l = s.o.lugar = olho.Lugar(*C[0], d); s.falta = 0; _guardar(s.l); return True
            if not C: s.fora_do_mapa(); return True
        s.fim('preso', 'não sei onde estou: %d lugares iguais' % len(C))
    def andar(s):
        s.esperado = None; s.l = ONDE; s.vel = s.vel_padrao(s.l.mapa if s.l else None)     # a dica desempata lugares iguais
        if not s.ver(raio=4):
            if s.o.empates: s.desempatar()
            else: s.fora_do_mapa()
        s.assentar(); atual = None                                 # atual = passo em andamento
        s.aprender()
        if s.chegou(): return s.fim('chegou', '')
        if not s.planejar(): s.fim('preso', 'sem caminho de %s até %s' % (s.l[:3], s.destino))
        parado_ha = 0
        while True:
            if s.i >= len(s.rota.passos): s.terminar(atual); continue
            p = s.rota.passos[s.i]
            if s.l[:3] != p.de:
                if not s.reencontrar(atual): continue
                p = s.rota.passos[s.i]
            if p.tipo == 'surf': s.acao(p, atual, 'surf'); atual = None; continue
            if p.tipo == 'cortar': s.acao(p, atual, 'cortar'); atual = None; continue
            if s.bici and not s.montado and s.montar(): atual = None; continue
            # alguém na frente nos próximos passos?
            if s.desviar(p, atual): continue
            n = s.quadros_ate_decidir(atual) if atual else 0 if s.l.virado in (p.tecla, None) else 1 if s.montado else 8      # parado e virado para outro lado: 8 quadros virando
            s.e.segurar(s.tecla(p.tecla), n + 1 + _ATE_OLHAR); antes = s.l, s.falta, n + 1 + _ATE_OLHAR
            s.esperado = p.para
            if p.tipo in ('porta', 'warp') and (p.de[1:] in mapas.MAPAS[p.de[0]].warps and mapas.MAPAS[p.de[0]].warps[p.de[1:]] is not None and int(mapas.MAPAS[p.de[0]].beh[p.de[2], p.de[1]]) in mapas.WARP_EMPURRAR or p.tipo == 'porta'):
                if s.atravessar(p): atual = s.atual; parado_ha = 0; continue
                atual = None; continue
            s.parado = False; ok = s.ver(Lugar(*p.de, p.tecla))
            if not ok:
                if p.tipo == 'warp' and s.atravessar(p): atual = s.atual; parado_ha = 0; continue
                s.fora_do_mapa(); s.assentar(); atual = None; continue
            if s.l[:3] == p.de and s.falta and atual and antes[0][:3] == p.de:      # o passo anterior ainda não acabou: ando mais devagar do que pensava
                v = (antes[1] - s.falta) / antes[2]; s.vel = VEL_BICI if v > 2.35 else 2 if v > 1.4 else 1; s.anotar_ritmo(atual); continue
            if s.l[:3] == p.de and s.falta == 0:                   # não saiu do lugar
                s.parado = True; atual = None; parado_ha += 1 + _ATE_OLHAR
                if parado_ha > 16: s.barrado(p); parado_ha = 0
                continue
            parado_ha = 0; atual = p; s.medir(p); s.passei(p.de)
            if p.tipo == 'warp':
                if s.atravessar(p): atual = s.atual; continue
                atual = None; continue
            if p.tipo == 'girar': s.girar(p); atual = None; continue
            if p.tipo == 'pular' or s.l[:3] == p.para: s.i += 1
            if s.aprender(): s.replanejar(atual)
    def vel_padrao(s, mid):
        """Pixels por quadro esperados neste mapa."""
        M = mapas.MAPAS.get(mid); return VEL_BICI if s.montado else 2 if s.correr and CORRE[0] and (M is None or M.corre) else 1
    def medir(s, p):
        """Olhei 4 quadros depois do começo do passo: se já andou meio tile, está correndo (ou de bicicleta)."""
        if p.tipo == 'pular': s.vel = 1; return
        prog = 16 - s.falta if s.l[:3] == p.para else s.falta
        if prog >= 7: s.vel = VEL_BICI if s.montado else 2; s.anotar_ritmo(p)
    def anotar_ritmo(s, p):
        """Três passos lentos onde daria para correr: ainda não tem os tênis."""
        if s.montado or not s.correr: return
        if s.vel >= 2: s.lento = 0; CORRE[0] = True
        elif p.quadros == mapas.Q_CORRER and p.tipo == 'andar':
            s.lento += 1
            if s.lento >= 3: CORRE[0] = False
    def replanejar(s, atual, ocupados=()):
        """Novo plano a partir do tile em que o passo atual termina."""
        l = s.l
        if atual and atual.tipo == 'pular': s.l = Lugar(*atual.para, atual.tecla)
        velho, i = s.rota, s.i; ok = s.planejar(ocupados); s.l = l
        if not ok: s.rota, s.i = velho, i
        return ok
    def passei(s, t):
        """Andei para fora de um tile vigiado por treinador que não vira para os lados e ele não me parou: já foi vencido."""
        for ob, v in mapas.treinadores(t[0]):
            if ob['mov'] in (7, 8, 9, 10) and ob['tipo_treinador'] == 1 and t[1:] in v and (t[0], ob['id']) not in AUSENTES and s.o.cam[0] == t[0] and s.vista().ocupado(ob['x'], ob['y']): VENCIDOS.add((t[0], ob['id']))
    def reencontrar(s, atual):
        """Não estou onde o plano dizia: procura o tile na rota; se não estiver nela, replaneja."""
        if atual and atual.tipo == 'pular' and s.l[:3] != atual.para:   # ainda no ar: completa o pulo
            s.e.segurar(s.tecla(s.rota.passos[s.i].tecla) if s.i < len(s.rota.passos) else 'B', 8); s.ver(Lugar(*atual.para, atual.tecla))
            if s.o.lugar is None: s.fora_do_mapa()
            return False
        for k in range(max(0, s.i - 3), min(len(s.rota.passos), s.i + 6)):
            if s.rota.passos[k].de == s.l[:3]: s.i = k; return True
        if s.falta: s.assentar()
        if s.chegou(): s.fim('chegou', '')
        if not s.planejar(): s.fim('preso', 'saí da rota e não há caminho de %s' % (s.l[:3],))
        return bool(s.rota.passos) and s.rota.passos[0].de == s.l[:3]
    def assentar(s, maxq=48):
        """Espera o passo em andamento terminar (sem apertar nada)."""
        for _ in range(maxq // 4):
            if not s.falta: break
            s.espera(max(1, min(8, (s.falta + 1) // 2)))
            if not s.ver(): s.fora_do_mapa()
        s.parado = True
    def chegou(s):
        d = mapas._tiles_destino(s.destino); return s.l[:3] in d or s.l.mapa in d
    def terminar(s, atual):
        """Último passo do plano já começou: espera acabar e confere."""
        s.assentar()
        if s.chegou(): s.fim('chegou', '')
        if not s.planejar(): s.fim('preso', 'terminei o plano em %s e não há caminho' % (s.l[:3],))
    # ---------------- gente no caminho
    def desviar(s, p, atual):
        """Alguém nos próximos 3 tiles do plano? Contorna se for barato, senão espera um pouco. True = replanejou ou esperou."""
        for k in range(s.i, min(s.i + 3, len(s.rota.passos))):
            q = s.rota.passos[k]
            if q.tipo not in ('andar', 'borda', 'pular'): break
            if q.para == s.l[:3] or not s.ocupado(q.para): continue
            g = [t for t in s.gente() if t != s.l[:3]]; resto = sum(x.quadros for x in s.rota.passos[s.i:]); velho, i = s.rota, s.i
            nova = s.replanejar(atual, g) if k > s.i or s.esperas % 8 == 0 else None      # sem caminho, a busca varre o mundo todo (~0,4 s): não repetir a cada espera
            if nova and s.rota.quadros <= resto + 100: s.esperas = 0; return False if s.rota.passos and s.rota.passos[0].de == s.l[:3] and not s.ocupado(s.rota.passos[0].para) else True
            if not nova or k > s.i: s.rota, s.i = velho, i
            if k > s.i: return False                               # ainda longe: segue e olha de novo no próximo tile
            s.esperas += 1
            if s.esperas > 14 and s.esperas % 8 == 1 and nova:                            # parado de vez (treinador vencido fica onde parou): lembra dele e contorna
                FIXOS[q.para if len(q.para) == 3 else (s.l.mapa,) + tuple(q.para)] = s.e.quadros
                if s.replanejar(atual, g): s.esperas = 0; return True
            if s.esperas > 40:
                s.fim('preso', 'alguém parado no caminho em %s' % (q.para,))
            s.rota, s.i = velho, i
            if atual: s.assentar()
            s.espera(8)
            if not s.ver(): s.fora_do_mapa()
            s.parado = True; return True
        s.esperas = 0; return False
    def barrado(s, p):
        """Apertei e não andei, sem ninguém visível na frente: campo travado (treinador me viu, script) ou passagem que o jogo não deixa."""
        for _ in range(16):
            s.espera(8)
            if not s.ver(): s.fora_do_mapa(); return
            if s.l[:3] != p.de: return
            if s.ocupado(p.para): return                           # apareceu alguém: desviar() resolve
            if _ == 1:
                s.e.segurar(s.tecla(p.tecla), 9)
                if not s.ver(): s.fora_do_mapa(); return
                if s.l[:3] != p.de or s.falta: s.parado = False; s.assentar(); return
        BARRADOS[(p.de, p.tecla)] = s.e.quadros
        if not s.planejar(): s.fim('preso', 'passagem bloqueada em %s para %s' % (p.de, p.tecla))
    # ---------------- portas, escadas, giros, Surf, Cut
    def atravessar(s, p, maxq=420):
        """O warp do passo p disparou: segura a direção do passo seguinte até ela valer do outro lado. True = segue o plano; s.atual = passo em andamento."""
        prox = s.rota.passos[s.i + 1] if s.i + 1 < len(s.rota.passos) else None; s.atual = None
        q = 0; quieto = 0; dica = Lugar(*p.para, None); outro = p.de[0] != p.para[0]
        ponta = mapas.MAPAS[p.de[0]].warps.get(p.de[1:]) or mapas.MAPAS[p.de[0]].warps.get((p.de[1] + DIRS[p.tecla][0], p.de[2] + DIRS[p.tecla][1]))
        while q < maxq:
            if prox and (q > 24 or s.o is None): s.e.segurar(s.tecla(prox.tecla), 4)
            else: s.espera(4)
            q += 4; t, o = _olha(s.e, dica, 3); s.olhadas += 1
            if o.texto and o.lugar: s.tela, s.o, s.l = t, o, o.lugar; _guardar(o.lugar); s.fim('texto', 'texto depois da porta')
            if o.lugar is None and not o.empates:
                if q > 200 and olho.caixa_luta(olho.codigo(t)): s.fim('luta', 'luta depois da porta')
                continue
            l = o.lugar or next((c for c in o.empates if c.mapa == p.para[0] and abs(c.x - p.para[1]) + abs(c.y - p.para[2]) <= 1), None)
            if l is None: continue
            if l.mapa == p.para[0] and (outro or abs(l.x - p.para[1]) + abs(l.y - p.para[2]) <= 2):
                s.tela, s.o, s.l, s.v = t, o, l, None; s.falta = o.falta or 0; _guardar(l)
                if l[:3] == p.para or prox and l[:3] == prox.para:
                    if prox and l[:3] == prox.para and l[:3] != p.para: s.i += 2; s.atual = prox; s.parado = False; s.vel = s.vel_padrao(l.mapa); return True
                    quieto = quieto + 4 if not s.falta else 0
                    if prox is None and quieto >= 24 or quieto >= 60 or prox and prox.tipo not in ('andar', 'borda') and quieto >= 24: s.i += 1; s.parado = True; return True
                elif ponta and l[:3] != ponta: s.assentar(); s.planejar() or s.fim('preso', 'sem caminho depois da porta'); return False
            elif q > 100 and l.mapa == p.de[0]:                    # não disparou
                s.tela, s.o, s.l, s.v = t, o, l, None; s.falta = o.falta or 0; s.assentar()
                s.falhas[p.de] = s.falhas.get(p.de, 0) + 1
                if s.falhas[p.de] >= 3: BARRADOS[(p.de, p.tecla)] = s.e.quadros
                s.planejar() or s.fim('preso', 'porta que não abre em %s' % (p.de,)); return False
        s.fim('preso', 'a porta em %s não terminou' % (p.de,))
    def girar(s, p):
        """Piso que carrega o jogador: espera parar."""
        ant = None; iguais = 0; dica = s.l
        for _ in range(150):
            s.espera(4)
            if not s.ver(raio=4): s.fora_do_mapa()
            iguais = iguais + 1 if s.l[:3] == ant and not s.falta else 0; ant = s.l[:3]
            if iguais >= 2: break
        s.parado = True
    def montar(s):
        """Monta na bicicleta (registrada no Select) quando ainda há chão pela frente neste mapa. True = apertou."""
        if not mapas.MAPAS[s.l.mapa].bici or olho.jogador(olho.codigo(s.tela))[1] == 'surf': return False
        n = 0
        for q in s.rota.passos[s.i:]:
            if q.para[0] != s.l.mapa and not mapas.MAPAS[q.para[0]].bici or q.tipo in ('surf', 'porta', 'warp'): break
            n += 1
        if n < 8: return False
        s.assentar(); s.e.apertar('Select', 2, 2)
        for _ in range(3):
            if olho.caixa_texto(olho.codigo(s.e.tela())):          # Select sem nada registrado abre um aviso: fecha e segue a pé
                for _ in range(4): s.e.apertar('B', 4, 12)
                break
            if not s.ver(): s.fora_do_mapa()
            if s.montado: s.vel = VEL_BICI; return True
            s.espera(4)
        s.bici = False; s.planejar(); return True                  # o Select não montou: segue a pé
    def acao(s, p, atual, qual):
        """Entrar no Surf ou cortar a árvore: vira, aperta A e confirma até a tela mostrar o resultado."""
        s.assentar(); nota = s.o.nota; livre = 0
        for _ in range(4):
            if s.l.virado == p.tecla: break
            s.e.apertar(p.tecla, 3, 16)
            if not s.ver(): s.fora_do_mapa()
        for k in range(80):
            if livre: s.espera(6)
            else: s.e.apertar('A', 4, 12)
            t, o = _olha(s.e, Lugar(*p.de, p.tecla), 2); s.olhadas += 1; s.tela, s.o, s.v = t, o, None; livre_antes, livre = livre, 0
            if olho.caixa_luta(olho.codigo(t)): s.fim('luta', 'luta')
            if o.lugar is None or o.texto: continue
            if qual == 'surf' and o.lugar[:3] == p.para:
                s.l = o.lugar; s.falta = o.falta or 0; s.assentar(); s.i += 1; return
            if qual == 'cortar' and o.nota > nota - 0.12 and s.ocupado(p.para) is False:      # (a faixa preta do Pokémon usando Cut derruba a nota)
                livre = livre_antes + 1
                if livre < 3: continue
                s.l = o.lugar; m, x, y = p.para
                AUSENTES.update((m, ob['id']) for ob in mapas.MAPAS[m].objetos if (ob['x'], ob['y']) == (x, y)); PRESENTES.difference_update(AUSENTES); s.planejar(); return
        s.fim('preso', 'não consegui %s em %s' % (qual, p.para))


def _para_mapa(t, mid):
    """Tile (mapa, x, y) em coordenadas do mapa mid (o próprio ou um vizinho de borda); None se não são ligados."""
    m, x, y = t
    if m == mid: return x, y
    M = mapas.MAPAS[mid]
    for d, off, vid in M.conexoes:
        if vid != m: continue
        V = mapas.MAPAS[vid]
        return (x + off, y + M.h) if d == 'Down' else (x + off, y - V.h) if d == 'Up' else (x - V.w, y + off) if d == 'Left' else (x + M.w, y + off)
    return None

def ir(e, destino, dica=None, **op):
    """Vai até destino = (mapa, x, y), um mapa inteiro (g, n) ou lista deles. Opções:
      dica: Lugar provável agora (senão usa ONDE)      virado: direção para terminar virado      correr=True (B)     bici=False (monta sozinho; precisa estar registrada no Select)
      surf, cortar: pode usar      lutas: 'evitar' | 'indiferente' | 'querer'      vencidos, evitar, repel, passes, desvio: ver mapas.caminho
      limite: máximo de quadros"""
    global ONDE, ULTIMO
    if dica is not None: ONDE = Lugar(*(tuple(dica) + (None,))[:4])
    virado = op.pop('virado', None); a = _Andar(e, destino, op); a.r = a.motivo = None
    try: a.andar()
    except _Fim: pass
    if a.r == 'chegou' and virado and a.l and a.l.virado != virado:
        for _ in range(6):                                          # 1 quadro só vira; com 2 ou mais ele já dá um passo se a casa estiver livre (medido)
            e.apertar(virado, 1, 11); t, o = _olha(e, a.l)
            if o.texto: a.r, a.motivo = 'texto', 'texto ao virar'; break
            if o.lugar: a.l = o.lugar; _guardar(o.lugar)
            if o.lugar and o.lugar.virado == virado: break
    ULTIMO = dict(resultado=a.r, motivo=a.motivo, lugar=a.l, quadros=e.quadros - a.q0, previsto=a.previsto, olhadas=a.olhadas, replanos=a.replanos)
    return a.r

def encostar(e, alvo, **op):
    """Vai até o lado do tile alvo = (mapa, x, y) (ou do outro lado do balcão) e vira para ele. Aí é só apertar A."""
    m, x, y = alvo; lados = dict(mapas.ao_lado(tuple(m), x, y))
    if not lados: return 'preso'
    if op.get('dica') is None and ONDE is None: localizar(e)
    r = ir(e, list(lados), **op); op.pop('dica', None)               # qualquer lado serve: quem anda escolhe o mais perto que não esteja ocupado
    if r != 'chegou' or ONDE is None or ONDE[:3] not in lados: return r
    return ir(e, ONDE[:3], virado=lados[ONDE[:3]], **op)
