#!/bin/sh
# O robô num contêiner Docker, sem sudo e sem abrir porta nenhuma.
#
#   linux/robo.sh montar                   cria a imagem (uma vez, e a cada versão nova)
#   linux/robo.sh ligar                    joga sem parar, transmite, e volta sozinho quando o computador reinicia
#   linux/robo.sh ligar --sem-transmissao  a mesma coisa, sem transmitir
#   linux/robo.sh desligar                 encerra a partida e para (não volta sozinho)
#   linux/robo.sh estado                   mostra se está ligado, o consumo e as últimas linhas
#
# "ligar" sempre começa uma partida nova. Antes, ponha a sua ROM em jogo/firered.gba.
# Para transmitir: o token da SUA página em segredos/token.txt e o endereço dela no arquivo linux/ambiente, assim:
#   ZERA_SERVIDOR=wss://NOME.pages.dev/transmitir
set -e
cd "$(dirname "$(realpath "$0")")/.."
NOME=ia-firered
case "$1" in
  montar) docker build -t ia-firered . ;;
  ligar)
    shift
    [ -f jogo/firered.gba ] || { echo "Falta a sua ROM em $PWD/jogo/firered.gba"; exit 1; }
    certa=$(sed -n "s/^SHA1_ROM = '\([0-9a-f]*\)'.*/\1/p" robo/config.py)
    [ "$(sha1sum jogo/firered.gba | cut -c1-40)" = "$certa" ] || { echo "Esta ROM não é a versão que o robô conhece (FireRed USA, revisão 1; SHA-1 $certa)."; exit 1; }
    mkdir -p estado segredos; touch linux/ambiente
    case " $* " in *" --sem-transmissao "*) ;; *)
      [ -s segredos/token.txt ] || { echo "Falta o token da sua página em segredos/token.txt. Para só jogar: ligar --sem-transmissao"; exit 1; }
      grep -q '^ZERA_SERVIDOR=wss://' linux/ambiente || { echo "Falta a linha ZERA_SERVIDOR=wss://NOME.pages.dev/transmitir em linux/ambiente. Para só jogar: ligar --sem-transmissao"; exit 1; } ;;
    esac
    docker rm -f "$NOME" >/dev/null 2>&1 || true
    # No máximo 2 núcleos e 3 GB; na disputa por CPU, os outros programas ganham (cpu-shares 256 contra 1024).
    docker run -d --name "$NOME" --restart unless-stopped --init --stop-timeout 40 \
      --cpus 2 --cpu-shares 256 --memory 3g --memory-swap 3g --pids-limit 400 \
      --cap-drop ALL --security-opt no-new-privileges \
      --log-opt max-size=5m --log-opt max-file=3 \
      --user "$(id -u):$(id -g)" --group-add 1000 -e TZ="${TZ:-America/Sao_Paulo}" --env-file linux/ambiente \
      -v "$PWD/jogo:/jogo:ro" -v "$PWD/segredos:/segredos:ro" -v "$PWD/estado:/estado" \
      ia-firered "$@" ;;
  desligar) docker stop "$NOME" ;;
  estado)
    docker ps -a --filter "name=^$NOME\$" --format '{{.Names}}: {{.Status}}'
    docker stats --no-stream --format 'CPU {{.CPUPerc}}  memória {{.MemUsage}}' "$NOME"
    docker logs --tail 12 "$NOME" ;;
  *) sed -n '2,12p' "$0" ;;
esac
