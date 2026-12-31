"""A corrida inteira, passo a passo: do NEW GAME ao Hall da Fama. Só dados tirados da ROM e do estudo; nada aqui lê memória.

    from rota import ROTA, passo, confere, treinador
    for p in ROTA: ...                      # cada p é um Passo
    confere(p, visto) -> True | False | None    # o passo já está feito, pelo que a TELA mostrou? None = a tela de agora não diz
    treinador(texto, mapa) -> id            # quem me desafiou, pelo texto "X would like to battle!" (para comecar_luta)

Passo: id, trecho, tipo, alvo, feito, txt, op
  alvo = (g, n) um mapa inteiro, (g, n, x, y) um tile (falar/pegar/usar: o tile da pessoa/objeto, não o meu) ou None
  op   = opções do tipo (ver TIPOS). Comuns a todos:
         antes: item/preparo pedido antes            opcional: pode pular se der errado ou estiver atrasado
         dispensavel: tenta como os outros, mas depois de 6 falhas segue sem ele
         hp: fração mínima de HP (e sem status) antes de começar a luta: repetir estrategia.preparar(mem, op['hp']) e menus.usar_item até dar None
         lutas: ids dos treinadores que o caminho encontra (na ordem provável)        repel: usar Repel neste trecho

Condições de "feito" (tupla; só o que aparece na tela):
  ('em', (g, n))  ('em', (g, n, x, y))  ('em', (g, n, x, y), r)   estou nesse mapa / nesse tile / a até r passos dele (olho_mapa.onde)
  ('fala', 'trecho')                     li esse texto desde que o passo começou (menus.falas)
  ('venceu', id)                         a luta contra esse treinador acabou em vitória ("... defeated" / prêmio em dinheiro)
  ('time', 'NOME')                       esse Pokémon (ou um da tupla) aparece na tela do time
  ('golpe', 'NOME', 'GOLPE')             esse Pokémon sabe esse golpe (tela de status ou texto "learned")
  ('bolsa', {item: n})                   a bolsa mostra pelo menos n
  ('opcoes', {nome: valor})              a tela OPTION mostra isso (menus.ler_opcoes)
  ('hp',)                                HP do principal cheio na tela do time
  ('todos', c1, c2...) ('um', c1, c2...) combinações

Tipos: ver TIPOS. Os que não estavam na lista inicial: vender, elevador, voar, campo, teclas, novo_jogo, opcoes, registrar, montar.
"""
from collections import namedtuple

Passo = namedtuple('Passo', 'id trecho tipo alvo feito txt op')
TIPOS = {
    'novo_jogo': "menus.novo_jogo(e, op['nome'], op['rival'])",
    'opcoes': "menus.opcoes(e, op['quer'])",
    'ir': 'andar.ir(e, alvo) até o tile ou mapa; use sempre **poderes(p.id) (tênis, surf, cortar, bici, portarias)',
    'falar': "andar.encostar(e, alvo), A, menus.avancar_texto(e, op['respostas']); respostas = {trecho da pergunta: 'sim'/'nao'/item do menu}",
    'pegar': "igual a falar, num item do chão; op['item'] diz qual. op['escondido']: não aparece na tela, é só encostar e apertar A",
    'luta': "encostar no treinador (ou pisar em op['gatilho']) e lutar com estrategia; op['treinador'] = id",
    'curar': 'andar.encostar(e, enfermeira) e menus.curar(e)',
    'comprar': "encostar no balconista e menus.comprar(e, op['itens']); op['itens'] está em ordem de importância: se faltar dinheiro, corta do fim",
    'vender': "encostar no balconista e menus.vender(e, op['itens'])  (None = todos)",
    'usar_item': "menus.usar_item(e, op['item'], op['alvo'])",
    'ensinar': "menus.ensinar(e, op['mt'], op['alvo'], op['esquecer'])",
    'capturar': "andar na grama de op['mapa'] até aparecer um de op['quais'] fugir dos outros; a cada turno estrategia.pegar(estado, mem) diz ('golpe', i) para enfraquecer ou ('bola',) = menus.capturar. Sem bolas: comprar 5 e tentar no próximo mapa que tenha",
    'trocar_ordem': "menus.trocar_ordem(e, op['a'], op['b'])",
    'treinar': "enfrentar selvagens até op['nivel'] (só como plano B)",
    'elevador': "andar.ir(e, alvo) = o mapa do elevador; encostar em op['painel'], escolher op['andar'] no menu, sair pela porta de baixo",
    'voar': "menus.voar(e, op['cidade'])  (o do time que sabe FLY)",
    'campo': "menus.campo(e, op['golpe']) virado para o alvo (CUT, SURF, STRENGTH)",
    'teclas': "sequência fixa op['teclas'] a partir de op['de']; 'D*' = empurra a pedra (um passo mais lento, espera a pedra andar). Conferir o tile a cada passo",
    'registrar': "menus.registrar(e, op['item'])  (SELECT passa a usar)",
    'montar': 'apertar SELECT com a bicicleta registrada (op["descer"]: descer)',
}
ROTA = []; _t = ['']
def trecho(nome): _t[0] = nome
def P(id, tipo, alvo, feito, txt='', /, **op): ROTA.append(Passo(id, _t[0], tipo, alvo, feito, txt, op))
def passo(id): return next(p for p in ROTA if p.id == id)
_PODER = (('tenis', dict(correr=True)), ('cut-rota9', dict(cortar=True)), ('registrar-bici', dict(bici=True)), ('cha', dict(passes=('bici', 'cha'))), ('surf-cinnabar', dict(surf=True)))
def poderes(id):
    """Opções para andar.ir / mapas.caminho no passo id: o que já se tem (tênis, CUT, bicicleta, chá, SURF)."""
    op = dict(correr=False, cortar=False, surf=False, bici=False, passes=()); k = [p.id for p in ROTA].index(id)
    for q in ROTA[:k + 1]:
        for i, d in _PODER:
            if q.id == i: op.update(d)
    return op

# ---------------------------------------------------------------- lugares
EU = ('SQUIRTLE', 'WARTORTLE', 'BLASTOISE')
FORTE = ('GEODUDE', 'MANKEY', 'NIDORAN♂', 'NIDORAN♀', 'EKANS', 'MACHOP', 'LAPRAS')          # quem pode aprender Strength
ENFERMEIRA = {'Viridian': (5, 4, 7, 2), 'Pewter': (6, 5, 7, 2), 'Rota 4': (16, 0, 7, 2), 'Cerulean': (7, 3, 7, 2), 'Vermilion': (9, 1, 7, 2), 'Rota 10': (21, 0, 7, 2),
              'Lavender': (8, 0, 7, 2), 'Celadon': (10, 12, 7, 2), 'Fuchsia': (11, 5, 7, 2), 'Saffron': (14, 6, 7, 2), 'Cinnabar': (12, 5, 7, 2), 'Indigo': (13, 0, 13, 10)}
