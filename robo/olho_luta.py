"""Olho da luta: lê só pela imagem quem está em campo, HP, nível, status, golpes, cursor e mensagens.

  estado(tela) -> dict (sempre o mesmo formato; o que não dá para ler com certeza vem None)
     fase      'acao' escolher FIGHT/BAG/POKéMON/RUN | 'safari' escolher BALL/BAIT/ROCK/RUN | 'golpe' escolher golpe | 'texto' caixa de texto
               'pergunta' Yes/No aberto | 'atributos' quadro de atributos ao subir de nível | 'trocar' tela do time | 'bolsa' tela da mochila
               'aprender' tela de escolher o golpe a esquecer | 'evolucao' | 'animacao' luta na tela sem texto nem menu
               'transicao' tela escurecendo/preta | None = não é tela de luta
     inimigo   {nome, nivel, hp_frac, hp_px, status, sexo, capturado}     inimigo2 / eu2 só em dupla
     eu        {nome, nivel, hp, hpmax, hp_frac, status, xp_frac, sexo}
     golpes    na fase 'golpe': 4 itens {nome, pp, ppmax, tipo}; pp e tipo só do que está sob o cursor
     cursor    acao: 0 FIGHT 1 BAG 2 POKéMON 3 RUN | golpe: 0..3 | pergunta: 0 Yes 1 No
     texto     o que está escrito; seta = True quando a setinha vermelha espera um botão
     treinador True/False quando a mensagem na tela diz; senão None (o Diario guarda isso ao longo da luta)
     O fim da luta não sai daqui: quem percebe é menus.proxima (fase 'fim'). A escolha do alvo em dupla só aparece em alvo(tela).
  Diario      acompanha a luta inteira: junta PP já vistos, treinador ou selvagem, e os acontecimentos de cada mensagem
  acontecimentos(texto)  traduz uma mensagem (errou, super efetivo, crítico, desmaiou, subiu de nível, atributo mexido...)
  fala_na_luta(tela)  True quando o Oak interrompe a 1ª luta com a caixa de fala do mapa (cena() diz 'texto', mas a luta continua)
  alvo(tela)  em dupla, qual caixa de HP está balançando (quem escolhe / o alvo apontado)
  Em dupla não há número de HP na tela: hp e hpmax vêm None, só hp_frac.
"""
import json, os, re
import numpy as np
import olho_texto as ot
import config

C = ot.rgb15
CX = (8456, 28502)                     # letras das caixas de HP (frente, sombra)
FUNDO_CX, VAZIO, XP = 32763, 10667, 9023
STATUS = {24984: 'PSN', 29130: 'BRN', 18140: 'FRZ', 24291: 'PAR', 21137: 'SLP'}
TXT, FUNDO_TXT = (32767, 13678), 5453  # texto branco da luta e o azul da caixa
MENU = (9513, 27481); BRANCO, SETA_MENU, SETA = 32767, 5318, 31744
PPS = ((4228, 28539), (30560, 32721), (29696, 31603), (32320, 32686))      # preto, amarelo, vermelho, laranja
R_TXT = (8, 119, 232, 154)
ACOES = ((128, 122), (184, 122), (128, 138), (184, 138)); GOLPES = ((16, 121), (88, 121), (16, 137), (88, 137))

def _barra(c, x, y, n, vazio):
    """Pixels cheios de uma barra de n pixels: precisa ser um bloco só, da esquerda para a direita."""
    if y >= 160 or x + n > 240: return None
    l = c[y, x:x + n]; ch = l != vazio; k = int(ch.sum())
    if k and (not ch[:k].all() or (l[:k] != l[0]).any()): return None
    return k

_NOME = re.compile(r'(.+?)([\x01\x02]?)(?: *Lv(\d{1,3}))?')

