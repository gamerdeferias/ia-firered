# Testes

Nenhum abre o emulador, e só o `testa_cura.py` e o `testa_repetido.py` precisam dos dados da ROM.

| Teste | O que confere |
|---|---|
| `python testes/testa_bibliotecas.py` | todas as bibliotecas que o código usa estão instaladas |
| `python testes/testa_cura.py` | em toda a rota, o robô só vai se curar onde consegue voltar (precisa dos mapas, feitos por `preparar.py`) |
| `python testes/testa_repetido.py` | com dois Pokémon iguais no time, o robô sabe qual caiu, qual lutar e em qual usar o item (precisa da ROM em `jogo`) |
| `python testes/testa_maratona.py` | o laço de partidas, com um robô falso (uns 2 minutos) |
| `node testes/contagem.mjs` | o contador de visitas |
| `python testes/testa_transmissao.py` | transmissão e página, contra o servidor local |

O último precisa do servidor ligado. Antes: `python transmissao/gerar_token.py` e, em outro terminal, dentro de `site`, `npm install` e `npm run local`.
