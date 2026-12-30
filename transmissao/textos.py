"""As frases da página: o que o robô está fazendo em cada passo da rota e por quê, em português simples.

A rota (robo/rota.py) já traz uma nota técnica por passo; aqui fica a versão para quem está assistindo e nunca viu o código."""
import re

CIDADE = {'viridian': 'Viridian', 'pewter': 'Pewter', 'rota4': 'Rota 4', 'cerulean': 'Cerulean', 'vermilion': 'Vermilion', 'rota10': 'Rota 10', 'lavender': 'Lavender', 'celadon': 'Celadon',
          'saffron': 'Saffron', 'fuchsia': 'Fuchsia', 'cinnabar': 'Cinnabar', 'indigo': 'Indigo Plateau', 'pallet': 'Pallet', 'xis': 'Celadon'}
EM = {'Rota 4': 'na Rota 4', 'Rota 10': 'na Rota 10', 'Indigo Plateau': 'no Indigo Plateau'}

PASSOS = {
    'novo-jogo': ('Começando um jogo novo', 'Nome de uma letra só: menos texto para passar.'),
    'opcoes': ('Ajustando as opções', 'Texto rápido e animação de luta desligada economizam muitos minutos.'),
    'oak-chama': ('Saindo de Pallet', 'Ao pisar no mato, o professor Oak aparece e leva ao laboratório.'),
    'squirtle': ('Escolhendo o Squirtle', 'Nas simulações foi o inicial que mais venceu com esta rota.'),
    'rival-lab': ('Primeira luta contra o rival', 'Perder aqui não atrapalha, mas a experiência ajuda.'),
    'encomenda': ('Buscando a encomenda do Oak', 'O balconista de Viridian entrega assim que ele entra na loja.'),
    'pokedex': ('Entregando a encomenda', 'Em troca o Oak dá a Pokédex e cinco bolas.'),
    'pega-rattata': ('Procurando um Rattata', 'Ele aprende CUT, que abre caminho mais adiante.'),
    'pega-pidgey': ('Procurando um Pidgey', 'Ele aprende FLY, para voar entre as cidades.'),
    'velho-viridian': ('Passando pelo velho de Viridian', 'Ele mostra como se captura um Pokémon.'),
    'anthony': ('Lutando contra Anthony', 'Experiência fácil dentro da Floresta de Viridian.'),
    'sammy': ('Lutando contra Sammy', 'Ele fecha a saída da floresta, não dá para desviar.'),
    'liam': ('Lutando contra Liam', 'Aquecimento no ginásio antes do Brock.'),
    'brock': ('Ginásio 1: Brock', 'Pedra perde para água: só golpe de água.'),
    'tenis': ('Buscando os tênis de corrida', 'Daqui para a frente ele corre.'),
    'rota3': ('Atravessando a Rota 3', 'Três treinadores aqui são inevitáveis.'),
    'doce-moon': ('Pegando um RARE CANDY no Mt. Moon', 'Um pequeno desvio que vale um nível.'),
    'pega-forte': ('De olho em um Geodude', 'Alguém do time precisa aprender STRENGTH.'),
    'marcos': ('Lutando contra Marcos', 'Boa experiência pelo tempo que custa.'),
    'rocket-352': ('Lutando contra um Rocket', 'Está quase no caminho e dá experiência.'),
    'revive-moon': ('Pegando um REVIVE', 'Se o principal cair, um ajudante levanta ele e a luta continua.'),
    'moon-b2f': ('Saindo do Mt. Moon', 'Faltam os Rockets e o Miguel, que guarda os fósseis.'),
    'fossil': ('Escolhendo um fóssil', 'Pegar um dos dois libera a passagem.'),
    'mega-punch': ('Aprendendo MEGA PUNCH', 'Um homem na saída da caverna ensina de graça, uma vez só.'),
    'gin-cerulean': ('Lutando contra Luis', 'Primeiro treinador do ginásio de Cerulean.'),
    'gin-cerulean2': ('Lutando contra Diana', 'Mais experiência antes da Misty.'),
    'doces-misty': ('Usando o RARE CANDY', 'Um nível vale mais agora do que no fim do jogo.'),
    'misty': ('Ginásio 2: Misty', 'Água contra água: o que decide é BITE e MEGA PUNCH.'),
    'rival-cerulean': ('Rival na ponte de Cerulean', 'O primeiro teste de verdade do time.'),
    'ponte': ('Atravessando a Ponte da Pepita', 'Cinco treinadores seguidos e um Rocket no fim.'),
    'rota25': ('A caminho da casa do Bill', 'Ele tem o ingresso do navio.'),
    'bill': ('Ajudando o Bill', 'Ele ficou preso no corpo de um Pokémon.'),
    'bill-pc': ('Ligando o PC do Bill', 'É o que traz ele de volta.'),
    'ticket': ('Pegando o ingresso do navio', 'Sem o S.S. TICKET o navio não abre.'),
    'casa-roubada': ('Passando pela casa roubada', 'O ladrão fugiu pelos fundos.'),
    'rocket-tm28': ('Lutando contra o ladrão', 'Ele devolve a TM28, que ensina DIG.'),
    'rota5': ('Descendo para Vermilion', 'Pela passagem subterrânea, porque Saffron ainda está fechada.'),
    'doces-anne': ('Usando os RARE CANDY', 'Tudo antes do rival do navio.'),
    'embarcar': ('Embarcando no S.S. Anne', 'O capitão tem o golpe CUT.'),
    'rival-anne': ('Rival no navio', 'O perigo é o Ivysaur com LEECH SEED.'),
    'hm01': ('Conversando com o capitão', 'Uma massagem nas costas em troca do CUT.'),
    'sair-navio': ('Saindo do navio', 'Ele parte logo depois.'),
    'voucher': ('Ouvindo o presidente do fã-clube', 'A paciência vale um vale-bicicleta.'),
    'bicicleta': ('Pegando a bicicleta', 'Bem mais rápida que correr.'),
    'registrar-bici': ('Pondo a bicicleta no SELECT', 'Um botão em vez de abrir a mochila.'),
    'cut-rota9': ('Cortando a árvore da Rota 9', 'É a entrada para o Rock Tunnel.'),
    'rock-tunnel': ('Atravessando o Rock Tunnel no escuro', 'Sem FLASH: ele segue o mapa que estudou.'),
    'celadon': ('A caminho de Celadon', 'Rota 8 e mais uma passagem subterrânea.'),
    'cha': ('Pegando o chá', 'Os guardas de Saffron só deixam passar quem leva chá.'),
    'poster': ('Lutando contra o Rocket do cartaz', 'Ele esconde a entrada do esconderijo.'),
    'cartaz': ('Apertando o botão atrás do cartaz', 'Abre a escada do esconderijo Rocket.'),
    'doces-hideout': ('Usando todos os RARE CANDY', 'Para virar Blastoise antes do Giovanni.'),
    'lift-key': ('Lutando pela chave do elevador', 'Está com um Rocket do quarto subsolo.'),
    'pega-lift-key': ('Pegando a chave do elevador', 'Sem ela o elevador não anda.'),
    'elevador-b4f': ('Descendo de elevador', 'O Giovanni está no último andar.'),
    'guardas-hideout': ('Lutando contra os guardas', 'Os dois abrem a porta do chefe.'),
    'guardas-hideout2': ('Lutando contra o segundo guarda', 'Os dois abrem a porta do chefe.'),
    'giovanni-1': ('Giovanni no esconderijo', 'O chefe da Equipe Rocket, primeira de três vezes.'),
    'silph-scope': ('Pegando o SILPH SCOPE', 'Mostra os fantasmas da torre de Lavender.'),
    'sair-hideout': ('Saindo do esconderijo', 'De volta pelo elevador.'),
    'cut-rota16': ('Cortando a árvore da Rota 16', 'Atrás dela mora quem ensina FLY.'),
    'hm02': ('Pegando o FLY', 'Voar encurta o resto do jogo.'),
    'saffron': ('Entrando em Saffron', 'O guarda aceita o chá.'),
    'cut-vermilion': ('Cortando a árvore do ginásio', 'O Surge fica atrás dela.'),
    'tucker': ('Lutando contra Tucker', 'Está no caminho das lixeiras.'),
    'baily': ('Lutando contra Baily', 'Está no caminho das lixeiras.'),
    'lixeiras': ('Procurando os botões nas lixeiras', 'O segundo fica sempre ao lado do primeiro. Errou, recomeça.'),
    'surge': ('Ginásio 3: Lt. Surge', 'DIG não dá chance aos elétricos.'),
    'rival-tower': ('Rival na torre de Lavender', 'Cinco Pokémon, sem Centro por perto.'),
    'cura-torre': ('Curando na zona protegida', 'Um círculo no quinto andar cura o time de graça.'),
    'marowak': ('O fantasma da torre', 'É a Marowak, e dela não dá para fugir.'),
    'rockets-torre': ('Enfrentando os Rockets da torre', 'São três, no último andar.'),
    'fuji': ('Salvando o senhor Fuji', 'Ele leva o robô para a casa dele.'),
    'flauta': ('Recebendo a flauta', 'A POKé FLUTE acorda o Snorlax que fecha a estrada.'),
    'snorlax': ('Acordando o Snorlax', 'Toca a flauta e foge da luta.'),
    'safari': ('Entrando na Safari Zone', 'Lá dentro está o SURF.'),
    'dentes': ('Procurando os dentes de ouro', 'O guarda da reserva perdeu e troca por STRENGTH.'),
    'hm03': ('Pegando o SURF', 'O melhor golpe do Blastoise nesta rota.'),
    'sair-safari': ('Saindo da Safari Zone', 'Pelo menu, que é na hora.'),
    'hm04': ('Devolvendo os dentes de ouro', 'Em troca, STRENGTH para empurrar pedras.'),
    'koga': ('Ginásio 5: Koga', 'Veneno e explosões: SURF depressa.'),
    'surf-cinnabar': ('Surfando até Cinnabar', 'Pela Rota 21, direto de Pallet.'),
    'mansao': ('Entrando na mansão abandonada', 'A chave do ginásio está no porão.'),
    'chave-secreta': ('Procurando a chave secreta', 'Cada estátua abre umas portas e fecha outras.'),
    'tm14': ('Pegando a TM14', 'BLIZZARD, para a Erika e os dragões do Lance.'),
    'sair-mansao': ('Cavando para fora da mansão', 'DIG sai na hora.'),
    'blaine': ('Ginásio 7: Blaine', 'As portas abrem com perguntas. Depois é água contra fogo.'),
    'recusar-bill': ('Dizendo não ao Bill', 'A viagem que ele oferece não serve para zerar.'),
    'cut-celadon': ('Entrando no ginásio de Celadon', 'Mais uma árvore no caminho.'),
    'erika': ('Ginásio 4: Erika', 'Planta ganha de água, então vai de BLIZZARD.'),
    'silph-5f': ('Subindo a Silph Co.', 'A Equipe Rocket tomou o prédio.'),
    'card-key': ('Pegando o cartão das portas', 'Abre as salas trancadas da Silph.'),
    'rival-silph': ('Rival na Silph Co.', 'BLIZZARD em quase todos.'),
    'lapras': ('Ganhando uma Lapras', 'Um funcionário dá de presente. Reforço para a Liga.'),
    'giovanni-2': ('Giovanni na Silph Co.', 'Segunda de três vezes.'),
    'presidente': ('Falando com o presidente da Silph', 'Agradecimento rápido.'),
    'sair-silph': ('Saindo da Silph Co.', 'O prédio está livre.'),
    'sabrina-ginasio': ('Entrando no ginásio de Saffron', 'Os Rockets da porta sumiram.'),
    'sabrina': ('Ginásio 6: Sabrina', 'O caminho dos teleportes foi decorado.'),
    'doces': ('Usando os RARE CANDY que sobraram', 'A última subida de nível antes do fim.'),
    'giovanni-3': ('Ginásio 8: Giovanni', 'A última insígnia. Terra perde para água.'),
    'rival-r22': ('Rival na Rota 22', 'O último encontro antes da Liga.'),
    'rota23': ('Subindo a Rota 23', 'Guardas conferem as oito insígnias.'),
    'vr-1f': ('Empurrando pedras na Victory Road', 'Cada pedra tem o lugar certo.'),
    'vr-2f': ('Victory Road, segundo andar', 'Mais pedras e interruptores.'),
    'vr-3f': ('Victory Road, terceiro andar', 'Mais pedras e interruptores.'),
    'vr-buraco': ('Jogando a pedra no buraco', 'E caindo atrás dela.'),
    'vr-2f-b': ('Empurrando a pedra que caiu', 'São 19 passos até o interruptor.'),
    'indigo': ('Chegando ao Indigo Plateau', 'A Liga Pokémon fica aqui.'),
    'lorelei': ('Liga: Lorelei', 'Primeira das cinco lutas seguidas.'),
    'bruno': ('Liga: Bruno', 'SURF em todo mundo.'),
    'agatha': ('Liga: Agatha', 'BITE nos fantasmas.'),
    'lance': ('Liga: Lance', 'BLIZZARD nos dragões.'),
    'campeao': ('A final: o rival é o campeão', 'Falta só esta.'),
    'hall': ('Entrando no Hall da Fama', 'Zerou.'),
}
ITEM = {'ppup-celadon': 'PP UP', 'ppup-hideout': 'PP UP', 'pepita-hideout': 'NUGGET', 'eter-hideout': 'MAX ETHER', 'eterno-r17': 'RARE CANDY', 'revive-r17': 'MAX REVIVE', 'restore-safari': 'FULL RESTORE', 'proteina-safari': 'PROTEIN',
        'restore-mansao': 'FULL RESTORE', 'elixir-silph': 'ELIXIR', 'eter-r23': 'MAX ETHER', 'restore-r23': 'FULL RESTORE', 'restore-vr': 'FULL RESTORE', 'revive-vr': 'MAX REVIVE', 'elixir-r23': 'MAX ELIXIR'}


