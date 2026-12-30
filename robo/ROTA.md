# A rota: do NEW GAME ao Hall da Fama

O plano explicado. A versão que o jogador executa é `rota.py` (`ROTA`, cerca de 200 passos); a que decide cada turno é `estrategia.py`. Se os dois discordarem deste texto, valem os `.py`.

## O plano em uma frase

**Squirtle sozinho luta por todos; os outros só servem para HM e para apanhar enquanto ele se cura.** O XP inteiro vai para um Pokémon, os RARE CANDY entram cedo (até o Blastoise antes do Giovanni do Hideout) e o dinheiro vira REVIVE, X SPECIAL e poção.

Por que Squirtle: ganha de Brock já no Nv 10 só com água, leva vantagem em Blaine, Giovanni (3 vezes), Lance (Blizzard) e quase não tem luta de ginásio ruim. É também o inicial do recorde sem glitch (cerca de 2 h, humano com reinícios à vontade). Com a mesma rota os outros dois não passam: Charmander ganha de Brock em 39% das vezes e da Misty em nenhuma; Bulbasaur cai para 58% no Koga e não ganha do Blaine. Pediriam um time maior, isto é, mais tempo.

## Tempo e nível em cada luta importante

- **Vitória**: 60 corridas simuladas inteiras, IV e natureza ao acaso, com a bolsa, o HP e o dinheiro que a rota dá de fato.
- **Tempo real**: relógio do jogo numa partida com uma versão anterior da rota, até onde as duas eram iguais; daí em diante é estimativa. A partida gravada inteira, já com esta rota, levou 3h11.

| Luta | Nível esperado | Mínimo para entrar | Vitória | Tempo de jogo |
|---|---|---|---|---|
| Rival no laboratório | 5 | – | 95 a 100% (perder não atrapalha: ele cura e segue) | 0h04 |
| Brock | 11 | 10 | 100% | 0h18 |
| Misty | 22 | 20 | 100% | 0h42 |
| Rival de Cerulean | 23 | 22 | 100% | 0h45 |
| Rival do S.S. Anne | 29 | 27 | 98 a 100% | 0h57 |
| Giovanni 1 (Hideout) | 37 | 33 | 100% | 1h28 |
| Lt. Surge | 37 | 35 | 100% | 1h37 |
| Rival da Torre | 38 | 33 | 100% | 1h42 |
| Koga | 42 | 40 | 100% | 2h02 |
| Blaine | 43 | 38 | 100% | 2h12 |
| Erika | 45 | 38 | 100% | 2h19 |
| Rival da Silph | 45 | 42 | 100% | 2h33 |
| Giovanni 2 (Silph) | 46 | 42 | 100% | 2h38 |
| Sabrina | 47 | 44 | 100% | 2h42 |
| Giovanni 3 (Viridian) | 53 | 47 | 100% | 2h50 |
| Rival da Rota 22 | 53 | 51 | 100% | 2h53 |
| Lorelei | 55 | 55 | 100% | 3h12 |
| Bruno | 56 | – | 100% | 3h15 |
| Agatha | 57 | – | 100% | 3h18 |
| Lance | 58 | – | 100% | 3h22 |
| Campeão | 59 | – | 98% | **cerca de 3h25** |

Corrida inteira sem perder nenhuma luta (fora o laboratório): 95 a 97% no simulador, em duas séries de 60. Com 60 corridas, uma derrota a mais ou a menos muda 1,7 ponto.

## O que mudou a chance de vitória

1. **REVIVE.** Quando o Blastoise cai, um ajudante entra, levanta o Blastoise, morre, e ele volta. Um único REVIVE leva o rival de Cerulean de 92% a 99,7% e o do navio de 89% a 99%. O primeiro está no chão do Mt. Moon, a 3 s do caminho. Por isso os ajudantes de Nv 4 valem ouro: cada um é uma volta a mais.
2. **Levantar também os ajudantes.** O Venusaur do campeão derruba o Blastoise de HP cheio com SolarBeam, então curar não adianta. Com o SolarBeam carregado entra um ajudante no lugar; quando só resta um, o turno serve para levantar outro. Sem isso a luta era perdida com 5 a 7 REVIVE parados na bolsa. Campeão no Nv 58: 91% → 98%.
3. **Doces cedo.** Blastoise antes do Giovanni 1: 72–92% → 98–100%. Guardar tudo para o fim dá 95% no navio e 98% em Cerulean e Koga; usar tudo cedo dá 90% no campeão. O meio-termo (cedo até o Hideout, o resto antes do Giovanni 3) é o melhor dos dois. O tempo total é o mesmo (156 a 158 min simulados).
4. **Misty antes do rival de Cerulean.** Ela é segura no Nv 20; o XP dela mais um doce levam ao Nv 23 contra o rival.
5. **HP acima de 90% e sem status antes de cada chefe** (`op['hp']`). Entrar no Koga com 80% custa de 7 a 12 pontos (os Koffing explodem).
6. **Anthony no lugar de Doug e Charlie.** 5 s de desvio, e o Liam deixa de ser a luta mais perigosa do começo.