LOJA = {'Viridian': (5, 3, 2, 3), 'Pewter': (6, 3, 2, 3), 'Cerulean': (7, 7, 2, 3), 'Vermilion': (9, 5, 2, 3), 'Lavender': (8, 5, 2, 3), 'Celadon 2F': (10, 1, 1, 8), 'Celadon 2F MTs': (10, 1, 1, 6),
        'Celadon 5F': (10, 4, 1, 7), 'Fuchsia': (11, 1, 2, 3), 'Saffron': (14, 5, 2, 3), 'Cinnabar': (12, 7, 2, 3), 'Indigo': (13, 0, 0, 7)}
CURADO = ('fala', 'full health')
_n = {}
def curar(cid, txt='', **op):
    k = 'curar-' + cid.lower().replace(' ', ''); _n[k] = _n.get(k, 0) + 1
    P(k + ('' if _n[k] == 1 else str(_n[k])), 'curar', ENFERMEIRA[cid], CURADO, txt or 'Centro Pokémon de %s (também vira o ponto de volta se perder)' % cid, **op)
def comprar(id, loja, itens, txt=''): P(id, 'comprar', LOJA[loja], ('bolsa', itens), txt, itens=itens)
def vender(id, loja, itens, txt=''): P(id, 'vender', LOJA[loja], ('fala', 'I can pay'), txt, itens=itens)
def pegar(id, alvo, item, txt='', escondido=False, **op): P(id, 'pegar', alvo, ('fala', 'found'), txt or ('%s%s' % (item, ' (escondido)' if escondido else '')), item=item, escondido=escondido, **op)
def ensinar(mt, golpe, alvo=EU, esquecer=None, id=None): P(id or 'ensinar-' + golpe.lower().replace(' ', ''), 'ensinar', None, ('golpe', alvo, golpe), '%s em %s' % (golpe, alvo if isinstance(alvo, str) else 'nosso principal'), mt=mt, alvo=alvo, golpe=golpe, esquecer=esquecer)
def lider(id, alvo, tid, insignia, txt, **op): P(id, 'luta', alvo, ('todos', ('venceu', tid), ('fala', insignia)), txt, treinador=tid, **dict(dict(hp=.9), **op))
def doces(id, txt): P(id, 'usar_item', None, ('fala', 'elevated'), txt, item='RARE CANDY', alvo=EU, quantos=None, opcional=True)

# ================================================================ 1. Pallet -> Pewter
trecho('1 Pallet')
P('novo-jogo', 'novo_jogo', None, ('em', (4, 1)), 'Nome de 1 letra; rival da lista pronta (menos texto)', nome='A', rival='KAZ')
P('opcoes', 'opcoes', None, ('opcoes', {'TEXT SPEED': 'FAST', 'BATTLE SCENE': 'OFF', 'BATTLE STYLE': 'SET'}), 'Texto FAST, animação de luta OFF, estilo SET', quer={'TEXT SPEED': 'FAST', 'BATTLE SCENE': 'OFF', 'BATTLE STYLE': 'SET'})
P('oak-chama', 'ir', (3, 0, 12, 1), ('um', ('fala', "It's unsafe!"), ('em', (4, 3))), 'Pisar na saída norte de Pallet: o Oak aparece e leva ao laboratório', respostas={})
P('squirtle', 'falar', (4, 3, 9, 4), ('fala', 'from PROF. OAK'), 'Bola do MEIO (Squirtle). Sem apelido', respostas={'nickname': 'nao', 'WATER POK': 'sim'}, calma=150)
P('rival-lab', 'luta', None, ('em', (4, 3, 6, 9)), 'Rival no laboratório: perder não atrapalha a corrida (ele cura e segue), mas o XP ajuda', treinador=327, gatilho=[(4, 3, 5, 8), (4, 3, 6, 8), (4, 3, 7, 8)], pode_perder=True)
P('encomenda', 'ir', (5, 3), ('fala', "OAK'S PARCEL"), 'Entrar no Mart de Viridian: o balconista entrega a encomenda sozinho. Em Rota 1 fugir de tudo (ainda sem bolas)')
P('pokedex', 'falar', (4, 3, 6, 3), ('fala', 'received five POKé BALLS'), 'Entregar ao Oak: Pokédex e 5 bolas', respostas={}, calma=200)
P('pega-rattata', 'capturar', (3, 19), ('time', 'RATTATA'), 'Aprende CUT', mapa=(3, 19), quais=('RATTATA',), chance='50% dos encontros da Rota 1 (também Rota 2 e 22)', bolas=3)
P('pega-pidgey', 'capturar', (3, 19), ('time', ('PIDGEY', 'SPEAROW')), 'Aprende FLY', mapa=(3, 19), quais=('PIDGEY', 'SPEAROW'), chance='50% da Rota 1, 45% da Rota 2, 65% da Rota 3', bolas=3)
comprar('loja-viridian', 'Viridian', {'POTION': 5, 'POKé BALL': 5, 'ANTIDOTE': 1}, 'Se as bolas acabaram e falta ajudante, 2 POKé BALL antes das poções')
curar('Viridian')
P('velho-viridian', 'ir', (3, 1, 20, 8), ('fala', 'TEACHY TV'), 'O velho para quem passa e dá a TEACHY TV', respostas={})
# Doug, Rick e Charlie ficam de fora: medido, custam 3 min e não melhoram nada adiante. Anthony (5 s de desvio, 1 min de luta) leva ao Nv 13 no Brock e faz o Liam deixar de ser perigoso
P('anthony', 'luta', (1, 0, 43, 6), ('venceu', 531), 'Bug Catcher Anthony (2 Caterpie): XP para chegar ao Liam no Nv 9', treinador=531, opcional=True)
P('sammy', 'luta', (1, 0, 7, 22), ('venceu', 104), 'Bug Catcher Sammy (Weedle 9): obrigatório, fecha a saída', treinador=104)
curar('Pewter')
P('liam', 'luta', (6, 2, 3, 8), ('venceu', 142), 'Camper Liam (Geodude 10, Sandshrew 11)', treinador=142, opcional=True, hp=.9)
lider('brock', (6, 2, 6, 5), 414, 'TM39', 'BROCK (Geodude 12, Onix 14): só água (Bubble/Water Gun). Nv 11 aqui', nivel=10)

