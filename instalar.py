"""Deixa tudo pronto para o robô jogar neste computador (Windows). Pode rodar quantas vezes quiser: ele pula o que já está feito.

    python instalar.py            instala o que falta e diz, no fim, se está pronto ou o que falta
    python instalar.py --jogar    a mesma coisa e, se estiver pronto, começa uma partida (é o que o JOGAR.bat faz)

O que ele faz: instala as bibliotecas do Python, baixa o emulador BizHawk do endereço oficial, acha o seu jogo na pasta "jogo",
cria o config.json e tira do jogo os mapas e as letras de que o robô precisa. O jogo em si ele não baixa: a cópia tem de ser sua."""
import glob, hashlib, os, shutil, subprocess, sys, urllib.request, zipfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
BIZHAWK = 'https://github.com/TASEmulators/BizHawk/releases/download/2.11.1/BizHawk-2.11.1-win-x64.zip'
BIZHAWK_SHA256 = 'dd7cbd5e205b09c5bce6afabc4f8aa525acc0bbeb9753b198a8db3fe6a5e5717'                    # a soma que o GitHub do BizHawk mostra
VISUAL_C = 'https://aka.ms/vs/17/release/vc_redist.x64.exe'
IDIOMA = {'E': 'inglês', 'S': 'espanhol', 'F': 'francês', 'D': 'alemão', 'I': 'italiano', 'J': 'japonês'}


def aqui(*p): return os.path.join(RAIZ, *p)
def soma(dados, tipo='sha1'): return hashlib.new(tipo, dados).hexdigest()


# Cada passo devolve None se deu certo, ou uma frase dizendo o que falta e o que fazer.

def python():
    if os.name != 'nt': return 'Este instalador é só para Windows. No Linux, siga o arquivo docs/linux.md. Em Mac o robô não roda.'
    if sys.version_info < (3, 10) or sys.maxsize < 2 ** 32: return 'O Python deste computador é antigo ou de 32 bits. Instale o mais novo, de 64 bits: https://www.python.org/downloads/'


def bibliotecas():
    r = subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--no-warn-script-location', '-r', aqui('requirements.txt')])
    if r.returncode: return 'As bibliotecas do Python não foram instaladas (o motivo está escrito acima). Confira a internet e tente de novo.'


def emulador():
    import config
    if not os.path.exists(os.path.join(config.EMULADOR, 'EmuHawk.exe')):
        if config.EMULADOR != aqui('emulador'): return 'O config.json diz que o emulador está em %s, mas não há EmuHawk.exe lá.' % config.EMULADOR
        zip_, nova = aqui('emulador.zip'), aqui('emulador.novo')
        try:
            print('      baixando o BizHawk 2.11.1 do endereço oficial (93 MB)...', flush=True)
            with urllib.request.urlopen(BIZHAWK, timeout=60) as r, open(zip_, 'wb') as f: shutil.copyfileobj(r, f, 1 << 20)
            with open(zip_, 'rb') as f:
                if soma(f.read(), 'sha256') != BIZHAWK_SHA256: return 'O emulador baixado veio diferente do oficial e foi descartado. Tente de novo.'
            shutil.rmtree(nova, ignore_errors=True)
            with zipfile.ZipFile(zip_) as z: z.extractall(nova)
            if os.path.isdir(config.EMULADOR) and not os.listdir(config.EMULADOR): os.rmdir(config.EMULADOR)
            os.rename(nova, config.EMULADOR)                                                             # só vira "emulador" quando está inteiro
        except OSError as x: return 'Não consegui baixar o emulador (%s). Confira a internet e tente de novo.' % x
        finally:
            if os.path.exists(zip_): os.remove(zip_)
    if not all(os.path.exists(os.path.join(os.environ.get('SystemRoot', 'C:/Windows'), 'System32', d)) for d in ('vcruntime140_1.dll', 'msvcp140.dll')):
        return 'Falta uma peça da Microsoft, o Visual C++, que o emulador usa. Instale daqui e tente de novo: ' + VISUAL_C


