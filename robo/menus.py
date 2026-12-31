"""Mãos nos menus: ações completas do FireRed, cada passo conferido PELA TELA. Só usa e.tela(), e.rodar(), e.apertar().

Todas devolvem True/False. Quando dá False, `menus.motivo` diz por quê e a tela fica onde parou (use fechar(e) para voltar ao mapa).
`menus.falas` guarda as últimas falas lidas (texto inteiro de cada caixa).

Regras que valem para o arquivo todo:
  - toque curto: 1 quadro apertado + 1 solto, e só depois de OLHAR a tela (o jogo aceita um toque novo a cada 2 quadros);
  - nunca aperta com pergunta desconhecida aberta: sem resposta combinada, devolve False;
  - TOSS, desistir de golpe e afins só com ordem explícita de quem chamou.

  andar pelo texto   avancar_texto(e, respostas=())      escolher(e, item)            fechar(e)
  começo do jogo     novo_jogo(e, nome, rival)           opcoes(e)                    dar_nome(e, nome)
  mundo              curar(e)  comprar(e, {item: n})     vender(e, {item: n})         salvar(e)      campo(e, 'SURF')   voar(e, cidade)
  bolsa e time       usar_item(e, item, alvo, golpe)     dar_item(e, item, alvo)      ensinar(e, mt, alvo, esquecer)
                     trocar_ordem(e, a, b)               registrar(e, item)           ver_time(e)    ver_bolsa(e, bolso)
  luta               proxima(e, diario)                  atacar(e, i, alvo)           trocar(e, i)   fugir(e)
                     capturar(e, bola, apelido)          aprender(e, i | None)        executar(e, decisao)
"""
import re, unicodedata
import olho_texto as ot, olho_luta as ol

falas = []; motivo = ''

# ---------- básico ----------
def _ver(e): return ot.cor15(e.tela())
def _toque(e, k, q=1, s=1): e.apertar(k, q, s)
def _falha(m):
    global motivo; motivo = m; return False
def _n(s):
    """Nome sem acento, espaço nem pontuação, para comparar 'Poké Ball', 'POKE BALL', 'PokeBall'."""
    s = unicodedata.normalize('NFD', s.replace('♂', 'M').replace('♀', 'F')); return re.sub(r'[^A-Z0-9]', '', s.upper())
def _anota(t):
    if not t: return
    if falas and (t.startswith(falas[-1]) or falas[-1] == t): falas[-1] = t                     # a mesma caixa, ainda sendo escrita
    else:
        falas.append(t)
        # não cortar aqui: várias funções guardam len(falas) e perderiam o texto lido; quem usa o módulo limpa a lista entre um passo e outro

def espera(e, cond, maxq=120, passo=1):
    """Deixa o jogo andar até cond(imagem de cores) dar algo verdadeiro. Devolve esse valor ou None."""
    q = e.quadros
    while True:
        r = cond(_ver(e))
        if r: return r
        if e.quadros - q >= maxq: return None
        e.rodar(passo)

def aperta_ate(e, k, cond, ainda=None, maxq=150, repete=10):
    """Um toque em k e espera cond. Se a tela continuar na mesma situação (ainda(c) verdadeiro) por `repete` quadros, o toque se perdeu: repete."""
    q = e.quadros; _toque(e, k); ult = e.quadros
    while e.quadros - q < maxq:
        c = _ver(e); r = cond(c)
        if r: return r
        if e.quadros - ult >= repete and ainda and ainda(c): _toque(e, k); ult = e.quadros
        else: e.rodar(1)
    return None

# ---------- listas ----------
def _indice(itens, alvo):
    if isinstance(alvo, int): return alvo if -len(itens) <= alvo < len(itens) else None
    v = [i for i, t in enumerate(itens) if _n(t) == _n(alvo)]
    return v[0] if v else None

def apontar(e, alvo, maxq=400, volta=False, regiao=None):
    """Leva a setinha até o item (texto ou índice) da lista que está na tela, sem apertar A. Devolve o Menu final ou None."""
    q = e.quadros; vazio = 0
    while e.quadros - q < maxq:
        m = ot.menu(_ver(e), regiao)
        if not m:
            vazio += 1
            if vazio > 40: _falha('sem lista na tela'); return None
            e.rodar(1); continue
        i = _indice(m.itens, alvo)
        if i is None: _falha('%r não está na lista %r' % (alvo, m.itens)); return None
        i %= len(m.itens)
        if i == m.cursor: return m
        d = i - m.cursor; k = 'Down' if d > 0 else 'Up'
        if volta and abs(d) > len(m.itens) / 2: k = 'Up' if d > 0 else 'Down'
        aperta_ate(e, k, lambda c: (lambda w: w and w.cursor != m.cursor)(ot.menu(c, regiao)), lambda c: True, 24, 8)
    _falha('a setinha não chegou em %r' % (alvo,)); return None

def escolher(e, alvo, volta=False, regiao=None):
    """Aponta e aperta A; espera a lista sumir ou mudar."""
    m = apontar(e, alvo, volta=volta, regiao=regiao)
    if not m: return False
    igual = lambda c: ot.menu(c, regiao) == m
    return bool(aperta_ate(e, 'A', lambda c: not igual(c), igual, 60, 12)) or _falha('A em %r não fez nada' % (alvo,))

# ---------- texto ----------
def _resposta(m, texto, resp):
    if isinstance(resp, dict):
        for k, v in resp.items():
            if _n(k) in _n(texto or ''): return v
        return None
    return resp.pop(0) if resp else None

def _item_da_resposta(m, r):
    if isinstance(r, str) and _n(r) in ('SIM', 'NAO', 'YES', 'NO') and [_n(t) for t in m.itens[:2]] == ['YES', 'NO']: return 0 if _n(r) in ('SIM', 'YES') else 1
    return r

def avancar_texto(e, respostas=(), maxq=4000, calma=8, ate=None, tecla='B', dentro=()):
    """Passa as falas até o mapa ficar livre. respostas: lista usada em ordem ('sim', 'nao', texto do item ou índice) ou dict
    {trecho da fala: resposta}. True = acabou; False = pergunta sem resposta, tela inesperada ou demorou demais.
    A 1 letra por quadro o texto não acelera: o ganho é apertar no quadro em que a setinha aparece.
    ate(c, cena) encerra antes (devolve o valor dele); dentro = cenas de menu em que é normal estar (só espera)."""
    resp = dict(respostas) if isinstance(respostas, dict) else [respostas] if isinstance(respostas, (str, int)) else list(respostas)
    q0 = e.quadros; nada = parado = 0; ant = None
    while e.quadros - q0 < maxq:
        c = _ver(e); k = ot.cena(c)
        if ate:
            r = ate(c, k)
            if r: return r
        cx = ot.caixa(c)
        if cx and k != 'luta':
            nada = 0; _anota(cx.texto); m = ot.menu(c)
            if m:
                r = _resposta(m, cx.texto, resp)
                if r is None: return _falha('pergunta sem resposta: %r %r' % (cx.texto, m.itens))
                if not escolher(e, _item_da_resposta(m, r)): return False
                ant = None; continue
            parado = parado + 1 if (cx.texto, cx.seta) == ant else 0; ant = (cx.texto, cx.seta)
            if cx.seta or '?' not in (cx.texto or '?') or parado > 24: _toque(e, tecla)      # com '?' na tela e sem setinha pode vir YES/NO: espera
            else: e.rodar(1)
        elif k in ('mapa', 'outra'):                                                                # 'outra' por muito tempo = mapa com névoa
            nada += 1 if k == 'mapa' else 0.1
            if nada > calma: return True
            e.rodar(1)
        elif k in ('preto', 'escuro', 'texto'): nada = 0; e.rodar(1)
        elif k in dentro: e.rodar(1)
        elif k == 'luta': return _falha('luta')
        else: return _falha('tela inesperada: ' + k)
    return _falha('texto não acabou')

def fechar(e, maxq=600):
    """Volta ao mapa apertando B (fecha menus; em YES/NO B é NO)."""
    q = e.quadros; livre = 0
    while e.quadros - q < maxq:
        c = _ver(e); k = ot.cena(c)
        if k == 'mapa':
            livre += 1
            if livre > 3: return True
            e.rodar(1); continue
        livre = 0
        if k in ('preto', 'escuro') or k == 'outra' and c[6, 26] != 2524: e.rodar(1)                 # 2524 = barra azul do mapa (TOWN MAP, FLY), que fecha com B
        elif k == 'luta': return _falha('luta')
        elif ot.sim_nao(c) and 'Stop trying' in ((ot.caixa(c) or ot.Caixa('', 0, 0, 0)).texto or ''): escolher(e, 'YES')      # desistir de ensinar o MT
        else: _toque(e, 'B', 1, 3)
    return _falha('não consegui fechar os menus')

# ---------- menu START ----------
def abrir_start(e, item=None):
    c = _ver(e)
    if ot.cena(c) != 'menu_start':
        if not aperta_ate(e, 'Start', lambda c: ot.cena(c) == 'menu_start' and ot.menu(c), lambda c: ot.cena(c) == 'mapa', 200, 20): return _falha('o menu START não abriu')
    return escolher(e, item, volta=True) if item else True

def _cena_firme(e, nome, extra=None, maxq=200):
    """Espera a cena abrir por inteiro (cores certas = acabou de clarear)."""
    return espera(e, lambda c: ot.cena(c) == nome and (extra is None or extra(c)), maxq)

# ---------- opções ----------
LINHAS_OP = ('TEXT SPEED', 'BATTLE SCENE', 'BATTLE STYLE', 'SOUND', 'BUTTON MODE', 'FRAME', 'CANCEL')
def ler_opcoes(tela):
    """Tela OPTION -> (dict nome: valor, linha selecionada) ou None."""
    c = tela if tela.ndim == 2 else ot.cor15(tela)
    if ot.cena(c) != 'opcoes': return None
    v = {}; sel = None
    for i, n in enumerate(LINHAS_OP):
        y = 58 + 13 * i; s = c[y + 1, 20] == ot.BRANCO; sel = i if s else sel
        ls = ot.ler_cor(c, *((32494, 28705) if s else (29324, 25600)), 'normal', (140, y - 1, 212, y + 13)); v[n] = ls[0].texto if len(ls) == 1 and ls[0].certo else None
    return v, sel

