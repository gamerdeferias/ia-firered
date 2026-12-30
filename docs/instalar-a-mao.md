# Instalar à mão, no Windows

O `JOGAR.bat` e o `instalar.py` já fazem tudo isto. Esta página é para quem quer controlar cada passo ou usar um emulador que já tem.

Precisa da sua ROM: Pokémon FireRed USA/Europe, revisão 1 (SHA-1 `dd5945db9b930750cb39d00c84da8571feebf417`). Outra versão não funciona, e o programa avisa.

1. Instale o [Python](https://www.python.org/downloads/) 3.10 ou mais novo, de 64 bits.
2. Baixe o [BizHawk 2.11.1](https://github.com/TASEmulators/BizHawk/releases/tag/2.11.1), que é o emulador, e extraia numa pasta só para o robô. **Abra o `EmuHawk.exe` uma vez** e feche: se faltar alguma coisa no Windows (o Visual C++ Redistributable, por exemplo), é aí que ele avisa.
3. Baixe este projeto e abra o terminal dentro da pasta.
4. Instale as bibliotecas e crie o seu `config.json`:
   ```
   python -m pip install -r requirements.txt
   copy config.exemplo.json config.json
   ```
5. Abra o `config.json` no Bloco de Notas e ponha os seus caminhos, **com barra normal**:
   ```
   "rom": "D:/jogos/firered.gba",
   "emulador": "D:/BizHawk",
   ```
6. Prepare (uma vez) e jogue:
   ```
   python preparar.py
   python robo/jogar.py --janela
   ```

Sem o `--janela`, o emulador abre minimizado. Nos dois casos, não mexa na janela dele durante a partida. Fechar no meio perde a partida: a próxima começa do zero.

A cada partida o robô tira da frente os saves que encontrar na pasta do emulador, para começar em NEW GAME. Os seus vão para `GBA/SaveRAM/antigos`, com o nome "seu save ...", e nunca são apagados.

## Opções

| Quero | Como |
|---|---|
| jogar sem limite de velocidade | `"velocidade": 6400` no `config.json` |
| jogar só 5 minutos, para testar | `python robo/jogar.py --janela --segundos 300` |
| uma partida atrás da outra | `python transmissao/maratona.py --sem-transmissao` |
| saber em que ponto a partida está | `python andamento.py` |

## Assistir na página, no seu computador

É a mesma página do site, mostrando a **sua** partida. Nada vai para a internet. Precisa do [Node.js](https://nodejs.org) e dos passos acima (ou do `instalar.py`).

```
cd site
npm install
cd ..
python assistir.py
```

Abra http://127.0.0.1:8787 no navegador. O robô joga uma partida atrás da outra: recomeça se o emulador fechar ou o robô travar e, depois de 5 falhas curtas seguidas, para e espera 6 horas. Para encerrar, use Ctrl+C ou crie um arquivo `PARAR` na pasta `estado`.