def _cidade(id):
    k = re.sub(r'\d+$', '', id.split('-')[-1]); c = CIDADE.get(k if k in CIDADE else id.split('-')[-1])
    return c


def passo(id, tipo=''):
    """(o que está fazendo, por quê) para um passo da rota."""
    if not id: return 'Preparando a partida', ''
    if id in PASSOS: return PASSOS[id]
    c = _cidade(id); em = EM.get(c, 'em %s' % c) if c else ''
    if id.startswith('curar-antes'): return 'Curando antes da luta', 'Vida e golpes cheios para o que vem agora.'
    if id.startswith('curar') and c: return 'Curando o time %s' % em, 'Se perder uma luta, é para cá que ele volta.'
    if id == 'curar-snorlax': return 'Curando o time em Celadon', 'Depois vem a Ciclovia inteira sem Centro Pokémon.'
    if id.startswith('loja') and c: return 'Fazendo compras %s' % em, 'A lista já vem pronta, por ordem de importância.'
    if id.startswith('vende'): return 'Vendendo o que não vai usar', 'Dinheiro vira poção e REVIVE.'
    if id.startswith('voar') and c: return 'Voando para %s' % c, 'FLY poupa o caminho inteiro a pé.'
    if id.startswith('ensinar'): return 'Ensinando %s' % re.sub(r'\d+$', '', id[8:]).upper(), 'Golpe novo no time.'
    if id.startswith('doce'): return 'Pegando um RARE CANDY', 'Cada um vale um nível inteiro.'
    if id.startswith('preparo'): return 'Preparando a próxima luta da Liga', 'Poções e REVIVE entre uma luta e outra: aqui não há Centro.'
    if id in ITEM: return 'Pegando um %s' % ITEM[id], 'Está quase no caminho.'
    return {'curar': ('Curando o time', ''), 'luta': ('Lutando', ''), 'comprar': ('Fazendo compras', ''), 'pegar': ('Pegando um item', ''), 'usar_item': ('Usando um item', '')}.get(tipo, ('Seguindo a rota', ''))