def _caixas(c):
    """Acha as caixas de HP pelas letras (elas balançam 1 ou 2 pixels e deslizam ao entrar). Devolve lista de dicts com x, y do nome."""
    ls = [l for l in ot.ler_cor(c, *CX, 'pequena', (0, 0, 240, 112), 2) if l.certo]; out = []
    soltos = {(l.y, int(l.texto[2:])): l.x for l in ls if re.fullmatch(r'Lv\d{1,3}', l.texto)}
    for l in ls:
        if l.texto.startswith('Lv'): continue
        nome, sx, nv = _NOME.fullmatch(l.texto).groups()
        if nv is None:
            k = [n for (y, n), x in soltos.items() if y == l.y and 0 < x - l.x < 90]
            if len(k) != 1: continue
            nv = k[0]
        x, y, nv = l.x, l.y, int(nv)
        if not 1 <= nv <= 100: continue
        d = dict(x=x, y=y, nome=nome.strip(), nivel=nv, sexo={'\x01': 'M', '\x02': 'F'}.get(sx), meu=x > 110)
        p = _barra(c, x + 32, y + 17, 48, VAZIO); d['hp_px'] = p; d['hp_frac'] = None if p is None else p / 48
        d['status'] = STATUS.get(int(c[y + 15, x + 1])) or (STATUS.get(int(c[y + 23, x + 1])) if y + 23 < 112 else None)
        out.append(d)
    return out

def _hp_numeros(c, d):
    y = d['y'] + 18; x = d['x'] + 28
    ls = [l for l in ot.ler_cor(c, *CX, 'digitos', (x, y + 2, min(240, d['x'] + 82), min(112, y + 14))) if '/' in l.texto]
    if len(ls) != 1: return None, None
    m = re.fullmatch(r'(\d{1,3})/ *(\d{1,3})', ls[0].texto)
    return (int(m[1]), int(m[2])) if m and int(m[1]) <= int(m[2]) else (None, None)

GENERO_NOME = {'NIDORAN♂', 'NIDORAN♀'}

def _limpa(d, c):
    """Do achado bruto para o que o jogador precisa saber daquela caixa."""
    r = dict(nome=d['nome'], nivel=d['nivel'], hp_frac=d['hp_frac'], hp_px=d['hp_px'], status=d['status'], sexo=d['sexo'])
    if d['meu']:
        r['hp'], r['hpmax'] = _hp_numeros(c, d)
        if r['hp'] is not None:
            px = r['hp'] * 48 // r['hpmax'] or (1 if r['hp'] else 0)
            if d['hp_px'] is not None and abs(px - d['hp_px']) > 1: r['mudando'] = True                    # a barra ainda está andando
        l = c[d['y'] + 32, d['x'] + 16:d['x'] + 80]; k = int((l == XP).sum()); r['xp_px'] = k if d['y'] + 32 < 112 and (l[:k] == XP).all() else None
        r['xp_frac'] = None if r['xp_px'] is None else r['xp_px'] / 64
    else: r['capturado'] = None if d['status'] else bool((c[d['y'] + 17, d['x'] + 1:d['x'] + 4] == 16913).all())    # a bolinha; o símbolo de status fica por cima dela
    return r

TIPOS = {'NORMAL', 'FIGHT', 'FLYING', 'POISON', 'GROUND', 'ROCK', 'BUG', 'GHOST', 'STEEL', '???', 'FIRE', 'WATER', 'GRASS', 'ELECTR', 'PSYCHC', 'ICE', 'DRAGON', 'DARK'}

def _junta(ls): return ' '.join(l.texto for l in sorted(ls, key=lambda l: (l.y, l.x)))

def _cursor(c, pts):
    """Índice da única posição com a setinha preta desenhada (3 pixels conferidos), ou None."""
    v = [i for i, (x, y) in enumerate(pts) if (c[y + 5:y + 8, x + 2] == SETA_MENU).all() and c[y + 7, x - 1] == BRANCO]
    return v[0] if len(v) == 1 else None

def _painel(c):
    """Que painel está na parte de baixo da tela de luta."""
    if c[116, 30] == 14768 and c[120, 12] == BRANCO and c[120, 170] == BRANCO and c[130, 158] == SETA_MENU: return 'golpe'
    if c[118, 30] != 29564 or c[120, 12] != FUNDO_TXT: return None
    if c[116, 180] == 14768 and c[120, 150] == BRANCO and c[151, 200] == BRANCO: return 'acao'
    return 'texto'