def opcoes(e, quer=None):
    """Deixa TEXT SPEED FAST, BATTLE SCENE OFF, BATTLE STYLE SET (ou o dict `quer`) e volta ao mapa."""
    quer = quer or {'TEXT SPEED': 'FAST', 'BATTLE SCENE': 'OFF', 'BATTLE STYLE': 'SET'}
    if not abrir_start(e, 'OPTION') or not _cena_firme(e, 'opcoes', ler_opcoes): return _falha('OPTION não abriu')
    q = e.quadros
    while e.quadros - q < 600:
        r = ler_opcoes(_ver(e))
        if not r or r[1] is None: e.rodar(1); continue
        falta = [i for i, n in enumerate(LINHAS_OP) if n in quer and r[0][n] != quer[n]]
        if not falta: break
        i = falta[0]; k = 'Right' if r[1] == i else 'Down' if i > r[1] else 'Up'
        aperta_ate(e, k, lambda c: (lambda w: w and w != r)(ler_opcoes(c)), lambda c: True, 20, 8)
    else: return _falha('não consegui ajustar as opções')
    if not aperta_ate(e, 'B', lambda c: ot.cena(c) in ('menu_start', 'mapa'), lambda c: ot.cena(c) == 'opcoes'): return _falha('OPTION não fechou')
    return fechar(e)

# ---------- teclado de nomes ----------
_LINHAS_TEC = {'maiuscula': ('ABCDEF .', 'GHIJKL ,', 'MNOPQRS ', 'TUVWXYZ '), 'minuscula': ('abcdef .', 'ghijkl ,', 'mnopqrs ', 'tuvwxyz ')}
_XS = (32, 44, 56, 88, 100, 112, 124, 155)                                                      # borda esquerda do colchete em cada coluna
_FUNDO_TEC = {16056: 'maiuscula', 27246: 'minuscula', 19181: 'simbolos'}
def _tec(c):
    """Teclado: (página, posição) com posição = (coluna, linha), 'ok' ou None (no meio do movimento)."""
    pg = _FUNDO_TEC.get(int(c[97, 145]))
    if pg in _LINHAS_TEC:
        for l in range(4):
            for k, x in enumerate(_XS):
                y = 84 + 16 * l; v = c[y, x]
                if v != c[97, 145] and v == c[y, x + 1] == c[y + 6, x] == c[y + 6, x + 1] == c[y + 6, x + 11] and c[y + 3, x] == c[97, 145]: return pg, (k, l)
    return pg, 'ok' if c[OK_Y, OK_X] == ot.BRANCO else None

COR_NOME = (12684, 27481); OK_Y, OK_X = 128, 200
def _escrito(c):
    """Nome já digitado (linha de cima do teclado)."""
    ls = ot.ler_cor(c, *COR_NOME, 'normal', (82, 48, 200, 64)); return ''.join(l.texto for l in ls).replace(' ', '')

def dar_nome(e, nome):
    """Com o teclado aberto: digita o nome (só letras e '.'), confere na tela e confirma. ~4 quadros por casa andada + 6 por letra + 90 de saída."""
    if not _cena_firme(e, 'teclado', lambda c: _tec(c)[1], 300): return _falha('teclado não abriu')
    for i, ch in enumerate(nome):
        pg = next((p for p, ls in _LINHAS_TEC.items() if any(ch in l for l in ls) and ch not in ' ,'), None)
        if not pg: return _falha('letra fora do teclado: %r' % ch)
        c = _ver(e)
        while _tec(c)[0] != pg:
            if not aperta_ate(e, 'Select', lambda w: _tec(w)[0] and _tec(w)[0] != _tec(c)[0] and (_tec(w)[1] or _tec(w)[0] == 'simbolos'), lambda w: _tec(w) == _tec(c), 120, 20): return _falha('não troquei de página')
            c = _ver(e)
        l = next(j for j, t in enumerate(_LINHAS_TEC[pg]) if ch in t); k = _LINHAS_TEC[pg][l].index(ch); q = e.quadros
        while e.quadros - q < 300:
            p = espera(e, lambda w: _tec(w)[1], 60)
            if p == (k, l): break
            if p is None or p == 'ok': return _falha('perdi o cursor do teclado')
            t = ('Down' if (l - p[1]) % 4 <= 2 else 'Up') if p[1] != l else 'Right' if k > p[0] else 'Left'
            aperta_ate(e, t, lambda w: _tec(w)[1] and _tec(w)[1] != p, lambda w: _tec(w)[1] == p, 30, 8)
        else: return _falha('não cheguei na letra %r' % ch)
        if not aperta_ate(e, 'A', lambda w: _escrito(w) == nome[:i + 1], lambda w: _escrito(w) == nome[:i], 60, 12): return _falha('a letra %r não entrou (%r)' % (ch, _escrito(_ver(e))))
    if _escrito(_ver(e)) != nome: return _falha('nome escrito errado')
    if not aperta_ate(e, 'Start', lambda w: _tec(w)[1] == 'ok' or ot.cena(w) != 'teclado', lambda w: True, 60, 12): return _falha('START não foi ao OK')
    return bool(aperta_ate(e, 'A', lambda w: ot.cena(w) != 'teclado', lambda w: _tec(w)[1] == 'ok', 120, 15)) or _falha('OK não fechou o teclado')

# ---------- jogo novo ----------
def novo_jogo(e, nome='A', rival='KAZ', menina=False):
    """Do console recém-ligado (sem jogo salvo) até o quarto, já podendo andar. Rival pela lista pronta (GREEN, GARY, KAZ, TORU) ou digitado.
    Havendo jogo salvo (tela com CONTINUE) devolve False sem escolher nada."""
    q = e.quadros; n = 0
    while ot.caixa(_ver(e)) is None:                                                                 # abertura, título, CONTROLS e as três páginas azuis: só A
        if e.quadros - q > 6000: return _falha('a fala do Oak não chegou')
        n += 1
        if n % 15 == 0 and any('CONTINUE' in l.texto for l in ot.ler_cor(ot.une(_ver(e)), 12684, 27481)): return _falha('já existe jogo salvo')
        _toque(e, 'A')
    lista = _n(rival) in ('GREEN', 'GARY', 'KAZ', 'TORU'); fim = {}
    resp = {'Are you a boy': 'GIRL' if menina else 'BOY', 'So your name is': 'sim', 'his name now': rival if lista else 'NEW NAME', 'was it': 'sim'}
    def ate(c, k):
        if k == 'teclado': return 'teclado'
        if falas and "Let's go!" in falas[-1] and k == 'preto': fim['preto'] = 1
        return 'fim' if fim and k == 'mapa' else None                                        # só quando o quarto acabou de clarear
    for vez in (nome, None if lista else rival):
        if vez is None: break
        if avancar_texto(e, resp, 9000, 1000, ate, 'A') != 'teclado': return _falha('não cheguei ao teclado: ' + motivo)
        if not dar_nome(e, vez): return False
    return avancar_texto(e, resp, 9000, 1000, ate, 'A') == 'fim' or _falha('não cheguei ao quarto: ' + motivo)

# ---------- Centro e loja (o jogador já está de frente para o balcão) ----------
def falar(e, maxq=60):
    """Aperta A virado para alguém/alguma coisa e espera a caixa abrir."""
    return bool(aperta_ate(e, 'A', lambda c: ot.caixa(c) is not None or ot.cena(c) not in ('mapa', 'outra'), lambda c: ot.cena(c) == 'mapa', maxq, 12)) or _falha('ninguém respondeu')

def curar(e):
    """Fala com a enfermeira, aceita e volta a andar. 637 quadros (medido)."""
    falas.append('')
    if ot.caixa(_ver(e)) is None and not falar(e): return False
    n = len(falas); ok = avancar_texto(e, {'heal your': 'sim', 'rest your': 'sim'}, 3000)
    return (ok and any('full health' in t for t in falas[max(0, n - 1):])) or _falha('a enfermeira não curou: ' + motivo)

def _linhas_lista(c, x=97, extra=198):
    """Lista de itens (loja ou bolsa): [(nome, número à direita ou None)], índice da setinha e se há mais para cima/baixo."""
    u = ot.une(c); ls = ot.ler_cor(u, ot.TINTA, ot.SOMBRA, 'normal', (x - 9, 6, 238, 108)); nums = ot.ler_cor(u, ot.TINTA, ot.SOMBRA, 'pequena', (extra - 6, 6, 238, 108)); r = []; cur = None
    for l in ls:
        t = l.texto; a = t.startswith('▶')
        if a: t = t[1:]
        elif l.x != x: continue
        if a and l.x != x - 8 or not t: continue
        s = c[l.y:l.y + 13, x:238]; s = ((s == 27904) | (s == 14432)).any(0).nonzero()[0]                # setinha laranja de "tem mais" balançando por cima do nome
        if len(s) and l.x + l.larg > x + int(s[0]) - 9: continue
        if not l.certo: continue
        q = [re.sub(r'\D', '', n.texto) for n in nums if abs(n.y - l.y) <= 2]
        if a: cur = len(r)
        r.append((t, int(q[0]) if len(q) == 1 and q[0] else None))
    return r, cur

_onde = {}                                                                                             # nome -> ordem relativa, de tudo que já passou na tela
def _lembra(r):
    b = next((_onde[t[0]] - i for i, t in enumerate(r) if t[0] in _onde and t[0] != 'CANCEL'), None)
    if b is None: _onde.clear(); b = 0
    for i, t in enumerate(r): _onde[t[0]] = b + i