7. **Item X só quando economiza golpe.** `estrategia.vale_x` conta quantos golpes faltam para derrubar o time inteiro do adversário, com e sem o item; só gasta o turno se ele se paga, e nunca mais de 2 seguidos. No jogo real o Giovanni 3 caiu de 8.700–9.400 para 5.400 quadros.

8. **Não curar para ficar no mesmo lugar.** Se a poção devolve só o que o próximo golpe tira e o risco de cair neste turno é pequeno, ele ataca. O gasto de FULL RESTORE no campeão caiu de 4,2 para 1,4 por luta, com a mesma chance de vitória.

## Trecho a trecho

**1. Pallet a Pewter (0h00–0h18).** Texto FAST, animação OFF, estilo SET. Capturar RATTATA (CUT) e PIDGEY ou SPEAROW (FLY) na Rota 1. Floresta: Anthony e Sammy. Em Pewter: Centro, Liam, Brock só com água.

**2. Mt. Moon (0h18–0h36).** Tênis na saída de Pewter. Rota 3 (três treinadores inevitáveis), RARE CANDY do 1F, Marcos, Rocket do B2F, **REVIVE em (24,6)**, Miguel e o fóssil. Na saída, MEGA PUNCH de graça no lugar de TACKLE. GEODUDE se aparecer (STRENGTH).

**3. Cerulean (0h36–0h52).** Comprar SUPER POTION, AWAKENING e ANTIDOTE. Luis, Diana, doce, curar, **Misty**, curar, **rival**, curar. Ponte da Pepita, Bill ("Help me out"), S.S. TICKET. Vender a NUGGET. Casa roubada: entrar por (30,11) e sair pelos fundos; o Rocket devolve a TM28 (DIG).

**4. S.S. Anne e Rock Tunnel (0h52–1h20).** PARLYZ HEAL e doces em Vermilion. Rival na escada, capitão (HM01), voucher, bicicleta em Cerulean, CUT na Rota 9. Rock Tunnel às escuras, sem Flash, pelo caminho do mapa.

**5. Celadon e Hideout (1h20–1h32).** Vender PP UP e TM03. **2 REVIVE e PARLYZ HEAL** no 2º andar, 10 X SPECIAL e 4 X SPEED no 5º. Chá com a velhinha da mansão. No Hideout: PP UP, NUGGET, RARE CANDY; **usar todos os doces (vira Blastoise)**; LIFT KEY, elevador até B4F, dois guardas, Giovanni. HM02 na Rota 16.

**6. Saffron, Surge e Torre (1h32–1h49).** HYPER POTION, FULL HEAL e REVIVE em Saffron. Lixeiras e Surge com DIG. Fly para Lavender: rival, zona pura do 5F cura de graça, Marowak, três Rockets, POKé FLUTE.

**7. Fuchsia (1h49–2h02).** Snorlax da Rota 16 (tocar e fugir), Ciclovia com três itens escondidos. Safari: SURF e GOLD TEETH, sair pelo RETIRE. STRENGTH. Koga com SURF e 1 X SPECIAL.

**8. Cinnabar (2h02–2h13).** Surf desde Pallet. Mansão: RARE CANDY escondido em (36,13) do 3F, chave, TM14 (BLIZZARD), sair com DIG. Quiz e Blaine. **Recusar o convite do Bill.**

**9. Erika, Silph e Sabrina (2h13–2h43).** Erika com Blizzard. 22 X SPECIAL e 8 X SPEED: é a última loja que vende os dois. Silph pelo elevador: 5F (CARD KEY), RARE CANDY, rival no 7F, **LAPRAS**, Giovanni no 11F. Entre os dois não há Centro: se SURF e BLIZZARD estiverem no fim, gastar o ELIXIR. Sabrina. Encher a bolsa em Saffron: 20 HYPER POTION (o Indigo não vende), 5 REVIVE e 4 FULL HEAL.