def estado(tela, cena=None):
    c = tela if tela.ndim == 2 else ot.cor15(tela)
    e = dict(fase=None, inimigo=None, eu=None, inimigo2=None, eu2=None, dupla=False, golpes=None, cursor=None, texto=None, seta=False, treinador=None)
    p = _painel(c)
    if p is None:
        k = cena or ot.cena(c); e['fase'] = {'time': 'trocar', 'bolsa': 'bolsa', 'aprender': 'aprender', 'preto': 'transicao', 'escuro': 'transicao'}.get(k)
        if k == 'aprender': a = aprender(c); e['golpes'] = a['golpes']; e['cursor'] = a['cursor']
        elif k == 'time': t = equipe(c); e['time'] = t['mons']; e['cursor'] = t['cursor']
        return e
    cx = _caixas(c); ini = sorted([d for d in cx if not d['meu']], key=lambda d: d['y']); meus = sorted([d for d in cx if d['meu']], key=lambda d: d['y'])
    if len(ini) <= 2 and len(meus) <= 2:
        dup = any(d['y'] < 12 or 20 < d['y'] < 60 for d in ini) or any(d['y'] < 70 or d['y'] > 82 for d in meus); e['dupla'] = dup
        for d in ini: e['inimigo2' if d['y'] > 22 else 'inimigo'] = _limpa(d, c)
        for d in meus: e['eu2' if d['y'] > 80 else 'eu'] = _limpa(d, c)
    if p == 'golpe':
        e['fase'] = 'golpe'; e['cursor'] = i = _cursor(c, [(x - 7, y) for x, y in GOLPES]); g = [None] * 4
        for k, (x, y) in enumerate(GOLPES):                                                              # um golpe por vez: nomes compridos encostam no vizinho
            ls = [l for l in ot.ler_cor(c, *MENU, 'pequena', (x - 1, y - 2, x + 71, y + 15)) if abs(l.x - x) <= 1 and abs(l.y - y) <= 1]
            if len(ls) == 1 and ls[0].certo: g[k] = dict(nome=None if ls[0].texto == '-' else ls[0].texto, pp=None, ppmax=None, tipo=None)
        e['golpes'] = g
        if i is not None and g[i] and g[i]['nome']:
            pp = [l.texto for par in PPS for l in ot.ler_cor(c, *par, 'normal', (198, 119, 236, 137))]; m = re.fullmatch(r'(\d+)/ ?(\d+)', ''.join(pp)) if pp else None
            if m: g[i]['pp'], g[i]['ppmax'] = int(m[1]), int(m[2])
            t = [l.texto for l in ot.ler_cor(c, *MENU, 'normal', (186, 135, 236, 154)) if l.texto in TIPOS]; g[i]['tipo'] = t[0] if len(t) == 1 else None
        return e
    ls = ot.ler_cor(c, *TXT, 'normal', R_TXT); e['texto'] = '\n'.join(l.texto for l in ls) if all(l.certo for l in ls) else None
    if p == 'acao':
        e['fase'] = 'acao'; e['cursor'] = _cursor(c, [(x + 1, y) for x, y in ACOES])
        if 'throw?' in (e['texto'] or ''): e['fase'] = 'safari'                                          # mesmo quadro, com BALL/BAIT/ROCK/RUN (cursor 0..3)
        return e
    e['seta'] = bool((c[119:154, 8:232] == SETA).any())
    if c[67, 192] == 14768 and c[107, 192] == 14768 and c[70, 230] == BRANCO:                             # janelinha Yes/No
        yn = [l.texto for l in ot.ler_cor(c, *MENU, 'normal', (194, 70, 234, 106))]
        if yn == ['Yes', 'No']: e['fase'] = 'pergunta'; e['cursor'] = _cursor(c, [(193, 74), (193, 90)]); return e
    if c[60, 160] == 14768 and c[70, 233] == BRANCO and c[150, 233] == BRANCO:
        e['fase'] = 'atributos'; ns = [l for l in ot.ler_cor(c, *MENU, 'normal', (196, 62, 238, 156))]
        nums = [(l.y, int(l.texto.split()[-1])) for l in ns if l.texto.split()[-1].isdigit()]; mais = {l.y - 1 for l in ns if l.texto[0] == '+'} | {l.y for l in ns if l.texto[0] == '+'}; e['atributos'] = None
        if len(nums) == 6:                                                                              # 1ª janela: quanto subiu (sem '+' = diminuiu); 2ª: os valores novos
            e['atributos'] = dict(zip(('hpmax', 'atk', 'dfs', 'spa', 'spd', 'vel'), [v if not mais or y in mais else -v for y, v in nums]), delta=bool(mais))
        return e
    e['fase'] = 'texto' if e['texto'] else 'animacao'
    t = e['texto'] or ''
    if 'is evolving' in t or 'Congratulations! Your' in t: e['fase'] = 'evolucao'
    if re.match(r'(?:The )?Wild |The GHOST', t) or 'Wild ' in t: e['treinador'] = False
    elif 'Foe ' in t or 'like to battle' in t or 'Player defeated' in t or 'sent\nout' in t: e['treinador'] = True
    return e

