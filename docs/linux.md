# No Linux, com Docker

Só em processador Intel ou AMD de 64 bits (não serve em Raspberry Pi).

```
git clone https://github.com/gamerdeferias/ia-firered
cd ia-firered
cp SUA_ROM.gba jogo/firered.gba
sh linux/robo.sh montar
sh linux/robo.sh ligar --sem-transmissao
```

O `montar` baixa o Ubuntu, o Mono e o BizHawk oficial (conferido por SHA-256). O emulador abre numa tela de mentira, então serve para computador sem monitor. O `ligar` joga uma partida atrás da outra e volta sozinho quando o computador reinicia; se já houver uma partida em andamento, ela é encerrada e outra começa do zero. `estado` mostra o que está acontecendo e `desligar` para.

O contêiner não abre porta nenhuma e fica limitado a 2 núcleos e 3 GB. Medido em velocidade normal: uns 0,8 núcleo, 900 MB e 59,7 quadros por segundo, com as mesmas imagens do Windows, ponto por ponto. Aqui o `config.json` não vale; para jogar sem limite de velocidade, escreva `ZERA_VELOCIDADE=6400` no arquivo `linux/ambiente`.
