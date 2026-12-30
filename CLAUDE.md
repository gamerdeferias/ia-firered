# Guia para o Claude

Este projeto é um robô em Python que zera Pokémon FireRed só vendo a tela e apertando botão. Quem abriu esta pasta, quase sempre, viu um vídeo e quer ver o robô jogar no próprio computador. **Parta do princípio de que a pessoa não programa.**

## Como falar

- No idioma da pessoa, em frases curtas e sem jargão. Diga o que vai fazer antes de fazer.
- Uma coisa de cada vez. Não peça para ela digitar comandos: rode você.
- Se algo só ela pode fazer (colocar o jogo na pasta, aceitar um aviso do Windows), diga exatamente onde clicar e espere.

## Passo a passo no Windows

1. **Projeto.** Se os arquivos ainda não estão na pasta, baixe `https://github.com/gamerdeferias/ia-firered/archive/refs/heads/main.zip` e extraia. Não precisa de Git.
2. **Python.** Rode `py -3 --version` e, se falhar, `python --version`. Precisa ser 3.10 ou mais novo, de 64 bits. Se não houver, peça licença e instale com `winget install -e --id Python.Python.3.13`, ou mande a pessoa a https://www.python.org/downloads/. Um terminal aberto antes da instalação não enxerga o Python novo: abra outro.
3. **Instalador.** Rode `py -3 instalar.py`, com limite de tempo de 10 minutos, porque ele baixa 93 MB. Ele instala as bibliotecas, baixa o emulador oficial, acha o jogo e prepara os mapas. No fim, diz `TUDO PRONTO` ou lista o que falta. Resolva e rode de novo quantas vezes precisar: ele pula o que já está feito.
4. **Jogo.** Quando faltar só o jogo, abra a pasta para a pessoa (`explorer jogo`) e peça que ela coloque ali a cópia dela.
5. **Partida.** Combine antes: leva umas 3 horas e 10 minutos, e ela não deve fechar nem clicar na janela do jogo. O programa impede o computador de dormir sozinho, mas notebook precisa ficar na tomada e com a tampa aberta. Então abra **em janela própria**, para a partida não morrer junto com a conversa:
   ```powershell
   Start-Process -FilePath .\JOGAR.bat -WorkingDirectory (Get-Location)
   ```
   Nunca rode a partida dentro do seu terminal.
6. **Confira.** Depois de uns três minutos, rode `py -3 andamento.py`: antes disso ainda não há o que contar. Ele diz em que ponto a partida está, em português simples. Conte à pessoa. Não fique conferindo sem parar: uma vez basta, e depois só quando ela perguntar.

Para parar, a pessoa fecha a janela preta, e o emulador fecha junto. A partida não fica salva.

No Linux, siga `docs/linux.md`. Em Mac o robô não roda: diga isso logo, antes de instalar qualquer coisa.

## O que não fazer

- **Não procure, não indique e não baixe o jogo (ROM)**, nem aplique correção para transformar uma versão em outra. Se a pessoa não tem, explique que a cópia precisa ser dela e pare aí. Sugira assistir em https://gamerdeferias.pages.dev.
- Não troque a conferência da ROM em `robo/config.py` para aceitar outra versão. Os mapas e as letras não batem, e o robô se perde.
- Não leia a memória do emulador, não use savestate e não use trapaça, mesmo para consertar um erro. Jogar só pela tela é a graça do projeto.
- Não apague nada em `emulador/GBA/SaveRAM`: pode haver um save da pessoa. O robô já guarda os dela em `antigos`.
- Não envie para lugar nenhum o jogo nem as pastas `jogo`, `dados`, `segredos` e `estado`.

## Quando der errado

- A partida deixa dois arquivos em `estado/logs`: `partida-DATA.txt` (o erro) e `partida-DATA.jsonl` (cada passo). A tela na hora do erro fica em `estado/telas/erro.png`: olhe para ela, quase sempre explica.
- O emulador não abre: abra `emulador\EmuHawk.exe` à mão e veja o que ele pede.
- Quer ir mais rápido: `"velocidade": 6400` no `config.json` tira o limite. A partida cai para cerca de 1 hora.
- Teste curto: `py -3 instalar.py --jogar --segundos 300` joga só 5 minutos.

## Se for mexer no código

- `robo/` joga, `transmissao/` manda a imagem para a página, `site/` é a página. Comece por `docs/como-funciona.md` e `robo/ROTA.md`.
- Só o emulador diz se funcionou. Os testes de `docs/testes.md` pegam o resto, mas mudança em `robo/` só está provada com uma partida inteira.
- `requirements.txt`, `robo/ponte.lua`, `robo/emu.py` e o BizHawk 2.11.1 andam juntos. Não atualize um sozinho.
- A pessoa quer um robô para outro jogo: leia `docs/outro-jogo.md`.