**10. Giovanni e Victory Road (2h43–3h08).** Doces que sobraram, Giovanni, EARTHQUAKE no lugar de DIG, rival da Rota 22, Rota 23, Victory Road.

**11. Liga (3h08–3h25).** 16 REVIVE e 2 FULL HEAL, e o que sobrar em MAX POTION. FULL RESTORE, não: com 20 REVIVE e 18 HYPER POTION a Liga inteira passa em 99% das simulações; com a bolsa do ensaio (9 REVIVE e 13 FULL RESTORE), em 92 a 96%. Se ninguém levantar os ajudantes caídos entre as lutas, esses números caem para 95% e 78%. Entre as lutas, `estrategia.preparar(mem, .9, liga=True)`: HP, status, PP do Blizzard e ajudantes caídos.

Itens X em cada luta (teto; `vale_x` pode usar menos). Medidos a partir de um ponto real de um ensaio, com os atributos e a bolsa do jogo:

- **Lorelei**: 4 X SPECIAL no Dewgong, que bate fraco, no máximo 2 seguidos. É mais rápido e gasta menos que 2 (192 s contra 245 s), porque o reforço dura até o fim da luta.
- **Bruno**: nenhum. Todos os planos ganham, e sem item sai mais barato.
- **Agatha**: 2 X SPECIAL e 1 X SPEED.
- **Lance**: 3 X SPECIAL. Paralisia: curar no máximo duas vezes na luta. Quando o BLIZZARD acaba, MAX ELIXIR ou ELIXIR dentro da luta: sem ele o Dragonite custou 19 turnos e 12 curas no jogo real.
- **Campeão**: 3 X SPECIAL contra Pidgeot, Alakazam, Rhydon e Gyarados; nunca contra o Venusaur.

## Se o time estiver fraco ou perder

`rota.plano_b(passo, nível, venceu, perdeu)` devolve os passos de treino: primeiro os treinadores pulados ali perto, depois o mato. O mínimo de cada luta está na tabela. Perder leva ao último Centro com metade do dinheiro; o XP fica e quem já caiu não volta a lutar. Depois de uma derrota ele sobe pelo menos 2 níveis antes de tentar de novo. Na Liga, uma derrota obriga a refazer as cinco lutas.

**Não vale reiniciar por um inicial ruim.** Com todos os IVs em 0 e natureza que tira ataque especial (o pior caso possível), só com a regra rápida, o navio ainda dá 98%, o Koga 89% e o campeão 88%. Com IVs em 5, 99%, 97% e 96%.

## Enigmas

- **Lixeiras do Surge**: 15 latas, x = 1, 3, 5, 7, 9 e y = 10, 12, 14. A 1ª trava é qualquer uma; a 2ª é sempre vizinha dela (cima, baixo ou lado). Errar a 2ª fecha e sorteia de novo.
- **Rocket Hideout**: LIFT KEY com o Rocket de B4F (4,2); elevador; os dois guardas abrem a porta.
- **Mansão**: 1F (8,33) → 2F (6,14) → 3F (8,3); estátua a partir de (12,6); buraco do 3F cai em 1F (19,22) → B1F (34,29); estátuas do B1F de (24,30) e (27,6); chave em (5,7). Cada estátua inverte todas as portas.
- **Quiz do Blaine**: sim, não, não, não, sim, não.
- **Silph Co.**: CARD KEY no 5F em (22,21); o elevador resolve o resto.
- **Sabrina**: o caminho dos teleportes não cruza treinador.
- **Victory Road**: cinco trechos de pedra, tecla por tecla em `rota.PEDRAS`. STRENGTH vale por andar.
- **Saffron** só abre com o chá; o ginásio de **Viridian**, com as outras sete insígnias.

## O que não foi conferido

- Regras de item e de troca da IA e naturezas dos Pokémon de treinador (só o Bulbasaur do laboratório bateu com o jogo).
- O simulador não conta selvagens nem esperas: no jogo real o relógio anda uns 30% a mais que os 156 min simulados. A coluna de tempo já usa o relógio real.
- As compras da Liga foram escolhidas só no simulador. A rota inteira já foi jogada de verdade do começo ao fim: 3h11 em velocidade normal e 1h05 acelerada, sem perder nenhuma luta.