# ================================================================ 2. Pewter -> Cerulean
trecho('2 Mt. Moon')
P('tenis', 'ir', (3, 2, 46, 21), ('um', ('fala', 'RUNNING SHOES'), ('em', (3, 21))), 'Na saída leste de Pewter um ajudante do Oak entrega os tênis: daqui em diante B corre', respostas={})
curar('Pewter', opcional='pular se HP > 70%')
comprar('loja-pewter', 'Pewter', {'POTION': 6})
P('rota3', 'ir', ENFERMEIRA['Rota 4'][:2], ('em', (16, 0)), 'Rota 3. Colton, Greg e James são inevitáveis', lutas=(105, 106, 107))
curar('Rota 4')
pegar('doce-moon', (1, 1, 42, 35), 'RARE CANDY', '19 s de desvio que valem um nível no fim')
# cogumelos do Mt. Moon: item RENOVÁVEL (sorteado depois de 1500 passos), não dá para contar com eles
P('pega-forte', 'capturar', (1, 1), ('time', FORTE), 'Quem aparecer primeiro que aprenda STRENGTH (Geodude 25-30% em Mt. Moon). Se não vier, a LAPRAS da Silph resolve', mapa=(1, 1), quais=FORTE, bolas=2, opcional=True)
P('marcos', 'luta', (1, 1, 7, 10), ('venceu', 181), 'XP bom por segundo', treinador=181, opcional=True, lutas=(120,))
P('rocket-352', 'luta', (1, 3, 18, 27), ('venceu', 352), 'Rocket (Sandshrew, Rattata, Zubat 11): XP perto do caminho', treinador=352, opcional=True)
pegar('revive-moon', (1, 3, 24, 6), 'REVIVE', '3 s de desvio. O REVIVE muda a luta: se o principal cai, um ajudante entra, levanta ele e a luta continua (rival de Cerulean 92% -> 99,7%)')
P('moon-b2f', 'ir', (1, 3, 14, 8), ('venceu', 170), 'Rockets 354 e 351 no caminho; o Super Nerd Miguel fecha os fósseis', lutas=(354, 351, 170))
P('fossil', 'falar', (1, 3, 14, 7), ('fala', 'Obtained the HELIX FOSSIL'), 'Pegar um fóssil libera a passagem', respostas={'HELIX FOSSIL': 'sim'})
P('mega-punch', 'falar', (3, 22, 47, 3), ('golpe', EU, 'MEGA PUNCH'), 'Na saída do Mt. Moon: o de cima à esquerda ensina MEGA PUNCH de graça (uma vez). Esquecer TACKLE', respostas={'only once': 'sim', 'MEGA PUNCH': 'sim', 'teach': 'sim'}, esquecer='TACKLE', dispensavel=True)
curar('Cerulean')

# ================================================================ 3. Cerulean
trecho('3 Cerulean')
vender('vende-cerulean', 'Cerulean', {'TM39': None}, 'Dinheiro para as Super Potions')
comprar('loja-cerulean', 'Cerulean', {'SUPER POTION': 5, 'AWAKENING': 2, 'ANTIDOTE': 2}, 'O rival usa Sleep Powder e PoisonPowder')
# Misty ANTES do rival: ela é segura já no Nv 20 (96-99%) e os 1.339 XP dela mais o doce fazem o rival, que é o mais difícil dos dois, cair no Nv 23-24
P('gin-cerulean', 'luta', (7, 5, 4, 7), ('venceu', 150), 'Swimmer Luis (Horsea 16, Shellder 16)', treinador=150)
P('gin-cerulean2', 'luta', (7, 5, 10, 12), ('venceu', 234), 'Picnicker Diana (Goldeen 19)', treinador=234)
doces('doces-misty', 'O doce do Mt. Moon agora: cada nível vale mais cedo do que no fim')
P('curar-antes-misty', 'curar', ENFERMEIRA['Cerulean'], CURADO, 'HP e PP cheios para a Misty')
lider('misty', (7, 5, 8, 6), 415, 'TM03', 'MISTY (Staryu 18, Starmie 21): Bite e Mega Punch. Nv 22', nivel=20)
P('curar-antes-rival', 'curar', ENFERMEIRA['Cerulean'], CURADO, 'HP e PP cheios para o rival')
P('rival-cerulean', 'luta', None, ('venceu', 333), 'RIVAL na ponte (Pidgeotto 17, Abra 16, Rattata 15, Bulbasaur 18). Nv 23 esperado', treinador=333, gatilho=[(3, 3, 22, 6), (3, 3, 23, 6), (3, 3, 24, 6)], nivel=22, hp=.9)
curar('Cerulean', 'Voltar e curar antes da ponte')
P('ponte', 'ir', (3, 43, 11, 14), ('venceu', 356), 'Ponte da Pepita: 5 treinadores e o Rocket (dá a NUGGET antes de lutar)', lutas=(110, 123, 92, 122, 144, 356), respostas={'join': 'nao'})
P('rota25', 'ir', (30, 0), ('em', (30, 0)), 'Rota 25 até a casa do Bill', lutas=(184, 94, 153, 183, 95, 125))
# são duas pessoas: a Clefairy (Bill trocado) em (10,6) e, depois do PC, o Bill de verdade, que sai da porta (3,3) e para em (7,6)
P('bill', 'falar', (30, 0, 10, 6), ('fala', 'inside the TELEPORTER'), 'Dizer que ajuda', respostas={'Help me out': 'sim', 'help': 'sim', 'Okay?': 'sim', 'believe': 'sim'})
P('bill-pc', 'falar', (30, 0, 4, 5), ('fala', 'Cell Separator'), 'Ligar o PC do Bill', respostas={})
P('ticket', 'falar', (30, 0, 7, 6), ('fala', 'received an S.S. TICKET'), 'Bill dá o S.S. TICKET', respostas={})
curar('Cerulean')
vender('vende-pepita', 'Cerulean', {'NUGGET': None})
comprar('loja-cerulean2', 'Cerulean', {'SUPER POTION': 3})
pegar('doce-cerulean', (3, 3, 18, 7), 'RARE CANDY', escondido=True)
P('casa-roubada', 'ir', (3, 3, 32, 7), ('em', (3, 3, 32, 7)), 'Entrar pela frente (30,11) e sair pelos fundos (só abre depois do ticket). Não parar em (31,8): ali o telhado esconde o personagem')
P('rocket-tm28', 'luta', (3, 3, 33, 6), ('fala', 'recovered TM28'), 'Rocket do quintal devolve a TM28', treinador=355, gatilho=[(3, 3, 33, 5), (3, 3, 33, 7)])
ensinar('TM28', 'DIG', id='ensinar-dig')
P('rota5', 'ir', (3, 24, 19, 6), ('em', (3, 24)), 'Rota 5, passagem subterrânea, Rota 6', lutas=(146,))
pegar('doce-rota6', (3, 24, 19, 5), 'RARE CANDY', escondido=True)
curar('Vermilion')
comprar('loja-vermilion', 'Vermilion', {'SUPER POTION': 4, 'PARLYZ HEAL': 3, 'AWAKENING': 1, 'ANTIDOTE': 1, 'REPEL': 5}, 'PARLYZ HEAL: o Arbok do guarda do Hideout (#367) paralisa logo antes do Giovanni')
doces('doces-anne', 'Doces de Cerulean e da Rota 6 antes do rival do navio')