ALTURA = {'inimigo': (17, 6), 'inimigo2': (31,), 'eu': (74, 62), 'eu2': (87,)}
_CEU = (15855, 19059, 23287, 27515, 31743)                                                        # fundo da luta do laboratório nos 5 tons em que a tela escurece
def fala_na_luta(tela):
    """Alguém fala NO MEIO da luta, com a caixa de fala do mapa e a luta (escurecida) atrás: Oak na 1ª luta contra o rival."""
    c = ot._cor(tela)
    return int(c[4, 120]) in _CEU and c[4, 10] == c[4, 120] and ot._tipo_caixa(c) == 'fala' and not c[113].any() and not c[130, :3].any() and not c[130, -3:].any()

def alvo(tela):
    """Dupla: de quem é a caixa de HP que está balançando (a de quem escolhe o golpe ou, na escolha de alvo, a do alvo). None neste quadro = ainda não dá para saber."""
    c = tela if tela.ndim == 2 else ot.cor15(tela); v = []
    for d in _caixas(c):
        for k, ys in ALTURA.items():
            if any(0 < d['y'] - y <= 2 for y in ys): v.append(k)
    return v[0] if len(v) == 1 else None

# ---------- mensagens ----------
_Q = r'(?P<q>(?:Foe |Wild )?.+?)'
_FRASES = [(t, re.compile(p)) for t, p in (
    ('usou', _Q + r' used (?P<a>[A-Z0-9 é.\'’-]+)!$'), ('errou', _Q + r"['’]s attack missed!"), ('errou_em', _Q + r' avoided the attack!'), ('protegeu', _Q + r' protected itself!'),
    ('super_efetivo', r"It['’]s super effective!"), ('pouco_efetivo', r"It['’]s not very effective"), ('sem_efeito', r"It doesn['’]t affect (?P<q>.+?)…?$"), ('critico', r'A critical hit!'),
    ('ohko', r"It['’]s a one-hit KO!"), ('falhou', r'But it failed!'), ('nada', r'But nothing happened!|But it had no effect!'), ('desmaiou', _Q + r' fainted!'),
    ('xp', r'(?P<q>.+?) gained (?:a boosted )?(?P<n>\d+) EXP\. Points!'), ('nivel', r'(?P<q>.+?) grew to LV\. (?P<n>\d+)!'), ('aprendeu', r'(?P<q>.+?) learned (?P<a>.+?)!'),
    ('quer_aprender', r'(?P<q>.+?) is trying to learn (?P<a>.+?)\.'), ('nao_aprendeu', r'(?P<q>.+?) did not learn (?P<a>.+?)\.'), ('esqueceu', r'(?P<q>.+?) forgot (?P<a>.+?)\.'),
    ('dormiu', _Q + r' fell asleep!|(?P<q2>.+?) went to sleep!'), ('envenenado_forte', _Q + r' is badly poisoned!'), ('envenenado', _Q + r' was poisoned!'), ('queimado', _Q + r' was burned!'),
    ('congelado', _Q + r' was frozen solid!'), ('paralisado', _Q + r' is paralyzed! It may be'), ('confuso', _Q + r' became confused'), ('acordou', _Q + r' woke up'), ('descongelou', _Q + r' was defrosted'),
    ('desconfuso', _Q + r' snapped out of confusion!'), ('parado', _Q + r" is paralyzed! It can['’]t move!"), ('dormindo', _Q + r' is fast asleep\.'), ('congelado_parado', _Q + r' is frozen solid!'),
    ('recuou', _Q + r' flinched!'), ('se_bateu', r'It hurt itself in its confusion!'), ('recarregando', _Q + r' must recharge!'), ('desobedeceu', _Q + r" (?:ignored orders|won['’]t obey|is loafing|began to nap|turned away|pretended)"),
    ('atributo', _Q + r"['’]s (?P<a>ATTACK|DEFENSE|SPEED|SP\. ATK|SP\. DEF|accuracy|evasiveness) (?P<f>sharply |harshly )?(?P<d>rose|fell)!"),
    ('atributo', r'Using .+?, the (?P<a>ATTACK|DEFENSE|SPEED|SP\. ATK|SP\. DEF|accuracy|evasiveness) of (?P<q>.+?) (?P<f>sharply |harshly )?(?P<d>rose|fell)!'),
    ('atributo', r"INTIMIDATE cuts (?P<q>.+?)['’]s (?P<a>ATTACK)!"), ('entrou', r'(?:Go! |Do it! |Go for it, |Get [\'’]em, |.*?Get [\'’]em, )(?P<q>.+?)!$'), ('inimigo_entrou', r'(?P<t>.+?) sent out (?P<q>.+?)!$'), ('selvagem', r'Wild (?P<q>.+?) appeared!'),
    ('desafio', r'(?P<t>.+?) (?:would like to battle|wants to battle|want to battle)!'), ('trocar_antes', r'(?P<t>.+?) is about to use (?P<q>.+?)\. Will'), ('dinheiro', r'got \$(?P<n>\d+) for winning!'), ('venceu', r'Player (?:defeated|beat) (?P<t>.+?)!'),
    ('fugiu', r'Got away safely!|fled using'), ('inimigo_fugiu', r'Wild (?P<q>.+?) fled!|fled from battle!'), ('nao_fugiu', r"Can['’]t escape!|can['’]t escape!|There['’]s no running|prevents escape"),
    ('capturou', r'Gotcha! (?P<q>.+?) was caught!'), ('bola_falhou', r'broke free!|appeared to be caught!|Almost had it!|so close, too!'), ('bola_negada', r"blocked the BALL!|can['’]t be caught!|You missed the POK"),
    ('derrota', r'whited out!|is out of usable POK|panicked and lost'), ('evoluindo', r'What\? (?P<q>.+?) is evolving!'), ('evoluiu', r'Your (?P<q>.+?) evolved into (?P<a>.+?)!'), ('nao_evoluiu', r"(?P<q>.+?) stopped evolving"),
    ('sem_pp', r"There['’]s no PP left"), ('sem_golpes', r'(?P<q>.+?) has no moves left!'), ('proibido', r"is disabled!|can['’]t use the same|can['’]t use .+ after the TAUNT|can['’]t use the sealed"), ('nao_troca', r"prevents switching|can['’]t be switched|can['’]t be recalled"))]