def _rolar(e, alvo, cena_ok, maxq=1500, ler=_linhas_lista):
    """Lista comprida (6 linhas à vista): vai para o lado em que já viu o item; sem saber, desce até o fim (CANCEL) e depois sobe. Devolve (nome, número) ou None."""
    q = e.quadros; k = None; virou = False; vazio = 0
    while e.quadros - q < maxq:
        c = _ver(e); r, cur = ler(c)
        if cur is None:
            vazio += 1
            if vazio > 60 or not cena_ok(c) and vazio > 20: break
            e.rodar(1); continue
        vazio = 0; _lembra(r)
        if _n(r[cur][0]) == _n(alvo): return r[cur]
        if k is None: s = next((v for t, v in _onde.items() if _n(t) == _n(alvo)), None); k = 'Up' if s is not None and s < _onde[r[cur][0]] else 'Down'
        v = [i for i, t in enumerate(r) if _n(t[0]) == _n(alvo)]
        t = ('Down' if v[0] > cur else 'Up') if v else k
        if not aperta_ate(e, t, lambda w: _sob(ler(w)) not in (None, r[cur][0]), lambda w: True, 24, 8):
            if v: break
            if virou: break                                                                          # começo da lista também não tem
            k = 'Up' if k == 'Down' else 'Down'; virou = True
        elif not v and k == 'Down' and _n(r[cur][0]) == 'CANCEL': k = 'Up'; virou = True
    _falha('%r não está na lista' % (alvo,)); return None

def _quantidade(c):
    """'×NN' da janelinha de quantidade."""
    ls = [re.fullmatch(r'×(\d{2,3})', l.texto) for l in ot.ler_cor(c, ot.TINTA, ot.SOMBRA, 'pequena', (100, 72, 238, 150)) if l.x < 196]; ls = [m for m in ls if m]      # x >= 196 e com espaço ("× 12") é a coluna da lista atrás
    return int(ls[0][1]) if len(ls) == 1 else None

def _por_quantidade(e, n):
    """Ajusta a quantidade: cima/baixo ±1, direita/esquerda ±10."""
    if espera(e, _quantidade, 60) is None: return _falha('sem janela de quantidade')
    q = e.quadros
    while e.quadros - q < 500:
        a = _quantidade(_ver(e))
        if a is None: e.rodar(1); continue
        if a == n: return True
        d = n - a; t = ('Right' if d >= 6 else 'Up') if d > 0 else ('Left' if d <= -6 else 'Down')
        if not aperta_ate(e, t, lambda c: _quantidade(c) not in (None, a), lambda c: True, 24, 8): return _falha('quantidade parou em %d (dinheiro ou estoque não dá)' % a)
    return _falha('não acertei a quantidade')

def dinheiro(tela):
    """Dinheiro mostrado na loja, ou None."""
    c = tela if tela.ndim == 2 else ot.cor15(tela)
    ls = [re.fullmatch(r'\$(\d+)', l.texto) for l in ot.ler_cor(c, ot.TINTA, ot.SOMBRA, 'pequena', (8, 16, 76, 36))]; ls = [m for m in ls if m]
    return int(ls[0][1]) if len(ls) == 1 else None

def _balcao(e, opcao):
    c = _ver(e)
    if ot.menu(c) is None and ot.caixa(c) is None and not falar(e): return False
    r = avancar_texto(e, (), 600, 400, lambda c, k: (lambda m: m and 'BUY' in m.itens)(ot.menu(c)))
    return bool(r) and escolher(e, opcao) or _falha('o balconista não abriu a loja: ' + motivo)

def comprar(e, lista):
    """lista = {item: quantidade}. Confere preço × quantidade pelo dinheiro que saiu. Sai da loja no fim. Medido: 367 a 517 quadros com 1 ou 2 itens."""
    if not _balcao(e, 'BUY'): return False
    na_loja = lambda c: ot.cena(c) == 'loja'; pronta = lambda c: na_loja(c) and dinheiro(c) is not None and _linhas_lista(c)[1] is not None; tudo = True
    if not espera(e, pronta, 200): return _falha('a lista da loja não abriu')
    for item, total in lista.items():
        while total > 0:
            n = min(99, total); it = _rolar(e, item, na_loja)
            if not it: tudo = False; break
            tem = dinheiro(_ver(e))
            if it[1] and tem is not None and it[1] * n > tem >= it[1]: n = tem // it[1]; total = n; tudo = False; _falha('dinheiro só deu para %d %s' % (n, item))      # leva o que der
            if it[1] is None or tem is None or it[1] * n > tem:
                _falha('dinheiro não dá para %d %s (tenho %s, custa %s)' % (n, item, tem, it[1])); tudo = False; break
            if not aperta_ate(e, 'A', _quantidade, pronta, 90, 15) or not _por_quantidade(e, n): return _falha('compra de %s: %s' % (item, motivo))
            if not aperta_ate(e, 'A', lambda c: ot.sim_nao(c), _quantidade, 200, 15): return _falha('sem confirmação da compra')
            t = (ot.caixa(_ver(e)) or ot.Caixa('', 0, 0, 0)).texto or ''
            if '$%d.' % (it[1] * n) not in t: return _falha('total estranho: %r' % t)
            if not escolher(e, 'YES'): return False
            q = e.quadros
            while not pronta(_ver(e)):                                                                 # "Here you are! Thank you!"
                if e.quadros - q > 400: return _falha('a compra não terminou')
                _toque(e, 'A')
            if dinheiro(_ver(e)) != tem - it[1] * n: return _falha('o dinheiro não bate depois de comprar ' + item)
            total -= n
    m = motivo
    if not _sair_loja(e): return False
    return tudo or _falha(m)

_MT = re.compile(r'(TM|HM)(\d\d)')
def _linhas_estojo(c):
    """Lista do TM CASE pelos números: [('TM39', quantidade)], e a setinha. HM (ícone próprio, número mais à direita) sai 'HM01' sem quantidade."""
    u = ot.une(c); r = []; cur = None; seta = [l for l in ot.ler_cor(u, ot.TINTA, ot.SOMBRA, 'normal', (78, 6, 238, 90)) if l.texto.startswith('▶') and l.x < 90]
    ls = ot.ler_cor(u, ot.TINTA, ot.SOMBRA, 'pequena', (84, 6, 238, 90))
    for l in ls:
        z = re.fullmatch(r'No([\dO]{1,2})', l.texto.split(' ')[0])                                      # na fonte pequena o zero e a letra O são o mesmo desenho
        if not z or l.x not in (88, 106): continue
        q = [re.sub(r'\D', '', n.texto) for n in ls if n.x > 198 and abs(n.y - l.y) <= 2]
        if seta and abs(seta[0].y - l.y) <= 2: cur = len(r)
        r.append((('TM' if l.x == 88 else 'HM') + z[1].replace('O', '0').zfill(2), int(q[0]) if l.x == 88 and len(q) == 1 and q[0] else None))
    if cur is None and seta and 'CLOSE' in seta[0].texto + ''.join(l.texto for l in ot.ler_cor(u, ot.TINTA, ot.SOMBRA, 'normal', (86, 6, 238, 90)) if abs(l.y - seta[0].y) <= 1): r.append(('CANCEL', None)); cur = len(r) - 1
    return r, cur
def _estojo_pronto(c): return ot.cena(c) == 'mt' and _linhas_estojo(c)[1] is not None

def vender(e, lista):
    """lista = {item: quantidade ou None (tudo)}. MT entra pelo número ('TM39'): o TM CASE é aberto sozinho, depois dos itens comuns. HM o jogo não compra.
    True = vendeu tudo; False com 'não tenho …' no motivo = vendeu o resto. Medido: 471 quadros só o TM39, 513 com 2 itens, 841 com 4, 1.137 com 6 MTs."""
    if not _balcao(e, 'SELL') or not espera(e, _bolsa_pronta, 240): return _falha('a bolsa de venda não abriu')
    tudo = True; m = ''; no_estojo = False
    for item, total in sorted(lista.items(), key=lambda x: bool(_MT.fullmatch(_n(x[0])))):
        mt = _MT.fullmatch(_n(item)); ler, pronta, cena = (_linhas_estojo, _estojo_pronto, 'mt') if mt else (_linhas_lista, _bolsa_pronta, 'bolsa'); la = lambda c: ot.cena(c) == cena
        if mt and mt[1] == 'HM': m = 'HM não se vende: ' + item; tudo = False; continue
        if mt and not no_estojo:
            if not _ir_bolso(e, 'KEY ITEMS') or not _rolar(e, 'TM CASE', _na_bolsa): m = 'não tenho %s (nem o TM CASE)' % item; tudo = False; continue
            if not aperta_ate(e, 'A', _estojo_pronto, _bolsa_pronta, 240, 15): return _falha('o TM CASE não abriu')
            no_estojo = True
        it = (mt or _ir_bolso(e, bolso_de(item))) and _rolar(e, item, la, ler=ler)
        if not it or total and (it[1] or 0) < total: m = 'não tenho %s %s' % (total or '', item); tudo = False; continue
        total = total or it[1]
        while total:
            n = min(99, total); q0 = _rolar(e, item, la, ler=ler)
            if not q0 or not aperta_ate(e, 'A', lambda c: _quantidade(c) or ot.sim_nao(c), pronta, 120, 10): return _falha('venda de %s não abriu' % item)
            if _quantidade(_ver(e)):                                                                  # com 1 unidade o jogo pula a janela de quantidade
                if not _por_quantidade(e, n) or not aperta_ate(e, 'A', ot.sim_nao, _quantidade, 200, 15): return _falha('venda de %s: %s' % (item, motivo))
            if not escolher(e, 'YES'): return False
            q = e.quadros
            while not pronta(_ver(e)):
                if e.quadros - q > 400: return _falha('a venda não terminou')
                _toque(e, 'A') if ot.caixa(_ver(e)) else e.rodar(1)
            resto = next((z[1] for z in ler(_ver(e))[0] if _n(z[0]) == _n(item)), 0)
            if q0[1] is not None and resto != q0[1] - n: return _falha('sobrou %s de %s depois de vender %d de %d' % (resto, item, n, q0[1]))
            total -= n
    if no_estojo and not aperta_ate(e, 'B', _bolsa_pronta, _estojo_pronto, 240, 15): return _falha('o TM CASE não fechou')
    if not _sair_loja(e): return False
    return tudo or _falha(m)