# ================================================================ 4. S.S. Anne, bicicleta, Rock Tunnel
trecho('4 S.S. Anne')
P('embarcar', 'ir', (3, 5, 22, 33), ('em', (1, 4)), 'O marinheiro confere o ticket e deixa entrar', respostas={})
P('rival-anne', 'luta', None, ('venceu', 427), 'RIVAL no navio (Pidgeotto 19, Raticate 16, Kadabra 18, Ivysaur 20). Nv 29. Perigo: Leech Seed do Ivysaur (sair e voltar tira)', treinador=427, gatilho=[(1, 6, 30, 6), (1, 6, 31, 6)], nivel=27, hp=.9)
P('hm01', 'falar', (1, 11, 5, 4), ('fala', 'obtained HM01'), 'Massagem no capitão: HM01 CUT', respostas={})
P('sair-navio', 'ir', (3, 5, 23, 32), ('em', (3, 5)), 'Sair do navio (ele parte)', respostas={})
P('voucher', 'falar', (9, 3, 5, 4), ('fala', 'BIKE VOUCHER from'), 'Presidente do fã-clube: ouvir a história', respostas={'hear about my': 'sim', 'visit': 'sim'})
P('ensinar-cut', 'ensinar', None, ('golpe', 'RATTATA', 'CUT'), 'CUT no Rattata', mt='HM01', alvo='RATTATA', golpe='CUT', esquecer=None)
curar('Vermilion')
P('bicicleta', 'falar', (7, 6, 9, 3), ('fala', 'for a BICYCLE'), 'Trocar o voucher pela bicicleta', respostas={})
P('registrar-bici', 'registrar', None, ('fala', 'BICYCLE'), 'SELECT = bicicleta', item='BICYCLE')
P('cut-rota9', 'campo', (3, 27, 2, 8), ('em', (3, 27, 3, 8)), 'Árvore na entrada da Rota 9', golpe='CUT')
pegar('doce-rota9', (3, 27, 63, 2), 'RARE CANDY', escondido=True, lutas=(154, 465, 115))
curar('Rota 10')
P('rock-tunnel', 'ir', (3, 28, 8, 60), ('em', (3, 28)), 'Rock Tunnel ESCURO (sem Flash): seguir o caminho planejado; 1F -> B1F -> 1F -> B1F -> 1F', lutas=(168, 166, 159, 190, 192, 158, 189, 164, 474), escuro=True, sai_em=(3, 28))
curar('Lavender')
P('celadon', 'ir', ENFERMEIRA['Celadon'][:2], ('em', (10, 12)), 'Rota 8, subterrâneo, Rota 7', lutas=(131, 536, 535))
curar('Celadon')

# ================================================================ 5. Celadon e Rocket Hideout
trecho('5 Celadon')
pegar('ppup-celadon', (3, 6, 55, 20), 'PP UP', 'PP UP escondido: vende por 4900', escondido=True)
vender('vende-celadon', 'Celadon 2F', {'PP UP': None, 'TM03': None})
comprar('loja-celadon2', 'Celadon 2F', {'REVIVE': 2, 'PARLYZ HEAL': 2, 'SUPER POTION': 2}, 'Mesmo balcão da venda. REVIVE é o seguro das lutas de chefe')
comprar('loja-xis', 'Celadon 5F', {'X SPECIAL': 10, 'X SPEED': 4}, '5º andar, balcão de baixo')
P('cha', 'falar', (10, 7, 2, 9), ('fala', 'TEA'), 'Velhinha do térreo da mansão: TEA abre as portarias de Saffron', respostas={})
P('poster', 'luta', (10, 14, 11, 2), ('venceu', 357), 'Rocket que guarda o cartaz do Game Corner', treinador=357)
P('cartaz', 'falar', (10, 14, 11, 1), ('fala', 'switch'), 'Interruptor atrás do cartaz abre a escada', respostas={'switch': 'sim', 'push': 'sim'})
pegar('ppup-hideout', (1, 42, 16, 17), 'PP UP', escondido=True)
pegar('pepita-hideout', (1, 44, 1, 3), 'NUGGET', escondido=True)
pegar('doce-hideout', (1, 44, 12, 12), 'RARE CANDY')
doces('doces-hideout', 'Aqui passa do Nv 36: Blastoise antes do Giovanni (72-92% -> 98-100%)')
P('lift-key', 'luta', (1, 45, 4, 2), ('venceu', 368), 'Rocket do B4F: derruba a LIFT KEY', treinador=368)
pegar('pega-lift-key', (1, 45, 3, 2), 'LIFT KEY')
pegar('eter-hideout', (1, 45, 4, 14), 'MAX ETHER')
P('elevador-b4f', 'elevador', (1, 46), ('em', (1, 45, 20, 24), 3), 'Elevador (LIFT KEY) até B4F', andar='B4F', painel=(1, 46, 0, 2))
P('guardas-hideout', 'luta', (1, 45, 16, 14), ('venceu', 366), 'Os dois guardas abrem a porta', treinador=366)
P('guardas-hideout2', 'luta', (1, 45, 19, 14), ('venceu', 367), 'Segundo guarda', treinador=367)
P('giovanni-1', 'luta', (1, 45, 19, 4), ('venceu', 348), 'GIOVANNI (Onix 25, Rhyhorn 24, Kangaskhan 29). Nv 37: Blastoise', treinador=348, nivel=33, hp=.9)
pegar('silph-scope', (1, 45, 20, 5), 'SILPH SCOPE')
P('sair-hideout', 'elevador', (1, 46), ('em', (1, 42)), 'Elevador até B1F; dali sai pelo Game Corner', andar='B1F', painel=(1, 46, 0, 2))
curar('Celadon')
P('cut-rota16', 'campo', (3, 34, 41, 11), ('em', (3, 34, 41, 10)), 'Árvore ao norte da Rota 16', golpe='CUT')
P('hm02', 'falar', (25, 0, 4, 2), ('fala', 'received HM02'), 'A moça da casa escondida dá FLY', respostas={})
P('ensinar-fly', 'ensinar', None, ('golpe', ('PIDGEY', 'SPEAROW'), 'FLY'), 'FLY no Pidgey (só funciona no mapa depois do Surge)', mt='HM02', alvo=('PIDGEY', 'SPEAROW'), golpe='FLY', esquecer=None)

