# O robô no Linux: Ubuntu + Mono + BizHawk + uma tela de mentira (Xvfb). Ver linux/robo.sh.
# A ROM e o token NÃO entram na imagem: chegam por volume, só para leitura, quando o contêiner abre.
FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends mono-complete libgdiplus libopenal1 liblua5.4-0 lsb-release procps ncurses-bin xvfb python3 python3-venv ca-certificates curl tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && install -d -m 1777 /tmp/.X11-unix

# Emulador: só do lançamento oficial, conferido pela soma publicada lá.
ARG BIZHAWK=2.11.1
ARG BIZHAWK_SHA256=38c9c12287e337a0a6923fd527767c853457d61d71e7d8ad1a772d64ce8bc93f
RUN curl -fsSL -o /tmp/b.tgz "https://github.com/TASEmulators/BizHawk/releases/download/${BIZHAWK}/BizHawk-${BIZHAWK}-linux-x64.tar.gz" \
 && echo "${BIZHAWK_SHA256}  /tmp/b.tgz" | sha256sum -c - \
 && mkdir /opt/bizhawk && tar -xzf /tmp/b.tgz -C /opt/bizhawk --strip-components=1 && rm /tmp/b.tgz \
 && chown -R ubuntu:ubuntu /opt/bizhawk && chmod -R g+rwX /opt/bizhawk

WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/py && /opt/py/bin/pip install --no-cache-dir -r requirements.txt
COPY robo robo
COPY transmissao transmissao
COPY testes testes
COPY preparar.py linux/entrada.sh ./
RUN chmod -R a+rX /app && /opt/py/bin/python testes/testa_bibliotecas.py

ENV PATH=/opt/py/bin:$PATH PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp TERM=dumb \
    ZERA_ROM=/jogo/firered.gba ZERA_EMULADOR=/opt/bizhawk ZERA_ESTADO=/estado ZERA_DADOS=/estado/dados ZERA_TOKEN=/segredos/token.txt
USER ubuntu
ENTRYPOINT ["sh", "/app/entrada.sh"]