def _na_bolsa(c): return ot.cena(c) == 'bolsa'

def _sair_loja(e):
    q = e.quadros
    while e.quadros - q < 900:
        c = _ver(e); k = ot.cena(c)
        if k in ('loja', 'bolsa'): aperta_ate(e, 'B', lambda w: ot.cena(w) != k, lambda w: ot.cena(w) == k, 80, 15)
        else: return avancar_texto(e, ['SEE YA!'], 900)
    return _falha('não saí da loja')

# ---------- bolsa ----------
BOLSOS = ('ITEMS', 'KEY ITEMS', 'POKé BALLS')
CHAVE = {_n(x) for x in ('TEACHY TV', 'TM CASE', 'FAME CHECKER', 'S.S. TICKET', 'VS SEEKER', 'OLD ROD', 'GOOD ROD', 'SUPER ROD', 'BICYCLE', 'POKé FLUTE', 'SILPH SCOPE',
         'TOWN MAP', 'ITEMFINDER', 'COIN CASE', 'BIKE VOUCHER', 'GOLD TEETH', 'OLD AMBER', 'CARD KEY', 'LIFT KEY', 'HELIX FOSSIL', 'DOME FOSSIL', 'SECRET KEY',
         'BERRY POUCH', 'TEA', "OAK'S PARCEL", 'POWDER JAR', 'RAINBOW PASS', 'TRI-PASS', 'METEORITE', 'RUBY', 'SAPPHIRE', 'POKéDEX')}
def bolso_de(item):
    n = _n(item)
    return 'KEY ITEMS' if n in CHAVE else 'POKé BALLS' if n.endswith('BALL') and n not in ('SMOKEBALL', 'LIGHTBALL', 'IRONBALL') else 'ITEMS'

def _titulo_bolso(c):
    ls = ot.ler_cor(c, 32767, 12684, 'normal', (6, 6, 82, 24)); t = ls[0].texto if len(ls) == 1 else None
    return t if t in BOLSOS else None
def _bolsa_pronta(c):
    """Nome do bolso aberto quando a lista já aceita botão; senão None."""
    return _titulo_bolso(c) if ot.cena(c) == 'bolsa' and _linhas_lista(c)[1] is not None else None

def _abrir_bolsa(e):
    """Da luta (menu de ação) ou do mapa para a bolsa aberta."""
    c = _ver(e); k = ot.cena(c)
    if k == 'bolsa': pass
    elif k == 'luta':
        if not _acao(e, 1, lambda c: ot.cena(c) == 'bolsa'): return False
    elif not abrir_start(e, 'BAG'): return False
    return bool(espera(e, _bolsa_pronta, 240)) or _falha('a bolsa não abriu')

def _ir_bolso(e, bolso):
    q = e.quadros
    while e.quadros - q < 300:
        t = espera(e, lambda c: _bolsa_pronta(c), 90)
        if t == bolso: return True
        if t is None: break
        k = 'Right' if BOLSOS.index(bolso) > BOLSOS.index(t) else 'Left'
        aperta_ate(e, k, lambda c: _bolsa_pronta(c) not in (t, None), lambda c: _bolsa_pronta(c) == t, 90, 14)
    return _falha('não cheguei no bolso ' + bolso)

def _sob(z):
    """Nome sob a setinha. Só ele diz se a lista andou: o resto muda sozinho, com a seta laranja de "tem mais" piscando por cima dos nomes."""
    return z[0][z[1]][0] if z[1] is not None else None
def ver_bolsa(e, bolso='ITEMS'):
    """{item: quantidade} do bolso pedido, rolando a lista inteira. Deixa a bolsa aberta. None se falhar."""
    if not _abrir_bolsa(e) or not _ir_bolso(e, bolso): return None
    r = {}; k = 'Up'; q0 = e.quadros                                                                                    # a lista abre onde parou da última vez: sobe até o começo, depois desce até o fim
    while True:
        ls, cur = _linhas_lista(_ver(e))
        if e.quadros - q0 > 2400: r.pop('CANCEL', None); return r or None
        if cur is None: e.rodar(1); continue
        for n, q in ls: r[n] = q if q is not None else 1
        if k == 'Down' and ls[cur][0] == 'CANCEL': r.pop('CANCEL'); return r
        if not aperta_ate(e, k, lambda c: _sob(_linhas_lista(c)) not in (None, ls[cur][0]), lambda c: True, 24, 8):
            if k == 'Up': k = 'Down'; continue
            r.pop('CANCEL', None); return r

def _item_menu(e, item, opcao):
    """Bolsa aberta -> acha o item e escolhe USE/GIVE/REGISTER/... dele."""
    if not _ir_bolso(e, bolso_de(item)) or not _rolar(e, item, lambda c: ot.cena(c) == 'bolsa'): return False
    janela = lambda c: (lambda m: m and 'CANCEL' in m.itens and m.x > 150 and m)(ot.menu(c, (150, 60, 240, 160)))
    if not aperta_ate(e, 'A', janela, _bolsa_pronta, 90, 14): return _falha('o item não abriu o menu')
    m = janela(_ver(e))
    ops = [opcao] if isinstance(opcao, str) else opcao
    op = next((x for x in ops if x in m.itens), None)
    if not op: return _falha('%s não tem %s aqui: %r' % (item, ops, m.itens))
    return escolher(e, op, regiao=(150, 60, 240, 160))

# ---------- tela do time ----------
def _equipe_pronta(c):
    t = ol.equipe(c); return t if t and t['cursor'] is not None and t['mons'] and t['mons'][0]['nome'] else None
def _time_livre(c):
    """Tela do time esperando a escolha de um Pokémon (sem fala nem menu por cima)."""
    return _equipe_pronta(c) if ot.cena(c) == 'time' and not ot.caixa(c) and not ot.menu(c) else None

def _indice_time(t, alvo, serve=None):
    """Posição de alvo (posição ou nome) na tela do time. Com nomes repetidos, o primeiro que serve(posição, dados), ou o primeiro de todos."""
    if isinstance(alvo, int): return alvo if 0 <= alvo < len(t['mons']) else None
    v = [i for i, m in enumerate(t['mons']) if m['nome'] and _n(m['nome']) == _n(alvo)]
    return next((i for i in v if serve and serve(i, t['mons'][i])), v[0] if v else None)

def apontar_time(e, alvo, serve=None):
    """Leva a seleção até o Pokémon (posição 0-5 ou nome). Devolve o índice ou None."""
    q = e.quadros
    while e.quadros - q < 400:
        t = espera(e, _equipe_pronta, 240)
        if not t: _falha('a tela do time não abriu'); return None
        i = _indice_time(t, alvo, serve)
        if i is None:                                                                                # o desenho pulando pode tapar a 1ª letra: olha mais alguns quadros
            if isinstance(alvo, str): i = espera(e, lambda c: (lambda w: w and (lambda j: None if j is None else (j,))(_indice_time(w, alvo, serve)))(_equipe_pronta(c)), 40)
            if i is None: _falha('%r não está no time' % (alvo,)); return None
            i = i[0]; t = _equipe_pronta(_ver(e)) or t
        a = t['cursor']
        if a == i: return i
        a = len(t['mons']) if a == 'cancelar' else a; k = 'Down' if i > a else 'Up'
        if a == len(t['mons']) and i <= 1: k = 'Down' if i == 0 else 'Up'                             # do CANCEL, para baixo volta ao primeiro
        aperta_ate(e, k, lambda c: (lambda w: w and w['cursor'] != t['cursor'])(_equipe_pronta(c)), lambda c: True, 24, 8)
    _falha('a seleção não chegou em %r' % (alvo,)); return None

def _abrir_time(e):
    c = _ver(e); k = ot.cena(c)
    if k == 'time': pass
    elif k == 'luta':
        if not _acao(e, 2, lambda c: ot.cena(c) == 'time'): return False
    elif not abrir_start(e, 'POKéMON'): return False
    return bool(espera(e, _equipe_pronta, 240)) or _falha('a tela do time não abriu')

def ver_time(e, sair=True):
    """Lista do time (nome, nivel, hp, hpmax, status, vivo) lida da tela POKéMON. None se falhar."""
    luta = ot.cena(_ver(e)) == 'luta'
    if not _abrir_time(e): return None
    t = _equipe_pronta(_ver(e))['mons']
    if sair: _sai_time(e) if luta else fechar(e)
    return t

def _menu_mon(e, alvo, opcao, serve=None):
    """Time aberto -> abre o menu do Pokémon e escolhe a opção."""
    if apontar_time(e, alvo, serve) is None: return False
    janela = lambda c: ot.cena(c) == 'time' and (lambda m: m and 'CANCEL' in m.itens and m)(ot.menu(c))
    if not aperta_ate(e, 'A', janela, _time_livre, 60, 8): return _falha('o Pokémon não abriu o menu')
    m = janela(_ver(e)); op = next((x for x in ([opcao] if isinstance(opcao, str) else opcao) if _indice(m.itens, x) is not None), None)
    if op is None: return _falha('sem %s aqui: %r' % (opcao, m.itens))
    return escolher(e, op, volta=True)