# ================================================================ 6. Saffron, Surge, Lavender Tower
trecho('6 Surge e Tower')
P('saffron', 'ir', ENFERMEIRA['Saffron'][:2], ('em', (14, 6)), 'Portaria da Rota 7: o guarda aceita o chá', respostas={})
curar('Saffron')
vender('vende-saffron', 'Saffron', {'PP UP': None, 'NUGGET': None})
comprar('loja-saffron', 'Saffron', {'HYPER POTION': 5, 'FULL HEAL': 3, 'REVIVE': 1})
P('cut-vermilion', 'campo', (3, 5, 19, 24), ('em', (3, 5, 19, 25)), 'Rota 6 a pé/bici até Vermilion; árvore do ginásio', golpe='CUT')
P('tucker', 'luta', (9, 6, 2, 11), ('venceu', 220), 'No caminho das lixeiras', treinador=220)
P('baily', 'luta', (9, 6, 7, 8), ('venceu', 423), 'No caminho das lixeiras', treinador=423)
P('lixeiras', 'falar', None, ('fala', 'motorized door opened'), 'Ver LIXEIRAS: achar a 1ª trava, depois só as vizinhas dela', enigma='lixeiras')
lider('surge', (9, 6, 5, 2), 416, 'TM34', 'LT. SURGE (Voltorb 21, Pikachu 18, Raichu 24): Dig e Mega Punch. Nv 37', nivel=35)
P('voar-lavender', 'voar', None, ('em', (3, 4)), '', cidade='LAVENDER TOWN')
P('rival-tower', 'luta', None, ('venceu', 430), 'RIVAL na torre (Pidgeotto 25, Gyarados 23, Growlithe 22, Kadabra 20, Ivysaur 25). Nv 38', treinador=430, gatilho=[(1, 89, 17, 5), (1, 89, 16, 6)], nivel=33, hp=.9)
P('cura-torre', 'ir', (1, 92, 10, 9), ('fala', 'purified'), 'Zona pura do 5F cura o time de graça', lutas=(448, 447), respostas={})
pegar('doce-torre', (1, 93, 5, 15), 'RARE CANDY', lutas=(453, 452))
P('marowak', 'luta', (1, 93, 11, 15), ('fala', "CUBONE's mother"), 'MAROWAK fantasma Nv 30 (precisa da SILPH SCOPE): é selvagem, mas não dá para fugir. Water Gun/Surf', treinador=None, gatilho=[(1, 93, 11, 15), (1, 93, 12, 16)])
P('rockets-torre', 'ir', (1, 94, 11, 5), ('venceu', 371), 'Três Rockets no 7F', lutas=(369, 370, 371))
P('fuji', 'falar', (1, 94, 11, 4), ('em', (8, 2)), 'Mr. Fuji leva para a casa dele', respostas={})
P('flauta', 'falar', (8, 2, 3, 3), ('fala', 'received a POKé FLUTE'), '', respostas={})

# ================================================================ 7. Fuchsia
trecho('7 Fuchsia')
P('voar-celadon', 'voar', None, ('em', (3, 6)), '', cidade='CELADON CITY')
P('curar-snorlax', 'curar', ENFERMEIRA['Celadon'], CURADO, 'O voo pousa na porta do Centro; depois vem a Ciclovia inteira sem Centro', opcional='pular se HP > 70%')
P('snorlax', 'falar', (3, 34, 31, 13), ('fala', 'returned to the'), 'Snorlax da Rota 16: falar com ele, aceitar tocar a flauta e FUGIR (Nv 30)', respostas={'FLUTE': 'sim', 'use': 'sim'}, treinador=None, fugir=True)
pegar('eterno-r17', (3, 35, 18, 83), 'RARE CANDY', 'Ciclovia: tudo no caminho', escondido=True, lutas=(206,), opcional=True)
pegar('revive-r17', (3, 35, 4, 125), 'MAX REVIVE', escondido=True, opcional=True)
curar('Fuchsia')
P('safari', 'ir', (11, 0, 4, 3), ('em', (1, 63)), 'Safari: pisar na frente do balcão, aceitar (500 de entrada); ele leva para dentro', respostas={'Would you like to play': 'sim', 'leave': 'nao'}, calma=120)
pegar('restore-safari', (1, 64, 37, 15), 'FULL RESTORE')
pegar('proteina-safari', (1, 65, 33, 5), 'PROTEIN', 'Vende por 4900')
pegar('dentes', (1, 66, 28, 14), 'GOLD TEETH')
P('hm03', 'falar', (1, 71, 6, 5), ('fala', 'received HM03'), 'Casa secreta: SURF', respostas={})
ensinar('HM03', 'SURF', esquecer='WATER GUN')
P('sair-safari', 'ir', (3, 7), ('em', (3, 7)), 'START > RETIRE sai na hora', retirar=True, respostas={'leave': 'sim', 'RETIRE': 'sim', 'exit the': 'sim'})
P('hm04', 'falar', (11, 7, 3, 5), ('fala', 'received HM04'), 'Devolver os dentes: STRENGTH', respostas={'fwee': 'sim'})
P('ensinar-strength', 'ensinar', None, ('golpe', FORTE, 'STRENGTH'), 'STRENGTH no Geodude (ou quem tiver)', mt='HM04', alvo=FORTE, golpe='STRENGTH', esquecer=None, opcional=True)
curar('Fuchsia')
vender('vende-fuchsia', 'Fuchsia', {'PROTEIN': None, 'TM34': None})
comprar('loja-fuchsia', 'Fuchsia', {'SUPER POTION': 4, 'FULL HEAL': 2, 'MAX REPEL': 3})
lider('koga', (11, 3, 7, 13), 418, 'TM06', 'KOGA (Koffing 37, Muk 39, Koffing 37, Weezing 43): Surf + X Special; Full Heal no Toxic. Nv 41', lutas=(292, 288, 295), nivel=40)

# ================================================================ 8. Cinnabar
trecho('8 Cinnabar')
P('voar-pallet', 'voar', None, ('em', (3, 0)), '', cidade='PALLET TOWN')
P('surf-cinnabar', 'ir', ENFERMEIRA['Cinnabar'][:2], ('em', (12, 5)), 'Surf pela Rota 21', surf=True, repel=True)
curar('Cinnabar')
comprar('loja-cinnabar', 'Cinnabar', {'HYPER POTION': 4, 'FULL HEAL': 2, 'REVIVE': 1})
P('mansao', 'ir', (1, 61, 12, 6), ('em', (1, 61)), 'Mansão: 1F -> 2F -> 3F, até a estátua', enigma='mansao', repel=True)
P('chave-secreta', 'pegar', (1, 62, 5, 7), ('fala', 'SECRET KEY'), 'Ver MANSAO: estátuas e o buraco do 3F', item='SECRET KEY', repel=True)
pegar('tm14', (1, 62, 23, 4), 'TM14')
pegar('restore-mansao', (1, 62, 2, 29), 'FULL RESTORE')
ensinar('TM14', 'BLIZZARD', esquecer='MEGA PUNCH')
P('sair-mansao', 'usar_item', None, ('em', (3, 8)), 'DIG fora da luta (45 s a menos que voltar a pé); ESCAPE ROPE só se já não tiver DIG', item='ESCAPE ROPE', alvo=None)
curar('Cinnabar')
lider('blaine', (12, 0, 5, 4), 419, 'TM38', 'BLAINE (Growlithe 42, Ponyta 40, Rapidash 42, Arcanine 47): Surf. As portas abrem com o quiz (ver QUIZ). Nv 42', enigma='quiz', nivel=38)
P('recusar-bill', 'ir', (3, 8), ('em', (3, 8)), 'Na saída o Bill convida para One Island: dizer NÃO', respostas={'coming with me': 'nao', 'ONE ISLAND': 'nao'})

