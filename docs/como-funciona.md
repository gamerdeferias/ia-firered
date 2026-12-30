# Como funciona

**Não é aprendizado de máquina.** Não há treino nem rede neural, e o robô não melhora de uma partida para a outra. É um programa comum em Python: lê a tela, segue uma rota pronta e faz contas nas lutas.

1. **Antes de jogar**, `preparar.py` tira da sua ROM os mapas, a fonte e as tabelas de treinadores e golpes. É o equivalente a estudar um detonado: durante a partida o programa sabe onde ficam as coisas, mas não o que está acontecendo.
2. **Olhos**: a cada passo ele recebe a tela, 240 por 160 pontos. `olho_mapa.py` descobre em que lugar do mapa está comparando a imagem com os mapas; `olho_texto.py` lê letra por letra, pela fonte do jogo; `olho_luta.py` lê nomes, níveis e barras de vida.
3. **Rota**: `rota.py` tem 202 passos, do quarto em Pallet ao campeão. O porquê de cada escolha está em [robo/ROTA.md](../robo/ROTA.md). `andar.py` acha o caminho e desvia de quem atravessa.
4. **Lutas**: `estrategia.py` tem uma regra rápida. Quando a jogada não é óbvia, `simulador.py` joga a mesma luta de algumas a centenas de vezes, sorteando o que a tela não mostra, e fica com a jogada que mais vence. O limite é de 0,2 segundo por decisão.
5. **Mãos**: `ponte.lua` roda dentro do emulador e só aceita apertar botões e mandar a tela. Não existe comando para ler memória, usar savestate ou trapaça.

No começo da partida ele espera um tempo sorteado, e isso muda toda a sorte do jogo.

## Tempos

Partidas gravadas em dezembro de 2026, sem perder nenhuma luta:

| Velocidade do emulador | Do NEW GAME ao Hall da Fama |
|---|---|
| normal (100%) | 3h11min39 |
| acelerada (sem limite) | 1h04min59 |

## As pastas

| Pasta ou arquivo | O que é |
|---|---|
| `JOGAR.bat`, `instalar.py`, `andamento.py` | instalar, jogar e acompanhar, para quem não programa |
| `robo/` | o jogador: olhos, rota, lutas e mãos |
| `transmissao/` | uma partida atrás da outra e o envio da imagem |
| `site/` | a página ao vivo e o servidor dela |
| `linux/`, `Dockerfile` | a instalação com Docker |
| `testes/` | testes que não precisam do jogo |
| `jogo/`, `emulador/`, `dados/`, `estado/`, `segredos/`, `config.json` | coisas do seu computador, que ficam fora do git |

## Limites conhecidos

- Só funciona com essa ROM exata. Outra revisão, idioma ou hack muda mapas e fonte.
- A rota é fixa: ele não inventa outro caminho e só joga com o Squirtle.
- Se perder uma luta, sobe de nível e tenta de novo; o tempo vai embora, mas a partida segue.
- No Windows, não feche nem mexa na janela do emulador durante a partida.