def trocar_ordem(e, a, b):
    """Troca dois Pokémon de lugar no time (posições 0-5 ou nomes) e volta ao mapa. 192 a 313 quadros."""
    if not _abrir_time(e): return False
    t = _equipe_pronta(_ver(e)); a, b = _indice_time(t, a), _indice_time(t, b)
    if a is None or b is None: return _falha('esse Pokémon não está no time')
    if a == b: return fechar(e)
    na, nb = t['mons'][a]['nome'], t['mons'][b]['nome']; ka, kb = [(m['nome'], m['hp'], m['hpmax']) for m in (t['mons'][a], t['mons'][b])]
    if not _menu_mon(e, a, 'SWITCH') or apontar_time(e, b) is None: return False
    def feita(c):
        w = _equipe_pronta(c)
        if not w or not w['msg'].startswith('Choose') or len(w['mons']) != len(t['mons']): return False
        igual = lambda i, q: (w['mons'][i]['hp'], w['mons'][i]['hpmax']) == q[1:] and w['mons'][i]['nome'] in (q[0], None)
        return igual(a, kb) and igual(b, ka) and (ka != kb or c is not None)
    if not aperta_ate(e, 'A', feita, None, 200): return _falha('a troca de %s com %s não apareceu na tela' % (na, nb))
    return fechar(e)

# ---------- usar, dar, ensinar, registrar ----------
NEGA = ("won't have any effect", "can't be used", 'not the time', "isn't the time", "There's no place", 'no effect', "can't be", 'not compatible', 'already knows', 'NOT ABLE')
def _negou(desde): return next((t for t in falas[desde:] if any(x in t for x in NEGA)), None)

def usar_item(e, item, alvo=None, golpe=None, esquecer=None, evoluir=True):
    """Usa um item do mapa ou da luta (menu de ação aberto). alvo = posição ou nome no time (remédios, pedras, RARE CANDY); golpe = nome para Ether/Elixir;
    esquecer = golpe que sai (nome ou 0-3) se o item fizer aprender um novo (None = não aprende). Espera a evolução se houver.
    No mapa volta a andar no fim; na luta devolve assim que a bolsa fecha (o resto do turno é com proxima())."""
    luta = ot.cena(_ver(e)) == 'luta'; falas.append(''); n = len(falas)
    if not _abrir_bolsa(e) or not _item_menu(e, item, ('USE', 'OPEN')): return _sair_menu(e, luta)
    def abriu(c):
        k = ot.cena(c)
        return 'time' if _time_livre(c) else 'texto' if ot.caixa(c) else k if k in ('mapa', 'luta') else None
    r = espera(e, abriu, 260)
    if r is None: return _sair_menu(e, luta, 'o item não reagiu')
    if r == 'time':
        i = apontar_time(e, alvo if alvo is not None else 0, lambda i, m: bool(m['vivo']) != ('REVIVE' in item))
        if i is None: return _sair_menu(e, luta)
        hp = lambda c: (lambda t: t and len(t['mons']) > i and t['mons'][i]['hp'])(_time_livre(c)); antes = hp(_ver(e))
        mudou = lambda c: not _time_livre(c) or None not in (antes, hp(c)) and hp(c) != antes            # a barra de HP sobe 1 ponto por quadro ANTES da mensagem (até ~250 quadros)
        if not aperta_ate(e, 'A', mudou, _time_livre, 60, 8): return _sair_menu(e, luta, 'A no alvo não fez nada')
        if espera(e, lambda c: _lista_pp(c)[1] is not None, 20):                                      # Ether/PP UP: "Restore which move?"
            if not _aponta_pp(e, golpe): return _sair_menu(e, luta)
    parado = [0]
    def fim(c, k):
        if k == 'luta': return 'luta' if luta else 'evolucao'
        if k == 'bolsa': return (not luta or falas[-1]) and _bolsa_pronta(c) and 'bolsa'
        if k == 'aprender': return 'aprender'
        if k == 'mapa': return not ot.caixa(c) and 'mapa'
        parado[0] = parado[0] + 1 if k == 'time' and falas[-1] and _time_livre(c) else 0
        return parado[0] > 40 and 'time'                                                             # entre a fala e a bolsa/evolução a tela do time aparece por um instante
    resp = {'Should a move be deleted': 'sim' if esquecer is not None else 'nao', 'Stop': 'sim'}
    while True:
        r = avancar_texto(e, resp, 2500, 60, fim, 'B', ('time', 'bolsa', 'aprender'))
        if r == 'aprender':
            if not _esquecer(e, esquecer): return _sair_menu(e, luta)
        elif r == 'evolucao':
            d = ol.Diario(); d.comecou = True
            while True:
                s = proxima(e, d, evoluir, volta=('bolsa', 'time', 'menu_start'))
                if not s: return False
                if s['fase'] == 'fim': falas.extend(d.mensagens()); break
                if not aprender(e, esquecer, d): return False
        else: break
    if not r: return _sair_menu(e, luta, motivo)
    x = _negou(n - 1)
    if x: return _sair_menu(e, luta, x)
    return True if luta else fechar(e)

def _lista_pp(c):
    """Quadro com os golpes na tela do time (Ether, PP UP): nomes e linha da setinha."""
    if ot.cena(c) != 'time' or c[156, 200] == 9908: return [], None
    ls = [l for l in ot.ler_cor(ot.une(c), ot.TINTA, ot.SOMBRA, 'normal', (142, 84, 236, 156)) if l.certo]; cur = [i for i, l in enumerate(ls) if l.texto.startswith('▶')]
    return [l.texto.lstrip('▶ ') for l in ls], cur[0] if len(cur) == 1 and len(ls) > 1 and 'CANCEL' not in ls[-1].texto else None

def _aponta_pp(e, golpe):
    q = e.quadros
    while e.quadros - q < 200:
        ns, a = _lista_pp(_ver(e))
        if a is None: e.rodar(1); continue
        i = golpe if isinstance(golpe, int) else next((j for j, t in enumerate(ns) if _n(t) == _n(golpe or '')), None)
        if i is None or not 0 <= i < len(ns): return _falha('escolha um destes golpes: %r' % ns)
        if a == i: return bool(aperta_ate(e, 'A', lambda c: _lista_pp(c)[1] is None, lambda c: _lista_pp(c)[1] == i, 60, 8)) or _falha('A no golpe não fez nada')
        aperta_ate(e, 'Down' if i > a else 'Up', lambda c: _lista_pp(c)[1] not in (None, a), lambda c: True, 20, 6)
    return _falha('a setinha não chegou no golpe')

def _sair_menu(e, luta, m=None):
    """Desistiu no meio: fecha o que abriu (na luta volta ao menu de ação) e devolve False com o motivo."""
    m = m or motivo
    if luta:
        q = e.quadros
        while e.quadros - q < 500 and ot.cena(_ver(e)) != 'luta': _toque(e, 'B', 1, 5)
    else: fechar(e)
    return _falha(m)

def dar_item(e, item, alvo):
    """Entrega o item para o Pokémon segurar (troca, se ele já tiver um) e volta ao mapa. 386 quadros (460 trocando de item)."""
    falas.append(''); n = len(falas)
    if not _abrir_bolsa(e) or not _item_menu(e, item, 'GIVE') or apontar_time(e, alvo) is None: return _sair_menu(e, False)
    if not aperta_ate(e, 'A', ot.caixa, _time_livre, 90, 8): return _sair_menu(e, False, 'não entregou')
    r = avancar_texto(e, {'switch': 'sim'}, 1500, 60, lambda c, k: k == 'bolsa' and _bolsa_pronta(c), 'B', ('time', 'bolsa'))
    ok = any(_n(item) in _n(t) and ('given' in t or 'replaced' in t or 'hold' in t) for t in falas[n - 1:])
    return _sair_menu(e, False, 'não vi a entrega: %r' % falas[-2:]) if not r or not ok else fechar(e)

def _linhas_mt(c):
    """Lista do TM CASE: ([(golpe, None)...], linha da setinha). O nome começa em x=112 (MT) ou 125 (HM); a última linha é CLOSE, que devolvo como CANCEL (é o que _rolar espera).
    A setinha sai sozinha nas linhas com número e colada na palavra em "▶CLOSE"."""
    u = ot.une(c); ls = ot.ler_cor(u, ot.TINTA, ot.SOMBRA, 'normal', (78, 6, 238, 90)); seta = [l.y for l in ls if l.texto.startswith('▶') and l.x < 90]; r = []; cur = None
    for y in sorted({l.y for l in ls}):
        t = sorted((l.x, l.texto) for l in ls if abs(l.y - y) <= 2 and l.x >= 108)              # "ROCK SMASH" pode sair em dois pedaços (seta laranja por cima)
        if not t and any(abs(l.y - y) <= 2 and l.texto.lstrip('▶ ') == 'CLOSE' for l in ls): t = [(0, 'CANCEL')]
        if not t or r and y - ult <= 2: continue
        ult = y; r.append((' '.join(q for _, q in t), None))
        if seta and abs(seta[0] - y) <= 2: cur = len(r) - 1
    return r, cur

def _apto(c, i):
    """ABLE!/NOT ABLE!/LEARNED ao lado de cada Pokémon na escolha do MT."""
    x, y = (18, 57) if i == 0 else (170, 11 + 24 * (i - 1)); ls = ot.ler_cor(c, 32767, 14798, 'normal', (x, y, x + 68, y + 15))
    return ''.join(l.texto for l in ls).strip()