# ================================================================ 9. Erika, Silph, Sabrina
trecho('9 Erika, Silph e Sabrina')
P('voar-celadon2', 'voar', None, ('em', (3, 6)), '', cidade='CELADON CITY')
curar('Celadon')
P('cut-celadon', 'ir', (10, 16), ('em', (10, 16)), 'Árvore na entrada do ginásio', cortar=True)
lider('erika', (10, 16, 6, 4), 417, 'TM19', 'ERIKA (Victreebel 29, Tangela 24, Vileplume 29): Blizzard. Nv 44', lutas=(265, 402), nivel=38)
vender('vende-celadon2', 'Celadon 2F', {'TM06': None, 'TM38': None, 'TM19': None})
comprar('loja-xis2', 'Celadon 5F', {'X SPECIAL': 22, 'X SPEED': 8}, 'Última chance de X itens: a Liga gasta uns 12 X SPECIAL e 6 X SPEED')
P('voar-saffron', 'voar', None, ('em', (3, 10)), '', cidade='SAFFRON CITY')
curar('Saffron')
P('silph-5f', 'elevador', (1, 58), ('em', (1, 51)), 'Silph Co.: elevador até 5F', andar='5F', painel=(1, 58, 0, 2))
pegar('card-key', (1, 51, 22, 21), 'CARD KEY', lutas=(378,))
pegar('elixir-silph', (1, 51, 13, 16), 'ELIXIR', escondido=True)
pegar('doce-silph', (1, 56, 3, 17), 'RARE CANDY')
P('rival-silph', 'luta', None, ('venceu', 433), 'RIVAL na Silph 7F (Pidgeot 37, Gyarados 38, Growlithe 35, Alakazam 35, Venusaur 40): Blizzard. Nv 45', treinador=433, gatilho=[(1, 53, 2, 4), (1, 53, 2, 5)], nivel=42, hp=.9)
P('lapras', 'falar', (1, 53, 0, 7), ('time', 'LAPRAS'), 'LAPRAS Nv 25 de graça, ao lado do rival: aprende STRENGTH e é mais um corpo para o REVIVE na Liga (campeão 87% -> 92%)', respostas={'nickname': 'nao'}, opcional=True)
P('ensinar-strength2', 'ensinar', None, ('golpe', FORTE, 'STRENGTH'), 'Se ninguém aprendeu STRENGTH em Fuchsia, a LAPRAS aprende', mt='HM04', alvo=FORTE, golpe='STRENGTH', esquecer=None, opcional=True)
P('giovanni-2', 'luta', None, ('venceu', 349), 'GIOVANNI na Silph 11F (Nidorino 37, Kangaskhan 35, Rhyhorn 37, Nidoqueen 41): Surf. Nv 46', treinador=349, gatilho=[(1, 57, 5, 15), (1, 57, 6, 15)], nivel=42, hp=.9)
P('presidente', 'falar', (1, 57, 9, 9), ('fala', 'obtained a MASTER BALL'), 'Opcional: não precisamos da Master Ball', respostas={}, opcional=True)
P('sair-silph', 'ir', (3, 10), ('em', (3, 10)), '', )
curar('Saffron')
P('sabrina-ginasio', 'ir', (14, 3), ('em', (14, 3)), 'Os Rockets da porta somem depois da Silph')
lider('sabrina', (14, 3, 14, 11), 420, 'TM04', 'SABRINA (Kadabra 38, Mr. Mime 37, Venomoth 38, Alakazam 43): Bite e Surf. Teleportes: o caminho não cruza treinador. Nv 46', nivel=44)
vender('vende-saffron2', 'Saffron', {'TM04': None})
comprar('loja-saffron2', 'Saffron', {'HYPER POTION': 20, 'FULL HEAL': 4, 'REVIVE': 5, 'MAX REPEL': 4}, 'Estoque da Liga; HYPER POTION não vende no Indigo')

# ================================================================ 10. Giovanni, Victory Road
trecho('10 Giovanni e Victory Road')
P('voar-viridian', 'voar', None, ('em', (3, 1)), '', cidade='VIRIDIAN CITY')
curar('Viridian')
doces('doces', 'Os RARE CANDY que juntou depois do Hideout (Torre, Ciclovia, Mansão, Silph)')
lider('giovanni-3', (5, 1, 2, 2), 350, 'EARTHBADGE', 'GIOVANNI (Rhyhorn 45, Dugtrio 42, Nidoqueen 44, Nidoking 45, Rhyhorn 50): Surf. Nv 55', lutas=(401, 324), nivel=47)
ensinar('TM26', 'EARTHQUAKE', alvo='BLASTOISE', esquecer='DIG')
curar('Viridian')
P('rival-r22', 'luta', None, ('venceu', 436), 'RIVAL na Rota 22 (Pidgeot 47, Rhyhorn 45, Gyarados 45, Growlithe 45, Alakazam 47, Venusaur 53). Nv 56', treinador=436, gatilho=[(3, 41, 33, y) for y in (4, 5, 6)], nivel=51, hp=.9)
pegar('eter-r23', (3, 42, 11, 101), 'MAX ETHER', '8 s de desvio: PP do Blizzard na Liga (escondido)', escondido=True, opcional=True)
pegar('restore-r23', (3, 42, 19, 42), 'FULL RESTORE', '5 s de desvio, vale 3000 (escondido)', escondido=True, opcional=True)
P('rota23', 'ir', (1, 39, 11, 19), ('em', (1, 39)), 'Guardas conferem as 8 insígnias; Surf na Rota 23', surf=True, repel=True, respostas={})
P('vr-1f', 'teclas', (1, 39, 20, 16), ('fala', 'Strength'), 'Victory Road 1F: aceitar STRENGTH na pedra e empurrar até o interruptor', enigma='vr1')
pegar('restore-vr', (1, 39, 16, 1), 'FULL RESTORE', 'Ao lado do caminho do doce (escondido)', escondido=True, opcional=True)
P('vr-2f', 'teclas', (1, 40, 2, 19), ('em', (1, 40, 4, 19)), 'Victory Road 2F', enigma='vr2')
P('vr-3f', 'teclas', (1, 41, 7, 7), ('em', (1, 41, 5, 7)), 'Victory Road 3F; Tamer Vincent (#298) olha em volta', enigma='vr3', lutas=(298,))
pegar('revive-vr', (1, 41, 38, 7), 'MAX REVIVE', opcional=True)
P('vr-buraco', 'teclas', (1, 41, 34, 18), ('em', (1, 40)), 'Empurrar a pedra (33,18) no buraco e cair atrás dela', enigma='vr4')
P('vr-2f-b', 'teclas', (1, 40, 14, 19), ('em', (1, 40, 16, 19)), 'Empurrar a pedra que caiu 19 tiles para a esquerda', enigma='vr5')
pegar('elixir-r23', (3, 42, 9, 8), 'MAX ELIXIR', 'Já na saída, 7 s de desvio (escondido)', escondido=True, opcional=True)
P('indigo', 'ir', (13, 0), ('em', (13, 0)), 'Saída 2F -> 3F -> 2F -> Rota 23 -> Indigo')
curar('Indigo')