def acontecimentos(texto):
    """Traduz o texto de uma caixa da luta: lista de dicts {tipo, quem: 'eu'|'ele'|None, nome, ...}. Extras: golpe, n, atributo e estagios (+2, +1, -1, -2).
    Numa luta selvagem ou de treinador o inimigo aparece sempre com 'Wild ' ou 'Foe ' na frente."""
    t = ' '.join((texto or '').split()); r = []
    for tipo, er in _FRASES:
        m = er.search(t)
        if not m: continue
        g = {k: v for k, v in m.groupdict().items() if v is not None}; q = g.get('q') or g.get('q2'); d = dict(tipo=tipo, quem=None, nome=None)
        if q:
            ele = q.startswith(('Foe ', 'Wild ')) or tipo in ('inimigo_entrou', 'selvagem', 'capturou', 'inimigo_fugiu', 'trocar_antes'); d['quem'] = 'ele' if ele else 'eu'; d['nome'] = re.sub(r'^(?:Foe |Wild )', '', q)
        if 'n' in g: d['n'] = int(g['n'])
        if 't' in g: d['treinador'] = g['t']
        if tipo == 'atributo': d['atributo'] = g['a']; d['estagios'] = (2 if g.get('f') else 1) * (1 if g.get('d') == 'rose' else -1)
        elif 'a' in g: d['para' if tipo == 'evoluiu' else 'golpe'] = g['a']
        r.append(d)
    return r