def ensinar(e, mt, alvo, esquecer=None):
    """mt = nome do golpe ('CUT', 'WATER PULSE'). esquecer = nome ou posição (0-3) do golpe que sai se já houver quatro; sem isso, com quatro golpes
    desiste e devolve False. HM não pode ser esquecido (o jogo recusa e devolvemos False). Medido: 1.121 a 1.174 quadros com troca de golpe."""
    falas.append(''); n = len(falas)
    if not _abrir_bolsa(e) or not _item_menu(e, 'TM CASE', ('OPEN', 'USE')): return _sair_menu(e, False)
    if not espera(e, lambda c: ot.cena(c) == 'mt' and _linhas_mt(c)[1] is not None, 240): return _sair_menu(e, False, 'o TM CASE não abriu')
    if not _rolar(e, mt, lambda c: ot.cena(c) == 'mt', ler=_linhas_mt): return _sair_menu(e, False)
    reg = (150, 90, 240, 160); jan = lambda c: (lambda m: m and 'USE' in m.itens and m)(ot.menu(c, reg))
    if not aperta_ate(e, 'A', jan, lambda c: not jan(c), 90, 14) or not escolher(e, 'USE', regiao=reg): return _sair_menu(e, False, 'o MT não abriu o menu')
    i = apontar_time(e, alvo)
    if i is None: return _sair_menu(e, False)
    ap = _apto(_ver(e), i)
    if ap != 'ABLE!': return _sair_menu(e, False, '%s para %s: %s' % (mt, alvo, ap or 'não li ABLE'))
    if not aperta_ate(e, 'A', ot.caixa, _time_livre, 90, 8): return _sair_menu(e, False, 'A no alvo não fez nada')
    fim = lambda c, k: 'aprender' if k == 'aprender' else 'mt' if k == 'mt' and _linhas_mt(c)[1] is not None else 'mapa' if k == 'mapa' and not ot.caixa(c) else None
    resp = {'Should a move be deleted': 'sim' if esquecer is not None else 'nao', 'Stop': 'sim'}
    while True:
        r = avancar_texto(e, resp, 3000, 200, fim, 'B', ('time', 'mt', 'bolsa'))
        if r != 'aprender': break
        if not _esquecer(e, esquecer): return _sair_menu(e, False)
    if not r: return _sair_menu(e, False)
    ok = any('learned' in t and _n(mt) in _n(t) for t in falas[n - 1:]); fechar(e)
    return ok or _falha('não vi "learned": %r' % falas[-3:])

def _esquecer(e, qual):
    """Na tela KNOWN MOVES: seleciona o golpe (nome ou 0-3; 4 = desistir do novo) e aperta A."""
    a = espera(e, lambda c: (lambda x: x and x['cursor'] is not None and x['golpes'][0]['nome'] and x)(ol.aprender(c)), 200)
    if not a: return _falha('a tela de golpes não abriu')
    i = qual if isinstance(qual, int) else next((j for j, g in enumerate(a['golpes'][:4]) if g['nome'] and _n(g['nome']) == _n(qual)), None)
    if i is None or not 0 <= i <= 4: return _falha('%r não está entre os golpes' % (qual,))
    q = e.quadros
    while e.quadros - q < 200:
        a = ol.aprender(_ver(e))
        if a and a['cursor'] == i: break
        if a and a['cursor'] is not None: aperta_ate(e, 'Down' if i > a['cursor'] else 'Up', lambda c: (lambda x: x and x['cursor'] not in (None, a['cursor']))(ol.aprender(c)), lambda c: True, 24, 8)
        else: e.rodar(1)
    else: return _falha('o cursor não chegou no golpe')
    def saiu(c):
        if ot.cena(c) != 'aprender': return 'saiu'
        t = ' '.join(l.texto for l in ot.ler_cor(ot.une(c), 8456, 28536, 'normal', (4, 94, 118, 158)))
        return 'HM' if "can't be" in t else None
    r = aperta_ate(e, 'A', saiu, lambda c: ot.cena(c) == 'aprender', 120, 16)
    if r == 'HM': _falha('HM não pode ser esquecido'); _toque(e, 'B', 2, 10); return False
    return r == 'saiu' or _falha('A não tirou o golpe')

def registrar(e, item):
    """Põe o item especial no botão SELECT. 280 quadros."""
    if not _abrir_bolsa(e) or not _ir_bolso(e, 'KEY ITEMS'): return _sair_menu(e, False)
    if not _item_menu(e, item, ('REGISTER',)):
        return fechar(e) if 'DESELECT' in motivo else _sair_menu(e, False)                             # já estava registrado
    if not espera(e, _bolsa_pronta, 90): return _sair_menu(e, False, 'não registrou')
    return fechar(e)

def salvar(e):
    """Salva pelo menu do jogo. 566 a 595 quadros."""
    falas.append(''); n = len(falas)
    if not abrir_start(e, 'SAVE'): return False
    ok = avancar_texto(e, {'save the game': 'sim', 'overwrite': 'sim', 'SAVE': 'sim', 'already': 'sim'}, 3000, 8, None, 'B', ('menu_start',))
    return (ok and any('saved the game' in t for t in falas[n - 1:])) or _falha('não vi "saved the game": %r %s' % (falas[-2:], motivo))

# ---------- luta ----------
def _est(e, d=None):
    s = ol.estado(e.tela()); return d.ver(s) if d else s

def _grade(e, i, fase, d=None, maxq=120):
    """Leva a setinha até a posição i do quadro 2x2 (ação ou golpe). Tira linha/coluna antes de pôr, para nunca parar em casa vazia."""
    q = e.quadros
    while e.quadros - q < maxq:
        s = _est(e, d)
        if s['fase'] not in fase or s['cursor'] is None: e.rodar(1); continue
        a = s['cursor']
        if a == i: return s
        k = 'Left' if a & 1 and not i & 1 else 'Up' if a & 2 and not i & 2 else 'Right' if i & 1 and not a & 1 else 'Down'
        aperta_ate(e, k, lambda c: (lambda w: w['fase'] in fase and w['cursor'] not in (None, a))(ol.estado(c)), lambda c: True, 16, 5)
    return None

ACAO = ('acao', 'safari')
def _acao(e, i, cond, d=None):
    """Menu de ação: 0 FIGHT, 1 BAG, 2 POKéMON, 3 RUN. Aperta A e espera cond(imagem)."""
    if not espera(e, lambda c: ol.estado(c)['fase'] in ACAO, 60): return _falha('o menu de ação não está aberto')
    if not _grade(e, i, ACAO, d): return _falha('a setinha não chegou na ação %d' % i)
    na = lambda c: ol.estado(c)['fase'] in ACAO
    return aperta_ate(e, 'A', cond, na, 200, 8) or _falha('A na ação %d não fez nada' % i)

def _responde(e, sim):
    """Yes/No da luta. "No" = um B, de qualquer posição. A caixa pode ficar desenhada por ~100 quadros depois da resposta ("Will … change POKéMON?")."""
    ab = lambda c: (lambda s: s if s['fase'] == 'pergunta' and s['cursor'] is not None else None)(ol.estado(c)); q = e.quadros
    while e.quadros - q < 120:
        s = ab(_ver(e))
        if not s: e.rodar(1); continue
        if not sim or s['cursor'] == 0: return bool(aperta_ate(e, 'A' if sim else 'B', lambda c: not ab(c), ab, 240, 16)) or _falha('a pergunta não fechou')
        aperta_ate(e, 'Up', lambda c: (lambda w: w and w['cursor'] == 0)(ab(c)), ab, 20, 5)
    return _falha('a pergunta não está aberta')

PERGUNTAS = ('Delete a move', 'Stop learning', 'Use next POK', 'Give a nickname', 'Will ')
def _sem_seta(t, igual):
    """Fala parada há `igual` olhadas e sem setinha: é daquelas que esperam botão calado (fala final do treinador, derrota)? B numa mensagem comum não faz mal;
    só não pode numa pergunta (seria "No") nem na evolução (cancelaria)."""
    if t.startswith(PERGUNTAS) or 'evolving' in t or 'about to use' in t: return False
    if t.startswith('What'): return igual > 60
    return igual > 90 or igual >= 3 and (not ol.acontecimentos(t) or 'Player lost' in t or 'whited out!' in t)