def que_jogo_e(d):
    """Uma frase sobre um arquivo que não é a versão certa, pelo que está escrito no começo dele."""
    if len(d) < 0xC0 or d[0xA0:0xA7] != b'POKEMON': return 'não é um jogo de Pokémon para Game Boy Advance'
    nome = {b'BPR': 'FireRed', b'BPG': 'LeafGreen', b'BPE': 'Emerald', b'AXV': 'Ruby', b'AXP': 'Sapphire'}.get(d[0xAC:0xAF], 'outro Pokémon'); letra = chr(d[0xAF])
    if nome != 'FireRed': return 'é o Pokémon %s, e o robô só conhece o FireRed' % nome
    if letra != 'E': return 'é o FireRed em %s, e o robô só lê o jogo em inglês' % IDIOMA.get(letra, 'outro idioma')
    if d[0xBC] != 1: return 'é o FireRed em inglês, mas na versão 1.%d; o robô precisa da 1.1' % d[0xBC]
    return 'parece o FireRed certo, mas o arquivo foi modificado (tradução, hack ou cópia com defeito)'


def jogo():
    import config
    if config.ROM != aqui('jogo', 'firered.gba') or os.path.exists(config.ROM):                          # já escolhido
        if not os.path.exists(config.ROM): return 'O config.json diz que o jogo está em %s, mas não há arquivo lá.' % config.ROM
        with open(config.ROM, 'rb') as f: d = f.read()
        return None if soma(d) == config.SHA1_ROM else 'O arquivo %s não serve: %s.' % (os.path.basename(config.ROM), que_jogo_e(d))
    outros = []
    for arq in sorted(glob.glob(aqui('jogo', '*')) + glob.glob(aqui('*.gba'))):
        dentro = []
        if arq.lower().endswith('.gba'):
            with open(arq, 'rb') as f: dentro = [f.read()]
        elif zipfile.is_zipfile(arq):
            with zipfile.ZipFile(arq) as z: dentro = [z.read(i) for i in z.infolist() if i.filename.lower().endswith('.gba') and i.file_size <= 1 << 26]
        for d in dentro:
            if soma(d) != config.SHA1_ROM: outros.append('%s %s' % (os.path.basename(arq), que_jogo_e(d))); continue
            with open(config.ROM, 'wb') as f: f.write(d)                                                 # uma cópia: o seu arquivo fica como estava
            print('      achei em', os.path.basename(arq)); return
    if outros: return 'O arquivo que está na pasta "jogo" não serve: ' + '; '.join(outros) + '.'
    return 'Falta o jogo. Ponha a sua cópia do Pokémon FireRed (arquivo .gba ou .zip) nesta pasta: ' + aqui('jogo')


def mapas():
    import config
    if not os.path.exists(config.ROM): return 'Os mapas ficam para depois: eles saem do jogo.'
    pronto = os.path.join(config.DADOS, 'pronto.txt'); fontes = [aqui('robo', f) for f in ('mapas.py', 'olho_texto.py', 'olho_luta.py', 'dados_rom.py')]
    if os.path.exists(pronto) and os.path.getmtime(pronto) > max(map(os.path.getmtime, fontes)): return
    print('      tirando os mapas e as letras do jogo (menos de um minuto)...', flush=True)
    if subprocess.run([sys.executable, aqui('preparar.py')], env=dict(os.environ, PYTHONUTF8='1')).returncode: return 'O preparo dos mapas falhou (o motivo está escrito acima).'
    with open(pronto, 'w', encoding='utf-8') as f: f.write('Dados prontos. Pode apagar a pasta inteira: o instalar.py faz de novo.\n')


def main():
    os.chdir(RAIZ); sys.path.insert(0, aqui('robo')); falta = []
    for f in (sys.stdout, sys.stderr): f.reconfigure(encoding='utf-8', errors='replace')
    print('\nIA-firered: preparando este computador\n')
    if not os.path.exists('config.json'): shutil.copyfile('config.exemplo.json', 'config.json')
    for n, (nome, passo) in enumerate((('Python', python), ('Bibliotecas', bibliotecas), ('Emulador', emulador), ('Jogo', jogo), ('Mapas', mapas)), 1):
        print('[%d de 5] %s' % (n, nome), flush=True); r = passo(); print('      ' + ('ok' if r is None else 'FALTA'), flush=True)
        if r: falta.append(r)
        if r and passo in (python, bibliotecas): break                                                   # sem isto o resto nem abre
    if falta: sys.exit('\nAINDA NÃO DÁ PARA JOGAR\n  - ' + '\n  - '.join(falta) + '\n')
    print('\nTUDO PRONTO.')
    if '--jogar' in sys.argv: import andamento; sys.exit(andamento.jogar())
    print('Para jogar: clique duas vezes no JOGAR.bat, ou rode: python instalar.py --jogar\n')


if __name__ == '__main__': main()
