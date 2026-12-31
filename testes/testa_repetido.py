"""Dois Pokémon iguais no time: o robô para de caçar assim que tem um e, se já houver dois, trata cada um com a sua vida. Precisa dos mapas (preparar.py), mas não abre o jogo.

    python testes/testa_repetido.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'robo'))
import andar, estrategia, jogar, menus, olho_luta as ol, rota, simulador as S

ruim = 0


def confere(nome, certo):
    global ruim
    ruim += not certo; print('ok   ' if certo else 'ERRO ', nome)


tela = lambda *nomes: dict(mons=[dict(nome=n) for n in nomes])
confere('dois iguais: o primeiro', menus._indice_time(tela('SQUIRTLE', 'PIDGEY', 'RATTATA', 'PIDGEY'), 'PIDGEY') == 1)
confere('um só', menus._indice_time(tela('SQUIRTLE', 'PIDGEY'), 'PIDGEY') == 1)
confere('nenhum', menus._indice_time(tela('SQUIRTLE', None), 'PIDGEY') is None)
confere('por posição', menus._indice_time(tela('SQUIRTLE', 'PIDGEY'), 1) == 1 and menus._indice_time(tela('SQUIRTLE'), 3) is None)


def caca(no_caminho):
    """faz_capturar sem jogo: na primeira volta pelo mato, uma luta do caminho põe `no_caminho` no time. Devolve (resultado, voltas dadas)."""
    p = rota.passo('pega-pidgey'); j = jogar.Jogador.__new__(jogar.Jogador); j.mem = dict(time=[dict(nome='SQUIRTLE')], bolsa={}); j.passo = p; voltas = []
    j.ate = lambda *a, **k: True; j.log = lambda *a, **k: None; j.poderes = lambda: {}
    j.vaivem = lambda mid: voltas.append(mid) or (1, 2) if len(voltas) < 5 else None
    def ir(e, alvo, **k):
        if no_caminho and len(j.mem['time']) == 1: j.mem['time'].append(dict(nome=no_caminho))
        return 'chegou'
    velho = andar.ir; andar.ir = ir; j.e = None
    try: return j.faz_capturar(p), len(voltas)
    finally: andar.ir = velho


confere('pegou no caminho: para de caçar', caca('PIDGEY') == (True, 1))
confere('serve o outro que aprende FLY', caca('SPEAROW') == (True, 1))
confere('pegou outro bicho: continua', caca('RATTATA') == (False, 5))
# na luta: o primeiro PIDGEY caiu, o segundo está de pé
vivos = dict(mons=[dict(nome=n, vivo=v) for n, v in (('BLASTOISE', False), ('PIDGEY', False), ('RATTATA', True), ('PIDGEY', True))])
de_pe = lambda i, m: m['vivo'] and i >= 1; caido = lambda i, m: not m['vivo']
confere('manda o que está de pé', menus._indice_time(vivos, 'PIDGEY', de_pe) == 3)
confere('REVIVE vai no que caiu', menus._indice_time(vivos, 'PIDGEY', caido) == 1)
confere('nenhum serve: o primeiro', menus._indice_time(vivos, 'BLASTOISE', de_pe) == 0)

lido = lambda nome, hp: dict(nome=nome, nivel=5, hp=hp or None, hpmax=20 if hp else None, vivo=hp > 0, status=None)
mem = dict(time=[estrategia.novo_mon('SQUIRTLE', 6), estrategia.novo_mon('PIDGEY', 5)], bolsa={'REVIVE': 2})
velho = mem['time'][1]; t = estrategia.olhar_time(mem, [lido('SQUIRTLE', 20), lido('PIDGEY', 0), lido('PIDGEY', 15)])
confere('dois iguais são dois, cada um com a sua vida', len(t) == 3 and t[1] is velho and t[2] is not velho and (t[1]['hp'], t[2]['hp']) == (0, 15))
mem['time'] = [t[0], velho, velho]; t = estrategia.olhar_time(mem, [lido('SQUIRTLE', 20), lido('PIDGEY', 0), lido('PIDGEY', 15)])
confere('e se separam se estavam misturados', t[1] is not t[2] and (t[1]['hp'], t[2]['hp']) == (0, 15))
t[1]['hp'], t[2]['hp'] = 15, 0; estrategia.usou(mem, ('item', 'REVIVE', 'PIDGEY', None))
confere('o REVIVE conta para o que caiu', t[1]['hp'] == 15 and t[2]['hp'] > 0 and mem['bolsa']['REVIVE'] == 1)
t[0]['hp'] = t[1]['hp'] = 0; t[2]['hp'] = 1; _, substituto, _, _ = estrategia.jogador(mem); mem['luta']['ativo'] = 0
nome = substituto(dict(time=[lido('SQUIRTLE', 0), lido('PIDGEY', 0), lido('PIDGEY', 9)]), ol.Diario())
confere('quem entra no lugar', nome == 'PIDGEY' and (t[1]['hp'], t[2]['hp']) == (0, 9))

# como foi na prova de 31/12: o PIDGEY 1 cai, entra o 3, e depois o 3 também cai
mem = dict(time=[estrategia.novo_mon(n, 5) for n in ('SQUIRTLE', 'PIDGEY', 'RATTATA', 'PIDGEY')], bolsa={}); t = mem['time']; hp = lambda: [p['hp'] for p in t]
_, substituto, _, _ = estrategia.jogador(mem); L = mem['luta']; L['ativo'] = 1; t[1]['hp'], t[3]['hp'] = 1, 16; s0 = t[0]['hp'], t[2]['hp']
estrategia.mensagem(mem, 'PIDGEY fainted!')
confere('quem caiu foi o que estava em campo', L['caiu'] == 1 and (t[1]['hp'], t[3]['hp']) == (0, 16))
substituto(dict(time=[lido('PIDGEY', 0), lido('SQUIRTLE', s0[0]), lido('RATTATA', s0[1]), lido('PIDGEY', 16)]), ol.Diario())
confere('a tela confirma', hp() == [s0[0], 0, s0[1], 16])
confere('o que entrou é o de pé', estrategia._em_campo(t, L, 'PIDGEY') == 3)
L['ativo'] = 3; L['caiu'] = None; estrategia.mensagem(mem, 'PIDGEY fainted!')
confere('e o segundo cai também', L['caiu'] == 3 and hp() == [s0[0], 0, s0[1], 0])
confere('um só, com 0 de vida na memória', estrategia._em_campo([dict(nome='BLASTOISE', hp=0)], dict(ativo=0), 'BLASTOISE') == 0)
confere('nome que não está no time', estrategia._em_campo(t, L, 'ONIX') is None and estrategia._em_campo(t, L, None) is None)

# a ordem do jogo de verdade: a tela do time é lida antes da frase "fainted", e o último estado ainda mostra o PIDGEY com 4
eu = [S.Mon(n, 6) for n in ('SQUIRTLE', 'RATTATA', 'PIDGEY', 'PIDGEY')]; luta = S.Luta(eu, S.time_do_treinador(531), None, treinador=531); luta.campo[True] = eu[2]; est = luta.estado(); est['eu']['hp'] = 4
mem = dict(time=[estrategia.novo_mon(m.nome, 6) for m in eu], bolsa={}, pensar=0); t = mem['time']; vida = [p['hp'] for p in t]; diz = ol.Diario(); diz.mensagens = lambda: ['PIDGEY fainted!']
_, substituto, _, _ = estrategia.jogador(mem, 531); L = mem['luta']; L['ativo'] = 2; t[2]['hp'] = 4; mem['ult_estado'] = est
substituto(dict(time=[lido('PIDGEY', 0), lido('RATTATA', vida[1]), lido('SQUIRTLE', vida[0]), lido('PIDGEY', vida[3])]), diz)
confere('tela antes da frase: caiu o que lutava, o outro fica inteiro', L['caiu'] == 2 and hp() == [vida[0], vida[1], 0, vida[3]])
print('tudo certo' if not ruim else '%d errado(s)' % ruim); sys.exit(ruim > 0)