PADRAO = {'Use next POK': True, 'Will': False}                                                       # respostas automáticas; as outras perguntas voltam para quem chamou
def proxima(e, d=None, evoluir=True, apelido=None, maxq=20000, volta=()):
    """Deixa a luta andar até a próxima decisão e devolve o estado dela. fase:
      'acao' menu FIGHT/BAG/POKéMON/RUN | 'safari' menu BALL/BAIT/ROCK/RUN | 'trocar' precisa mandar outro Pokémon | 'pergunta' golpe novo (d.aprendendo): chame aprender() |
      'aprender' tela de golpes aberta | 'fim' acabou; estado['resultado'] e estado['cena'] ('mapa' livre ou 'texto' com fala aberta).
    Só aperta com a setinha vermelha ou o quadro de atributos na tela; nunca durante a evolução (B cancelaria), a não ser com evoluir=False.
    Derrota: passa as falas e a cura e devolve 'fim' já no Centro. None = demorou demais (motivo diz)."""
    d = d or ol.Diario(); q = e.quadros; fora = 0; viu = getattr(d, 'comecou', False); no_golpe = igual = 0; ant = None; demo = False
    while e.quadros - q < maxq:
        c = _ver(e); k = ot.cena(c)
        if demo and k == 'bolsa': e.rodar(4); continue
        if k == 'luta':
            fora = 0; d.comecou = viu = True; s = d.ver(ol.estado(c, k)); f = s['fase']; igual = igual + 1 if s['texto'] and s['texto'] == ant else 0; ant = s['texto']
            if 'old man do' in (s['texto'] or ''): demo = True                                          # o velho de Viridian mostrando como se captura: joga sozinho
            if demo and f in ACAO: e.rodar(4); continue
            if f in ACAO and s['cursor'] is not None: return s
            no_golpe = no_golpe + 1 if f == 'golpe' else 0
            if no_golpe > 12: _toque(e, 'B'); no_golpe = 0                                             # sobrou o menu de golpes (golpe recusado): volta à ação
            elif f == 'atributos':
                if not s['atributos']: e.rodar(1); continue
                if s['atributos']['delta']: aperta_ate(e, 'B', lambda c: (lambda w: w['fase'] != 'atributos' or w['atributos'] and not w['atributos']['delta'])(ol.estado(c)), lambda c: True, 40, 8)    # sem pressa: a 2ª janela tem os valores
                else: _toque(e, 'B')
            elif f == 'pergunta' and s['cursor'] is not None:
                t = s['texto'] or ''
                if 'nickname' in t:
                    d.nomeado = True
                    if not _responde(e, bool(apelido)): return None
                    if apelido and not dar_nome(e, apelido): return None
                    continue
                r = next((v for x, v in PADRAO.items() if t.startswith(x) or x in t and x != 'Will' or x == 'Will' and 'about to use' in t), None)
                if r is None: return s
                if not _responde(e, r): return None
            elif s['seta']: _toque(e, 'A' if f == 'evolucao' else 'B')
            elif f == 'texto' and _sem_seta(s['texto'], igual): _toque(e, 'B')
            elif f == 'evolucao' and not evoluir and 'evolving' in (s['texto'] or ''): _toque(e, 'B', 2, 2)
            else: e.rodar(1)
        elif k == 'time' and k not in volta:
            s = d.ver(ol.estado(c, k))
            if s['cursor'] is not None and s['time'] and s['time'][0]['hpmax'] and not ot.caixa(c) and not s.get('menu'): return s
            _toque(e, 'B') if ot.caixa(c) else e.rodar(1)
        elif k == 'aprender': return d.ver(ol.estado(c, k))
        elif k == 'teclado':
            if not dar_nome(e, apelido or 'A'): return None
        elif k == 'texto' and ol.fala_na_luta(c):                                                       # Oak interrompendo a 1ª luta: a luta continua
            x = ot.caixa(c); fora = 0; viu = True; igual = igual + 1 if x.texto and x.texto == ant else 0; ant = x.texto
            if 'disappointing' in (x.texto or ''): d.resultado = 'perdeu'                               # perder esta luta não dá "whited out"
            if x.seta or igual > 60: _anota(x.texto); _toque(e, 'B'); igual = 0
            else: e.rodar(1)
        elif d.resultado == 'perdeu' and k not in ('preto', 'escuro'):
            d.fecha(); falas.append(''); return dict(fase='fim', resultado='perdeu', cena='mapa') if avancar_texto(e, (), 6000, 30) else None
        elif not viu or k in ('preto', 'escuro'):
            if not viu and e.quadros - q > 900: _falha('não há luta'); return None
            fora = 0; e.rodar(1)
        elif k == 'outra' and d.resultado == 'capturou' and not getattr(d, 'nomeado', False):        # página da Pokédex (espécie nova): B fecha
            fora += .01; _toque(e, 'B', 1, 3)
            if fora >= 3: d.fecha(); return dict(fase='fim', resultado='acabou' if demo else d.resultado or 'acabou', cena=k)          # 'acabou' = ROAR, WHIRLWIND, TELEPORT
        elif k in ('mapa', 'texto', 'pergunta', 'outra') or k in volta:
            fora += 1 if k != 'outra' else .05
            if fora >= 3: d.fecha(); return dict(fase='fim', resultado='acabou' if demo else d.resultado or 'acabou', cena=k)          # 'acabou' = ROAR, WHIRLWIND, TELEPORT
            e.rodar(1)
        else: _falha('tela inesperada na luta: ' + k); return None
    _falha('a luta não chegou a uma decisão'); return None

def atacar(e, i, alvo=0, d=None):
    """Do menu de ação: usa o golpe i (0-3, ou nome). alvo só vale em dupla: 0 = inimigo de cima, 1 = o de baixo. True = golpe aceito (siga com proxima()).
    False = sem PP (voltou ao menu de ação) ou não achei. 3 toques se a setinha já está no golpe da vez passada: 22 quadros do menu aberto até o texto (26 no golpe mais longe)."""
    r = _acao(e, 0, lambda c: (lambda s: 'menu' if s['fase'] == 'golpe' and s['cursor'] is not None and s['golpes'][0] else 'direto' if s['fase'] == 'texto' else None)(ol.estado(c)), d)
    if r != 'menu': return r == 'direto'                                                             # sem PP em nada ("no moves left": usa STRUGGLE) ou golpe preso: o jogo decide sozinho
    s = _est(e, d)
    if isinstance(i, str): i = next((j for j, g in enumerate(s['golpes']) if g and g['nome'] and _n(g['nome']) == _n(i)), None)
    if i is None or not s['golpes'][i] or not s['golpes'][i]['nome']: _volta_acao(e); return _falha('esse golpe não existe')
    s = _grade(e, i, ('golpe',), d)
    if not s: return _falha('a setinha não chegou no golpe')
    if s['golpes'][i]['pp'] == 0: _volta_acao(e); return _falha('sem PP em ' + s['golpes'][i]['nome'])
    no = lambda c: ol.estado(c)['fase'] == 'golpe'; quer = ('inimigo', 'inimigo2')[alvo]
    if not s['dupla']: return bool(aperta_ate(e, 'A', lambda c: not no(c), no, 60, 6)) or _falha('o golpe não foi aceito')
    q = e.quadros; _toque(e, 'A')                                                                    # dupla: pode abrir a escolha do alvo (a caixa do alvo balança)
    while e.quadros - q < 300:
        c = _ver(e)
        if not no(c): return True
        a = ol.alvo(c)
        if a == quer:
            if aperta_ate(e, 'A', lambda c: not no(c), None, 30): return True
        elif a in ('inimigo', 'inimigo2'): _toque(e, 'Left', 1, 12)
        elif a == 'eu2' or a == 'eu' and e.quadros - q > 60: _toque(e, 'A' if a == 'eu' and e.quadros - q > 60 else 'Right', 1, 12)
        else: e.rodar(1)
    return _falha('a escolha do alvo não terminou')

def _volta_acao(e):
    return bool(aperta_ate(e, 'B', lambda c: ol.estado(c)['fase'] == 'acao', lambda c: ol.estado(c)['fase'] == 'golpe', 60, 8))

def trocar(e, alvo, d=None):
    """Manda outro Pokémon (nome ou posição NA TELA do time) para a luta: do menu de ação ou quando o jogo pede. True = saiu da tela do time."""
    if ot.cena(_ver(e)) != 'time' and not _abrir_time(e): return False
    if not _menu_mon(e, alvo, ('SHIFT', 'SEND OUT'), lambda i, m: m['vivo'] and i >= (2 if d and d.dupla else 1)): return _sai_time(e)       # os primeiros da tela já estão em campo
    falas.append(''); n = len(falas)
    r = espera(e, lambda c: 'luta' if ot.cena(c) == 'luta' else 'fala' if ot.cena(c) == 'time' and ot.caixa(c) and ot.caixa(c).texto else None, 200)
    if r == 'luta': return True
    if r == 'fala':
        espera(e, lambda c: (ot.caixa(c) or ot.Caixa('', 1, 0, 0)).seta, 90); t = (ot.caixa(_ver(e)) or ot.Caixa('', 0, 0, 0)).texto; _falha('não trocou: %r' % t)
    else: _falha('a troca não respondeu')
    return _sai_time(e)

def _sai_time(e):
    """Tenta voltar ao menu de ação sem trocar (quando a troca é obrigatória a tela do time fica aberta)."""
    m = motivo; q = e.quadros
    while e.quadros - q < 160 and ot.cena(_ver(e)) == 'time': _toque(e, 'B', 1, 9)
    return _falha(m)

def fugir(e, d=None):
    """RUN. True = fugiu (já no mapa); False = não deu e o estado seguinte está em menus.ultimo."""
    global ultimo
    d = d or ol.Diario()
    if not _acao(e, 3, lambda c: ol.estado(c)['fase'] in ('texto', 'animacao', 'transicao'), d): ultimo = None; return False
    ultimo = proxima(e, d); return bool(ultimo) and ultimo['fase'] == 'fim' and d.resultado != 'perdeu' or _falha('não deu para fugir')
ultimo = None

def capturar(e, bola='POKé BALL', apelido=None, d=None):
    """Lança a bola do menu de ação. True = capturou (apelido=None recusa o nome). False = escapou ou não tem a bola; o estado seguinte está em menus.ultimo."""
    global ultimo
    d = d or ol.Diario(); ultimo = None
    if ol.estado(e.tela())['fase'] == 'safari':
        if not _acao(e, 0, lambda c: ol.estado(c)['fase'] not in ACAO, d): return False               # Zona Safari: só a SAFARI BALL
    elif not usar_item(e, bola): return False
    ultimo = proxima(e, d, apelido=apelido); return d.resultado == 'capturou' or _falha('escapou da bola')

def aprender(e, i, d=None):
    """Com "Delete a move to make room for X?" aberta: i = posição (0-3) ou nome do golpe que sai; None = não aprender. Depois siga com proxima()."""
    d = d or ol.Diario(); s = espera(e, lambda c: (lambda s: s['fase'] in ('pergunta', 'aprender') and s)(ol.estado(c)), 200)
    if not s: return _falha('não há pergunta de golpe novo')
    d.ver(s)
    if s['fase'] == 'pergunta' and 'Stop learning' in (s['texto'] or ''):
        if i is None: return _responde(e, True)
        if not _responde(e, False): return False
        espera(e, lambda c: 'Delete' in (ol.estado(c)['texto'] or '') and ol.estado(c)['fase'] == 'pergunta', 300)
    if i is None:
        if s['fase'] == 'aprender': _toque(e, 'B', 1, 10)
        elif not _responde(e, False): return False
        if not espera(e, lambda c: (lambda s: s['fase'] == 'pergunta' and 'Stop' in (s['texto'] or ''))(ol.estado(c)), 400): return _falha('não veio "Stop learning?"')
        return _responde(e, True)
    if s['fase'] == 'pergunta' and not _responde(e, True): return False
    if not espera(e, lambda c: ot.cena(c) == 'aprender', 300): return _falha('a tela de golpes não abriu')
    if _esquecer(e, i): return True
    m = motivo; aprender(e, None, d); return _falha(m)