# ================================================================ 11. Liga
trecho('11 Liga')
P('loja-indigo', 'comprar', LOJA['Indigo'], ('bolsa', {'REVIVE': 15}), 'REVIVE antes de tudo: com 20 na bolsa a Liga inteira passa em 99% das simulações; com 9 e 11 FULL RESTORE no lugar, em 88%', itens={'REVIVE': 16, 'FULL HEAL': 2})
P('loja-indigo2', 'comprar', LOJA['Indigo'], ('bolsa', {'MAX POTION': 1}), 'O que sobrar vira MAX POTION (cura igual ao FULL RESTORE por 500 a menos)', itens={'MAX POTION': 5}, opcional=True)
def entre(k): P('preparo-%d' % k, 'usar_item', None, ('hp',), 'Antes de falar com o próximo: repetir estrategia.preparar(mem, .9, liga=True) até dar None (HP, status, PP do Blizzard/Surf/Bite e REVIVE nos ajudantes caídos)', item=None, alvo=EU, preparo_liga=True, hp=.9)
P('lorelei', 'luta', (1, 75, 6, 5), ('venceu', 410), 'LORELEI: Bite e Earthquake, X Special no começo. Nv 59', treinador=410, nivel=55); entre(1)
P('bruno', 'luta', (1, 76, 6, 5), ('venceu', 411), 'BRUNO: Surf nos Onix, Surf nos lutadores', treinador=411); entre(2)
P('agatha', 'luta', (1, 77, 6, 5), ('venceu', 412), 'AGATHA: Bite nos fantasmas; Full Heal no Toxic e no sono', treinador=412); entre(3)
P('lance', 'luta', (1, 78, 6, 8), ('venceu', 413), 'LANCE: Blizzard (4x nos Dragonair/Dragonite), Surf no Aerodactyl', treinador=413); entre(4)
P('campeao', 'luta', (1, 79, 6, 8), ('venceu', 439), 'RIVAL campeão (Pidgeot 59, Alakazam 57, Rhydon 59, Gyarados 59, Arcanine 61, Venusaur 63). Nv 61', treinador=439)
P('hall', 'falar', None, ('fala', 'HALL OF FAME'), 'Oak leva ao Hall da Fama: deixar o texto correr. FIM', respostas={})

# ---------------------------------------------------------------- enigmas
# REPEL ligado (jogar.repelir): medido na Victory Road, 9 min -> 5,5 min. Só vale onde o 1º do time é mais forte que os selvagens (sempre, aqui).
COM_REPEL = ('rock-tunnel', 'surf-cinnabar', 'mansao', 'tm14', 'restore-mansao', 'chave-secreta', 'sair-mansao', 'rota23', 'vr-1f', 'restore-vr', 'vr-2f', 'vr-3f', 'revive-vr', 'vr-buraco', 'vr-2f-b', 'elixir-r23')
for _p in ROTA:
    if _p.id in COM_REPEL: _p.op['repel'] = True
LIXEIRAS = dict(mapa=(9, 6), latas=[(x, y) for y in (10, 12, 14) for x in (1, 3, 5, 7, 9)],
                nada="only trash here", primeira='first electric lock opened', errou='locks were reset', abriu='second electric lock opened',
                regra='1ª trava: qualquer das 15 (varrer em ordem de caminho). 2ª: sempre vizinha em cima, embaixo ou ao lado (distância 2) da 1ª. Errar a 2ª fecha tudo e sorteia de novo.')
QUIZ = dict(mapa=(12, 0), maquinas=[((22, 10), 'sim'), ((15, 2), 'nao'), ((13, 10), 'nao'), ((13, 17), 'nao'), ((1, 18), 'sim'), ((1, 10), 'nao')],
            regra='Falar com a máquina antes de cada porta e responder. Acertou, a porta abre e o treinador não luta. Errou, luta com ele e a porta abre.')
# Mansão: 1F (8,33) -> escada -> 2F (6,14) -> 3F (8,3) -> estátua, de (12,6) -> pular no buraco do 3F que cai em 1F (19,22) -> B1F (34,29) -> estátuas do B1F, de (24,30) e (27,6) -> chave.
MANSAO = dict(regra='Estátua: "A secret switch! Press it?" -> sim. Cada toque inverte todas as portas da mansão.',
              passos=[('ir', (1, 59)), ('ir', (1, 60)), ('ir', (1, 61, 12, 6)), ('estatua', (1, 61, 12, 5)), ('ir', (1, 61, 18, 18)), ('ir', (1, 59, 19, 22)), ('ir', (1, 62)),
                      ('ir', (1, 62, 24, 30)), ('estatua', (1, 62, 24, 29)), ('ir', (1, 62, 27, 6)), ('estatua', (1, 62, 27, 5)), ('pegar', (1, 62, 5, 7))],
              invertido='depois de um número ímpar de toques valem as portas trocadas: usar mapas.mudar com as variantes do mapa')
# 'L5' = 5 passos; 'R*' = empurra a pedra 1 tile (o jogador fica no lugar). Barreiras que abrem: 1F (12,14/15), 2F (13,10/11) e (33,16/17), 3F (12,12/13). STRENGTH: falar com a pedra e aceitar, uma vez por andar.
PEDRAS = {'vr1': dict(de=(1, 39, 11, 19), pedra=(7, 18), alvo=(20, 16), fim=(20, 14), teclas='L5 U2 R D* D L D R* R R* R R* R R* R R* D R2 U* U U* U L U R* R R* R R* R R* R R* R R* R R* D R2 U* U U* L2 U2 R R* U R2 D*'),
          'vrdoce': dict(de=(1, 39, 17, 3), pedra=(16, 3), alvo=(14, 2), fim=(14, 4), teclas='L* L L* L D L U*'),
          'vr2': dict(de=(1, 40, 1, 10), pedra=(6, 17), alvo=(2, 19), fim=(4, 19), teclas='R D4 R D2 R4 D L* L L* U L2 D* D D* D R D L* L L*'),
          'vr3': dict(de=(1, 41, 34, 9), pedra=(32, 5), alvo=(7, 7), fim=(5, 7),
                      teclas='U3 L2 U* U U* U R U ' + 'L* L ' * 20 + 'L* U L2 D* D R D L* L L* L L* L L* L L* L U L D* D D* D D* D L D R*'),
          'vr4': dict(de=(1, 41, 32, 18), pedra=(33, 18), alvo=(34, 18), fim=(34, 19), teclas='R* R2'),
          'vr5': dict(de=(1, 40, 35, 19), pedra=(33, 19), alvo=(14, 19), fim=(16, 19), teclas=' '.join(['L L*'] * 19))}


