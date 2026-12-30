# IA-firered

Um robô que zera Pokémon FireRed sozinho, do NEW GAME ao Hall da Fama. Ele só vê a tela e só aperta botão, como uma pessoa. O código foi todo escrito pelo Claude Code, a inteligência artificial de programação da Anthropic.

- **Assista ao vivo:** https://gamerdeferias.pages.dev
- **Veja o vídeo (13 min):** https://youtu.be/xm7yIbDFuZg
- **Siga o canal:** [YouTube](https://www.youtube.com/@gamerdeferias) e [Instagram](https://www.instagram.com/gamerdeferias/)

## Faça o seu Claude zerar

Você não precisa saber programar. O Claude instala, resolve o que faltar e coloca o robô para jogar no seu computador.

**Você vai precisar de:**

- um computador com Windows 10 ou 11;
- um plano pago do Claude (o grátis não inclui o Claude Code);
- a sua cópia do jogo: Pokémon FireRed em inglês, versão 1.1, em arquivo `.gba` ou `.zip`. **O jogo não vem neste projeto.**

**1. Instale o aplicativo do Claude:** https://claude.com/download

**2. Abra a aba Code.** Escolha **Local**, clique em **Open folder…** e crie uma pasta nova e vazia, por exemplo `robo-pokemon`.

**3. Cole este pedido e envie:**

```
Baixe o projeto https://github.com/gamerdeferias/ia-firered nesta pasta, leia o arquivo CLAUDE.md e me ajude a fazer o robô zerar Pokémon FireRed no meu computador. Eu não sei programar: explique tudo em português simples, um passo de cada vez.
```

O Claude pede a sua permissão antes de instalar cada coisa e avisa a hora de colocar o jogo na pasta. Depois o emulador abre e o robô joga sozinho. Uma partida inteira leva umas 3 horas e 10 minutos.

## Sem o Claude

1. Clique no botão verde **Code**, no alto desta página, e em **Download ZIP**.
2. Clique com o botão direito no arquivo baixado e em **Extrair tudo**.
3. Coloque o seu jogo na pasta `jogo`.
4. Dê dois cliques no `JOGAR.bat`. Ele instala o que falta e começa a partida.

Se o Windows mostrar "O Windows protegeu o computador", é porque o arquivo veio da internet. Clique em **Mais informações** e em **Executar assim mesmo**.

## Perguntas comuns

**O robô aprende jogando?** Não. Ele não é aprendizado de máquina e não melhora de uma partida para a outra. O Claude escreveu um programa que lê a tela, segue uma rota estudada antes e faz contas nas lutas.

**Gasta o meu plano do Claude enquanto joga?** Não. O Claude só trabalha na instalação e quando você fala com ele. Quem joga é o programa, no seu computador.

**Posso usar o computador durante a partida?** Pode. Só não feche nem clique na janela do jogo. O computador não dorme sozinho durante a partida, mas, se for notebook, deixe na tomada e com a tampa aberta.

**Posso parar e continuar depois?** Não. Ele sempre joga do começo ao fim, de uma vez.

**Dá para ir mais rápido?** Dá: peça ao Claude para tirar o limite de velocidade. A partida cai para cerca de 1 hora.

**A minha partida aparece no site?** Não. O site mostra só o robô do canal. A sua fica no seu computador, e nada é enviado para a internet.

**Funciona em Mac, celular ou em outro Pokémon?** Não. Só em Windows e [Linux](docs/linux.md), e só com essa versão do FireRed.

**Dá para fazer isso com outro jogo?** Dá, mas é um projeto novo. Veja [como pedir ao Claude](docs/outro-jogo.md).

## Deu errado?

Copie a mensagem que apareceu e cole para o seu Claude: ele sabe onde procurar. Sem o Claude, [abra um aviso aqui](https://github.com/gamerdeferias/ia-firered/issues) com a mensagem. Não mande o arquivo do jogo.

| Apareceu | O que fazer |
|---|---|
| Falta o Python | Instale pela página que abriu e clique de novo no `JOGAR.bat` |
| O arquivo não serve | É outra versão do jogo. A mensagem diz qual é a sua e qual é a certa |
| Falta o Visual C++ | Instale pelo endereço da mensagem. É da Microsoft |
| O emulador não abriu | Abra o `EmuHawk.exe`, na pasta `emulador`, veja o que ele pede e feche |

## Para quem programa

| Assunto | Onde |
|---|---|
| Como o robô enxerga, anda e luta | [docs/como-funciona.md](docs/como-funciona.md) |
| Instalar à mão e opções | [docs/instalar-a-mao.md](docs/instalar-a-mao.md) |
| Linux, com Docker | [docs/linux.md](docs/linux.md) |
| Ter a sua página ao vivo | [docs/publicar-a-pagina.md](docs/publicar-a-pagina.md) |
| Testes | [docs/testes.md](docs/testes.md) |
| A rota, com o porquê de cada escolha | [robo/ROTA.md](robo/ROTA.md) |

## Aviso

Projeto de fã, não oficial. Não tem ligação com Nintendo, Game Freak, Creatures, The Pokémon Company ou Anthropic. Pokémon e os nomes citados são marcas dos seus donos. Nada do jogo está aqui: nem ROM, nem save, nem imagem, nem mapa.

Licença do código: [MIT](LICENSE). Ela vale para o código deste repositório, não para o jogo. A fonte Barlow, usada na página, tem licença própria (`site/public/fontes/OFL.txt`).