def executar(e, decisao, d=None, nomes=None):
    """Faz a decisão da estratégia: ('golpe', i[, alvo]) ('item', nome, alvo) ('trocar', i) ('fugir',). nomes = nomes do time na ordem que a estratégia usa
    (na luta a tela do time muda de ordem, então índice vira nome). True = aceita; siga com proxima()."""
    k = decisao[0]; quem = lambda x: nomes[x] if nomes and isinstance(x, int) else x
    if k == 'golpe': return atacar(e, decisao[1], decisao[2] if len(decisao) > 2 and decisao[2] is not None else 0, d)
    if k == 'item': return usar_item(e, decisao[1], quem(decisao[2]) if len(decisao) > 2 else None)
    if k == 'trocar': return trocar(e, quem(decisao[1]), d)
    if k == 'fugir': return bool(_acao(e, 3, lambda c: ol.estado(c)['fase'] in ('texto', 'animacao', 'transicao'), d))
    return _falha('decisão desconhecida: %r' % (decisao,))

def lutar(e, pensar, d=None, substituto=None, golpe_novo=None, evoluir=True, nomes=None):
    """Luta inteira. pensar(estado, diario) -> decisão; substituto(estado, diario) -> nome/posição de quem entra; golpe_novo(nome, golpes, novo) -> índice ou None.
    Devolve o resultado ('venceu', 'fugiu', 'capturou', 'perdeu') ou None (motivo)."""
    d = d or ol.Diario(); recusas = 0
    while True:
        s = proxima(e, d, evoluir)
        if not s: return None
        if s['fase'] == 'fim': return s['resultado'] or 'acabou'
        if s['fase'] in ACAO:
            dec = pensar(s, d) if s['fase'] == 'acao' else ('fugir',)
            if executar(e, dec, d, nomes() if callable(nomes) else nomes): recusas = 0; continue
            recusas += 1
            if recusas > 4: return None
        elif s['fase'] == 'trocar':
            vivos = [m['nome'] for i, m in enumerate(s['time']) if m['vivo'] and i >= (2 if d.dupla else 1)]
            quem = substituto(s, d) if substituto else None
            if quem is None: quem = vivos[0] if vivos else None
            if quem is None or not trocar(e, quem, d): return None
        else:
            nome, novo = d.aprendendo or (None, None); a = d.golpes.get(nome); i = golpe_novo(nome, a, novo) if golpe_novo and novo else None
            if not aprender(e, i, d): return None

# ---------- golpes de campo ----------
_CAMPO = {'CUT': 'CUT', 'SURF': 'SURF', 'STRENGTH': 'STRENGTH', 'ROCK SMASH': 'ROCK SMASH', 'WATERFALL': 'WATERFALL'}
def campo(e, golpe, alvo=None):
    """CUT, SURF, STRENGTH, ROCK SMASH, WATERFALL: já de frente para a árvore/água/pedra, aperta A e aceita. FLASH: pelo menu do time (alvo = quem sabe; None = procura).
    True = o jogo disse que usou. CUT 288 quadros, SURF 241, STRENGTH 340, FLASH ~480."""
    falas.append('')
    if golpe == 'FLASH':
        if not _pelo_time(e, 'FLASH', alvo): return False
        if not espera(e, _faixa, 250) or not espera(e, lambda c: not _faixa(c, .1), 400): return _falha('não vi o FLASH')
        e.rodar(_DEPOIS['FLASH']); return True
    if golpe not in _CAMPO: return _falha('golpe de campo desconhecido: %r' % golpe)
    if ot.caixa(_ver(e)) is None and not falar(e): return False
    n = len(falas); disse = lambda *v: any(x in ' '.join(t.split()) for t in falas[max(0, n - 1):] for x in v); usou = ('used ' + golpe, 'made it possible')
    r = avancar_texto(e, {golpe: 'sim'}, 1500, 60, lambda c, k: 'faixa' if _faixa(c) else 'fim' if k == 'mapa' and not ot.caixa(c) and disse('made it possible') else None)
    if r == 'faixa':
        espera(e, lambda c: not _faixa(c, .1) and ot.cena(c) not in ('preto', 'escuro'), 400)
        if disse(*usou): e.rodar(_DEPOIS.get(golpe, 40))
        elif espera(e, ot.caixa, 90): r = avancar_texto(e, (), 900, 3)                                # STRENGTH e WATERFALL falam depois da tarja
    return (r and disse(*usou)) or _falha('não usou %s: %r %s' % (golpe, falas[-2:], '' if r else motivo))

_DEPOIS = {'CUT': 65, 'SURF': 34, 'FLASH': 200}                                                                     # medido: do fim da tarja até poder andar
def _faixa(c, meio=.6):
    """Tarja com o Pokémon passando (golpe de campo): preta ao ar livre, azul em lugar fechado."""
    r = c[74:86, 180:240]; return (r == 15996).mean() > meio or (r == 0).mean() > meio and (c[4:30] == 0).mean() < .5

def _pelo_time(e, golpe, alvo=None):
    """START > POKéMON > quem tem o golpe > golpe. Sem alvo, abre o menu de cada um até achar."""
    if not _abrir_time(e): return False
    t = _equipe_pronta(_ver(e))['mons']; janela = lambda c: ot.cena(c) == 'time' and (lambda m: m and 'CANCEL' in m.itens and m)(ot.menu(c))
    for i in ([_indice_time(dict(mons=t), alvo)] if alvo is not None else range(len(t))):
        if i is None or apontar_time(e, i) is None: break
        if not aperta_ate(e, 'A', janela, _time_livre, 60, 8): break
        m = janela(_ver(e))
        if _indice(m.itens, golpe) is not None:
            if not escolher(e, golpe): break
            r = espera(e, lambda c: ot.cena(c) != 'time' and 'foi' or "Can" in ((ol.equipe(c) or {}).get('msg') or '') and 'nega', 200)
            if r is None and golpe in ('DIG', 'TELEPORT'):                                              # "Want to escape from here and return to X?": o cursor já vem no YES
                aperta_ate(e, 'A', lambda c: ot.cena(c) != 'time', lambda c: ot.cena(c) == 'time', 90, 12); r = espera(e, lambda c: ot.cena(c) != 'time' and 'foi', 60)
            if r == 'foi': return True
            _falha('%s não pode ser usado aqui' % golpe); break
        aperta_ate(e, 'B', _time_livre, janela, 60, 8)
    else: _falha('ninguém no time tem %s' % golpe)
    return _sair_menu(e, False)

# ---------- voar ----------
CIDADES = {'PALLET TOWN': (8, 15), 'VIRIDIAN CITY': (8, 12), 'PEWTER CITY': (8, 8), 'CERULEAN CITY': (18, 7), 'LAVENDER TOWN': (22, 10), 'VERMILION CITY': (18, 13),
           'CELADON CITY': (15, 10), 'FUCHSIA CITY': (16, 16), 'CINNABAR ISLAND': (8, 18), 'INDIGO PLATEAU': (6, 7), 'SAFFRON CITY': (18, 10), 'ROUTE 4': (12, 7), 'ROUTE 10': (22, 7)}
def _casa_voo(c):
    """Casa (coluna, linha de 8 pixels) dos cantos brancos do cursor no mapa do FLY; None no meio do passo."""
    if c[6, 26] != 2524 and c[6, 120] != 2524: return None
    for a, b in ((6, 1), (7, 2)):
        for l in range(4, 19):
            y = 8 * l + 4
            for k in range(3, 27):
                x = 8 * k + 4
                if c[y - a, x - a] == 32767 and all((c[y + d, x - a:x - a + 5] == 32767).all() and (c[y + d, x + b:x + b + 5] == 32767).all() for d in (-a, a - 1)): return k, l
    return None
def _nome_voo(c):
    ls = ot.ler_cor(c, 32767, 12684, 'normal', (24, 16, 146, 34)); return ls[0].texto if len(ls) == 1 and ls[0].certo else None

def voar(e, cidade, alvo=None):
    """FLY (ao ar livre). cidade como no mapa do jogo ('PEWTER CITY', 'ROUTE 10'...). alvo = quem sabe FLY (None = procura). Só confirma lendo o nome na tela."""
    cid = next((n for n in CIDADES if _n(n) == _n(cidade)), None)
    if not cid: return _falha('não conheço a cidade %r' % cidade)
    if not _pelo_time(e, 'FLY', alvo): return False
    if not espera(e, _casa_voo, 200): return _sair_menu(e, False, 'o mapa do FLY não abriu')
    q = e.quadros; alvo = CIDADES[cid]
    while e.quadros - q < 600:
        p = espera(e, _casa_voo, 30)
        if p == alvo: break
        if p is None: return _sair_menu(e, False, 'perdi o cursor do mapa')
        k = 'Right' if p[0] < alvo[0] else 'Left' if p[0] > alvo[0] else 'Down' if p[1] < alvo[1] else 'Up'
        aperta_ate(e, k, lambda c: _casa_voo(c) not in (None, p), lambda c: _casa_voo(c) == p, 40, 8)
    if not espera(e, lambda c: _nome_voo(c) == cid, 40): return _sair_menu(e, False, 'o mapa mostra %r e não %s' % (_nome_voo(_ver(e)), cid))
    ok = lambda c: any(l.texto == 'OK' for l in ot.ler_cor(c, 32767, 12684, 'pequena', (196, 0, 240, 16)))
    if not espera(e, ok, 30): return _sair_menu(e, False, 'ainda não dá para voar até ' + cid)
    if not aperta_ate(e, 'A', lambda c: _nome_voo(c) is None, lambda c: _nome_voo(c) == cid, 90, 15): return _sair_menu(e, False, 'A no mapa não fez nada')
    firme = [0]
    def no_mapa(c): firme[0] = firme[0] + 1 if ot.cena(c) == 'mapa' else 0; return firme[0] > 12       # a tela clareia aos poucos na saída
    r = espera(e, no_mapa, 300) and espera(e, lambda c: ot.cena(c) in ('preto', 'escuro'), 500) and espera(e, lambda c: ot.cena(c) == 'mapa', 500)
    if r: e.rodar(91)                                                                                # medido: o pássaro ainda pousa por 91 quadros
    return bool(r) or _falha('não vi a chegada do voo')