# ---------------------------------------------------------------- conferência pela tela
def confere(p, v):
    """p = Passo (ou só a condição). v = o que já se viu desde que o passo começou:
    {'lugar': (mapa, x, y, ...) ou None, 'falas': [textos], 'venceu': {ids}, 'opcoes': {nome: valor}, 'time': [{'nome','nivel','golpes','hp','hpmax'}], 'bolsa': {item: n}}  (o que faltar = não olhei)."""
    c = p.feito if isinstance(p, Passo) else p; k = c[0]
    if k == 'em':
        l = v.get('lugar'); a = c[1]
        return None if not l else tuple(l[0]) == a[:2] and (len(a) == 2 or abs(l[1] - a[2]) + abs(l[2] - a[3]) <= c[2] if len(c) > 2 else len(a) == 2 or (l[1], l[2]) == a[2:])
    if k == 'fala': limpo = lambda t: ' '.join(t.replace('’', "'").split()).lower(); return None if v.get('falas') is None else any(limpo(c[1]) in limpo(t) for t in v['falas'])
    if k == 'opcoes': return None if v.get('opcoes') is None else all(v['opcoes'].get(a) == b for a, b in c[1].items())
    if k == 'venceu': return None if v.get('venceu') is None else c[1] in v['venceu']
    nomes = lambda x: (x,) if isinstance(x, str) else tuple(x)
    if k == 'time': return None if v.get('time') is None else any(m['nome'] in nomes(c[1]) for m in v['time'])
    if k == 'golpe': return None if v.get('time') is None else any(m['nome'] in nomes(c[1]) and c[2] in m.get('golpes', ()) for m in v['time'])
    if k == 'bolsa': return None if v.get('bolsa') is None else all(v['bolsa'].get(i, 0) >= n for i, n in c[1].items())
    if k == 'nivel': return None if not v.get('time') else any((m.get('nivel') or 0) >= c[1] for m in v['time'] if m['nome'] in EU)
    if k == 'hp': return None if not v.get('time') else all(m['hp'] >= m['hpmax'] for m in v['time'] if m['nome'] in EU)
    r = [confere(x, v) for x in c[1:]]
    if k == 'todos': return False if False in r else None if None in r else True
    if k == 'um': return True if True in r else None if None in r else False
    raise ValueError(c)

_QUEM = None
def treinador(texto, mapa=None):
    """'BUG CATCHER RICK would like to battle!' -> id. mapa = (g, n) desempata nomes repetidos. O rival é achado pelo passo, não pelo nome."""
    global _QUEM
    import dados_rom as D, re
    if _QUEM is None:
        import mapas
        _QUEM = {}
        for m, M in mapas.MAPAS.items():
            for o in M.objetos:
                t = o.get('treinador')
                if t is not None: _QUEM.setdefault(t, set()).add(m)
    limpa = lambda s: re.sub(r'[^A-Z0-9&]', '', s.upper().replace('É', 'E').replace('♂', 'M').replace('♀', 'F')); alvo = limpa(texto); bons = []
    for t, ms in _QUEM.items():
        if t >= len(D.TREINADORES): continue                       # Liga: o script escolhe o time por variável
        tr = D.TREINADORES[t]
        if limpa(tr.classe) + limpa(tr.nome) in alvo: bons.append((mapa is not None and tuple(mapa) in ms, len(tr.nome), t))
    return max(bons)[2] if bons else None

# ---------------------------------------------------------------- plano B: time fraco ou derrota
# passo -> (nível mínimo para entrar, treinadores que a rota pula e que ficam perto, do melhor XP por segundo para o pior, mapa com mato/caverna para o resto)
# Perder = voltar ao último Centro curado, com metade do dinheiro; o XP fica e quem já foi vencido não volta a lutar.
PLANO_B = {
    'brock': (10, ((532, (1, 0, 16, 5)), (102, (1, 0, 47, 45))), (1, 0)),
    'misty': (20, (), (3, 22)),
    'rival-cerulean': (22, (), (3, 22)),
    'rival-anne': (27, ((223, (1, 19, 5, 5)), (224, (1, 24, 5, 2)), (137, (1, 27, 3, 3)), (139, (1, 26, 4, 4)), (483, (1, 21, 0, 5)), (112, (3, 24, 20, 25))), (3, 29)),
    'giovanni-1': (33, ((361, (1, 42, 6, 32)), (360, (1, 42, 10, 22)), (363, (1, 43, 20, 6)), (359, (1, 42, 4, 9)), (364, (1, 44, 2, 20))), (3, 25)),
    'surge': (35, ((141, (9, 6, 8, 13)), (222, (3, 29, 32, 18)), (99, (3, 29, 50, 14))), (3, 29)),
    'rival-tower': (33, ((171, (3, 26, 9, 6)), (262, (3, 26, 21, 3)), (130, (3, 26, 29, 6)), (129, (3, 26, 29, 5))), (3, 26)),
    'koga': (40, ((294, (11, 3, 4, 6)), (289, (11, 3, 2, 9)), (293, (11, 3, 2, 16)), (197, (3, 33, 63, 13)), (198, (3, 33, 59, 12))), (3, 33)),
    'blaine': (38, ((213, (12, 0, 25, 11)), (177, (12, 0, 25, 4)), (346, (1, 61, 22, 13)), (335, (1, 59, 22, 24))), (1, 59)),
    'erika': (38, ((202, (3, 34, 8, 12)), (470, (3, 35, 4, 18)), (249, (3, 34, 14, 14))), (3, 34)),
    'rival-silph': (42, ((336, (1, 48, 5, 19)), (341, (1, 52, 9, 11)), (340, (1, 51, 11, 6)), (374, (1, 48, 29, 12))), None),
    'giovanni-2': (42, ((382, (1, 54, 28, 5)), (386, (1, 54, 10, 17)), (388, (1, 55, 15, 18))), None),
    'sabrina': (44, ((280, (14, 3, 24, 2)), (282, (14, 3, 24, 18)), (317, (14, 2, 6, 5))), None),
    'giovanni-3': (47, ((400, (5, 1, 12, 10)), (392, (5, 1, 6, 8)), (297, (5, 1, 2, 21))), (3, 41)),
    'rival-r22': (51, ((400, (5, 1, 12, 10)), (392, (5, 1, 6, 8)), (297, (5, 1, 2, 21)), (322, (5, 1, 11, 14))), (3, 42)),
    'lorelei': (55, ((393, (1, 41, 40, 7)), (394, (1, 41, 10, 17)), (406, (1, 39, 14, 6)), (396, (1, 39, 5, 2)), (404, (1, 41, 21, 5)), (287, (1, 40, 31, 16))), (1, 41))}
def plano_b(p, nivel, venceu=(), perdeu=False):
    """O que fazer antes do passo p quando o time está fraco (nivel abaixo do mínimo) ou acabou de perder ali: lista de Passos extras, na ordem.
    Devolve [] se já dá para tentar. Depois de perder sobe pelo menos 2 níveis, mesmo acima do mínimo. Rodar um de cada vez e chamar de novo: para assim que o nível chegar."""
    b = PLANO_B.get(p.id if isinstance(p, Passo) else p)
    if not b: return []
    alvo = max(b[0], nivel + 2) if perdeu else b[0]
    if nivel >= alvo: return []
    r = [Passo('b-%d' % t, 'plano B', 'luta', a, ('venceu', t), 'Treino: subir até o Nv %d' % alvo, dict(treinador=t, opcional=True, ate=alvo)) for t, a in b[1] if t not in venceu]
    if b[2]: r.append(Passo('b-mato', 'plano B', 'treinar', b[2], ('nivel', alvo), 'Selvagens até o Nv %d, curando quando o HP baixar de 40%%' % alvo, dict(mapa=b[2], nivel=alvo, opcional=True)))
    return r
