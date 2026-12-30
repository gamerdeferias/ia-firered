#!/bin/sh
# O que roda dentro do contêiner: confere a ROM, gera os dados na primeira vez e joga sem parar.
python preparar.py || exit 1
# arquivo PARAR = pausa: volta a jogar quando ele sumir
while [ -e "$ZERA_ESTADO/PARAR" ]; do sleep 20; done
exec python -u transmissao/maratona.py "$@"