def lugar(nome):
    """Nome do mapa como a página mostra: 'ROUTE 3' -> 'Rota 3', 'CERULEAN CITY' -> 'Cerulean'."""
    if not nome: return ''
    n = nome.replace('ROUTE ', 'Rota ').replace('POKéMON LEAGUE', 'Liga Pokémon').replace('POKéMON MANSION', 'Mansão').replace('POKéMON TOWER', 'Torre de Lavender').replace('VIRIDIAN FOREST', 'Floresta de Viridian').replace('UNDERGROUND PATH', 'Passagem subterrânea')
    n = re.sub(r' (CITY|TOWN|ISLAND)\b', '', n)
    return ' '.join(p if re.fullmatch(r'(B?\d+F|S\.S\.|\d+)', p) or not p.isupper() else p.capitalize() for p in n.split())


CLASSE = {'LEADER': 'o líder', 'ELITE FOUR': 'a Elite', 'CHAMPION': 'o rival', 'RIVAL': 'o rival', 'BOSS': 'o chefe', 'TEAM ROCKET': 'um Rocket'}
def adversario(luta):
    if not luta.get('treinador'): return 'um Pokémon selvagem'
    q = luta.get('quem')
    if not q: return 'um treinador'
    if q['classe'] in ('RIVAL', 'CHAMPION'): return 'o rival'
    if q['nome'] in ('GRUNT', ''): return 'um Rocket' if 'ROCKET' in q['classe'] else q['classe'].title()
    return q['nome'].title()


