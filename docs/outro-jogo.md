# Um robô para outro jogo

Este robô só sabe FireRed: a rota, os mapas e as contas das lutas são desse jogo. Para outro, o caminho é pedir um projeto novo ao Claude. Dá trabalho de verdade: conte com vários dias de idas e vindas, não com um pedido só.

## Antes de começar

- **Jogo de um jogador só.** Muitos jogos on-line proíbem robô nos termos de uso, e a conta pode ser banida.
- **A sua cópia do jogo**, rodando num emulador ou no próprio computador.
- **Um objetivo que dá para conferir**, como "chegar aos créditos" ou "passar da fase 3".

## Os dois jeitos

| Jeito | Bom para | Exemplo |
|---|---|---|
| **Programa com regras.** O Claude estuda o jogo e escreve o que fazer em cada situação | jogos de turno, RPG, quebra-cabeça | este projeto |
| **Aprendizado de máquina.** Uma rede neural joga milhares de vezes e vai melhorando | plataforma, corrida, reflexo | um jogo como Super Mario World |

## Um pedido para começar

Abra uma pasta nova na aba **Code** e cole, trocando o que está entre colchetes:

```
Quero um robô que jogue [NOME DO JOGO] sozinho, até [OBJETIVO], no meu computador com Windows. Tenho a minha cópia do jogo, em [ONDE ESTÁ]. Não sei programar.

Regras: ele só pode ver a tela e apertar botão, como uma pessoa. Não pode ler a memória do jogo nem usar trapaça.

Antes de programar, me explique em português simples como você faria, qual é a parte mais difícil e qual seria o primeiro teste pequeno. Use como referência https://github.com/gamerdeferias/ia-firered.
```

## O que ajudou neste projeto

1. **Um passo pequeno de cada vez.** Primeiro abrir o jogo e apertar um botão. Depois ler um texto da tela. Só então andar.
2. **Peça para ver.** "Me mostre a tela na hora em que deu errado" resolve mais do que descrever o erro.
3. **Guarde o que funcionou.** Peça ao Claude para anotar num arquivo o que já descobriu: a conversa seguinte começa dali.
4. **Prove do começo ao fim.** Funcionar num pedaço não quer dizer que a partida inteira passa. Deixe rodar várias vezes seguidas.
5. **Grave desde o começo.** As primeiras tentativas, as piores, são a melhor parte do vídeo.