class Diario:
    """Memória de uma luta. Alimente com ver(estado) a cada olhada; mensagens() entrega os textos novos (já inteiros) desde a última chamada.
    treinador True/False/None; eventos = tudo que aconteceu; pp[nome][golpe] = (pp, ppmax) já vistos; aprendendo = (nome, golpe) quando o jogo oferece um golpe novo;
    subiu = {nome: (nível, atributos novos ou None)}; resultado: 'venceu' | 'fugiu' | 'capturou' | 'perdeu' | 'inimigo_fugiu' | None (ainda lutando)."""
    def __init__(s): s.treinador = None; s.dupla = False; s.eventos = []; s.novos = []; s.pp = {}; s.golpes = {}; s.aprendendo = None; s.subiu = {}; s.resultado = None; s._t = s._ja = s._ult = None; s.eu = s.inimigo = None; s.xp = 0; s.dinheiro = 0
    def mensagens(s): s.fecha(); r, s.novos = s.novos, []; return r
    def fecha(s):
        """A caixa atual acabou de ser escrita (ou sumiu): registra."""
        t, s._t = s._t, None
        if not t: return
        s.novos.append(t)
        for a in acontecimentos(t):
            s.eventos.append(a); k = a['tipo']
            if k == 'quer_aprender': s.aprendendo = (a['nome'], a['golpe'])
            elif k in ('aprendeu', 'nao_aprendeu'): s.aprendendo = None
            elif k == 'nivel': s.subiu[a['nome']] = (a['n'], None); s._ult = a['nome']
            elif k == 'xp': s.xp += a['n']
            elif k == 'dinheiro': s.dinheiro += a['n']; s.resultado = 'venceu'
            elif k in ('fugiu', 'inimigo_fugiu'): s.resultado = k
            elif k == 'capturou': s.resultado = 'capturou'
            elif k == 'derrota': s.resultado = 'perdeu'
            elif k == 'venceu' or k == 'desmaiou' and a['quem'] == 'ele' and s.treinador is False: s.resultado = s.resultado or 'venceu'
            elif k == 'evoluiu':
                for d in (s.pp, s.golpes, s.subiu):
                    if a['nome'] in d: d[a['para']] = d.pop(a['nome'])
    def ver(s, e):
        if e['treinador'] is not None and s.treinador is None: s.treinador = e['treinador']
        s.dupla = s.dupla or e['dupla']; s.eu = e['eu'] or s.eu; s.inimigo = e['inimigo'] or s.inimigo; f = e['fase']
        t = e['texto'] if f in ('texto', 'pergunta', 'evolucao') else None
        if f in ('acao', 'golpe', 'trocar', 'aprender'): s.fecha()
        elif f == 'atributos': s._ja = s._t or s._ja; s.fecha()                                          # "subiu para o nível N" já vale; o texto continua na tela atrás do quadro
        elif t and t != s._ja:
            s._ja = None
            if s._t and not t.startswith(s._t): s.fecha()
            s._t = t
        if f == 'golpe' and e['eu'] and e['golpes']:
            n = e['eu']['nome'] if not e['dupla'] else None                                          # em dupla a tela não diz de quem são os golpes
            if n and all(g for g in e['golpes']):
                s.golpes[n] = [g['nome'] for g in e['golpes'] if g['nome']]
                for g in e['golpes']:
                    if g['pp'] is not None: s.pp.setdefault(n, {})[g['nome']] = (g['pp'], g['ppmax'])
        if f == 'atributos' and e['atributos'] and not e['atributos']['delta'] and s.subiu:
            n = s._ult; s.subiu[n] = (s.subiu[n][0], {k: v for k, v in e['atributos'].items() if k != 'delta'})
        return e

# ---------- tela do time ----------
CLARO = (32767, 14798); LARANJA = 32198
def _especies():
    """Nomes das espécies, tirados da ROM uma vez e guardados: só para completar nome tapado."""
    arq = os.path.join(config.DADOS, 'nomes.json')
    if not os.path.exists(arq):
        import dados_rom
        os.makedirs(config.DADOS, exist_ok=True)
        with open(arq, 'w', encoding='utf-8') as f: json.dump(sorted({e.nome.rstrip('♀♂') for e in dados_rom.ESPECIES if '?' not in e.nome}), f, ensure_ascii=False)
    with open(arq, encoding='utf-8') as f: return json.load(f)
ESPECIES = _especies()
def _completa(fim):
    """O desenho do Pokémon às vezes pula por cima da 1ª letra do nome: 'HARMELEON' -> 'CHARMELEON', se só uma espécie termina assim."""
    v = [n for n in ESPECIES if n.endswith(fim) and 0 < len(n) - len(fim) <= 2]
    return v[0] if len(v) == 1 else None