def decisao(luta):
    """(jogada, motivo) do último turno, a partir do que o robô calculou."""
    a = luta.get('acao'); p = luta.get('pensou') or {}; ele = (luta.get('ele') or {}).get('nome') or 'o adversário'
    if not a: return 'Olhando a tela', 'Lendo quem entrou e com quanta vida.'
    jog = {'golpe': a[1] if len(a) > 1 else '', 'item': a[1] if len(a) > 1 else '', 'trocar': 'Trocar de Pokémon', 'fugir': 'Fugir'}.get(a[0], a[0])
    if a[0] == 'fugir': return jog, 'Luta selvagem só gasta tempo.'
    if a[0] == 'item' and 'BALL' in jog.upper(): return jog, 'Este ele quer no time.'
    n, op, ch = p.get('lutas'), p.get('opcoes'), p.get('chance')
    if n and ch is not None:
        c = 'todas' if ch > .995 else '%d%%' % round(100 * ch)
        return jog, ('Simulou %d lutas comparando %d jogadas. Com esta, venceu %s.' % (n, op, c)) if op and op > 1 else 'Simulou %d lutas com esta jogada e venceu %s.' % (n, c)
    if (p.get('seg') or 0) >= .05: return jog, 'Pensou %s segundo antes de apertar.' % ('%.1f' % p['seg']).replace('.', ',')
    if a[0] == 'golpe' and luta.get('treinador'): return jog, 'Derruba %s agora: nem precisou simular.' % ele.capitalize()
    return jog, 'Decidiu pela regra rápida, sem simular.'
