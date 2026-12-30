"""Onde ficam as coisas nesta máquina: lê o config.json da raiz do projeto (ou o arquivo apontado por ZERA_CONFIG).

Caminho relativo vale a partir da pasta do config.json. O que não estiver no arquivo usa o padrão abaixo.
Uma variável de ambiente ZERA_NOME (ZERA_SERVIDOR, ZERA_VELOCIDADE...) vale mais que o arquivo.
Nada daqui vai para a página: a transmissão só manda os campos listados em transmissao/publico.py.
"""
import json, os, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARQUIVO = os.path.abspath(os.environ.get('ZERA_CONFIG') or os.path.join(RAIZ, 'config.json'))
PADRAO = {
    'rom': 'jogo/firered.gba',                            # a SUA cópia do jogo (FireRed USA, Rev 1)
    'emulador': 'emulador',                               # pasta do BizHawk (a que tem o EmuHawk.exe)
    'dados': 'dados',                                     # mapas, fontes e nomes tirados da ROM por preparar.py
    'estado': 'estado',                                   # registros, telas de depuração e histórico das partidas
    'token': 'segredos/token.txt',                        # senha do transmissor
    'servidor': 'ws://127.0.0.1:8787/transmitir',
    'velocidade': 100,                                    # % da velocidade do jogo; 6400 = sem limite
    'porta_emulador': 9955,
    'porta_palco': 9971,                                  # por onde o robô mostra a tela ao transmissor (só dentro do PC)
}
SHA1_ROM = 'dd5945db9b930750cb39d00c84da8571feebf417'

_c = dict(PADRAO)
if os.path.exists(ARQUIVO):
    _dica = 'No Windows, escreva os caminhos com barra normal. Exemplo: "D:/jogos/firered.gba".'
    try:
        with open(ARQUIVO, encoding='utf-8-sig') as _f: _c.update(json.load(_f))
    except ValueError as _x: sys.exit('Não consegui ler o config.json (linha %s). %s' % (getattr(_x, 'lineno', '?'), _dica))
    for _k in ('rom', 'emulador', 'dados', 'estado', 'token'):                        # "D:\\roms\\firered.gba" com barra simples: \r e \f viram outra coisa, calados
        if not str(_c[_k]).isprintable(): sys.exit('O caminho de "%s" no config.json está com a barra errada. %s' % (_k, _dica))
_c.update({k: os.environ['ZERA_' + k.upper()] for k in PADRAO if os.environ.get('ZERA_' + k.upper())}); _base = os.path.dirname(ARQUIVO)
def _pasta(k): return os.path.normpath(os.path.join(_base, os.path.expandvars(_c[k])))

ROM, EMULADOR, DADOS, ESTADO, TOKEN = (_pasta(k) for k in ('rom', 'emulador', 'dados', 'estado', 'token'))
SERVIDOR, VELOCIDADE, PORTA_EMULADOR, PORTA_PALCO = _c['servidor'], int(_c['velocidade']), int(_c['porta_emulador']), int(_c['porta_palco'])
LOGS, TELAS = os.path.join(ESTADO, 'logs'), os.path.join(ESTADO, 'telas')


def pronta(emulador=True):
    """Confere a ROM e o emulador. Devolve uma frase com o problema, ou None se está tudo certo."""
    import hashlib
    if emulador and not os.path.exists(os.path.join(EMULADOR, 'EmuHawk.exe')): return 'Não achei o EmuHawk.exe em %s. Baixe o BizHawk 2.11.1 e aponte "emulador" no config.json.' % EMULADOR
    if not os.path.exists(ROM): return 'Não achei a ROM em %s. Aponte "rom" no config.json para a sua cópia do jogo.' % ROM
    with open(ROM, 'rb') as f: h = hashlib.sha1(f.read()).hexdigest()
    if h != SHA1_ROM: return 'Esta ROM não é a versão que o robô conhece (SHA-1 %s; o esperado é %s, FireRed USA Rev 1).' % (h, SHA1_ROM)