def equipe(tela):
    """Tela do time -> dict(mons=[{nome, nivel, hp, hpmax, status, vivo}], cursor=0..5 | 'cancelar' | None, msg, menu) ou None se a tela não é essa.
    Campo não lido com certeza vem None (o nível some quando há símbolo de status)."""
    c = tela if tela.ndim == 2 else ot.cor15(tela)
    if ot.cena(c) != 'time': return None
    r = []; cur = None; m = ot.menu(c); dup = c[10, 60] != 9908 and c[10, 60] == c[10, 50]
    base = [(32, 35, 26, 14)] + [(118, 11 + 24 * k, 10 + 24 * k, 104) for k in range(5)] if not dup else [(32, 19, 10, 14), (32, 75, 66, 14)] + [(118, 11 + 32 * k, 10 + 32 * k, 104) for k in range(4)]   # luta em dupla: dois quadros grandes à esquerda
    for k, (x, y, topo, xb) in enumerate(base):
        if c[topo, xb + 30] == LARANJA and c[topo, xb + 50] == LARANJA: cur = k
        d = dict(nome=None, nivel=None, hp=None, hpmax=None, status=None, vivo=None)
        ls = [l for l in ot.ler_cor(c, *CLARO, 'pequena', (x - 1, y - 1, x + 54, y + 14)) if abs(l.y - y) <= 1]; ns = [l for l in ls if abs(l.x - x) <= 1]
        if not ns:
            if k and (c[topo + 6, xb + 20:xb + 40] == c[topo + 6, xb + 20]).all() and c[topo + 6, xb + 20] in (7729, 9908): continue                 # casa vazia
        else: d['nome'] = ns[0].texto.replace('\x01', '').replace('\x02', '').strip() if ns[0].certo else None
        if d['nome'] is None and len(ls) == 1 and x + 4 <= ls[0].x <= x + 13 and ls[0].certo: d['nome'] = _completa(ls[0].texto.replace('\x01', '').replace('\x02', '').strip())
        g = x == 32; px = c[y + 14, x + 16] if g else c[y + 12, x + 18]; d['status'] = STATUS.get(int(px))
        yn = y + 13; nv = [re.fullmatch(r'Lv(\d{1,3})', l.texto) for l in ot.ler_cor(c, *CLARO, 'numeros', (x, yn, x + 40, yn + 9))]; nv = [q for q in nv if q]
        if len(nv) == 1 and 1 <= int(nv[0][1]) <= 100: d['nivel'] = int(nv[0][1])
        hx, hy = (42, y + 29) if g else (196, y + 13)
        hs = ''.join(l.texto for l in ot.ler_cor(c, *CLARO, 'numeros', (hx, hy, hx + 44, hy + 9))); q = re.fullmatch(r'(\d{1,3})/ *(\d{1,3})', hs)
        if q and int(q[1]) <= int(q[2]) and int(q[2]) > 0: d['hp'], d['hpmax'] = int(q[1]), int(q[2]); d['vivo'] = d['hp'] > 0
        if d['hp'] is None: d['nivel'] = d['status'] = None                                         # quadro tapado por uma janela: 'Lv17' pode ter virado 'Lv1'
        r.append(d)
    if cur is None and (c[134:146, 184:236] == LARANJA).sum() > 20: cur = 'cancelar'
    ms = ot.ler_cor(c, 12684, 27481, 'normal', (4, 132, 180 if not m else 150, 158))
    return dict(mons=r, cursor=cur, msg=' '.join(l.texto for l in ms), menu=m)

# ---------- tela de escolher o golpe a esquecer ----------
def aprender(tela):
    """'KNOWN MOVES' -> dict(golpes=[{nome, pp, ppmax}] (o último é o golpe novo), cursor) ou None."""
    c = tela if tela.ndim == 2 else ot.cor15(tela)
    if ot.cena(c) != 'aprender': return None
    r = []; cur = []
    for i in range(5):
        y = 21 + 28 * i; ns = [l for l in ot.ler_cor(c, 4228, 28539, 'normal', (160, y, 240, y + 12)) if l.x == 163]
        d = dict(nome=None, pp=None, ppmax=None)
        if len(ns) == 1 and ns[0].certo and ns[0].texto != '-': d['nome'] = ns[0].texto
        for par in PPS:
            q = [re.fullmatch(r'(?:PP)?(\d+)/(\d+)', l.texto) for l in ot.ler_cor(c, *par, 'normal', (194, y + 12, 240, min(160, y + 27)))]; q = [m for m in q if m]
            if len(q) == 1: d['pp'], d['ppmax'] = int(q[0][1]), int(q[0][2]); break
        if c[y + 14, 238] == 28896 and c[y + 10, 238] == 28896: cur.append(i)
        r.append(d)
    return dict(golpes=r, cursor=cur[0] if len(cur) == 1 else None)
