"""Como está a partida, em português simples.

    python andamento.py    diz em que ponto do jogo o robô está agora"""
import ctypes, glob, json, os, subprocess, sys, time
RAIZ = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(RAIZ, 'robo'), os.path.join(RAIZ, 'transmissao')]
import config, rota, textos

ORDEM = [p.id for p in rota.ROTA]


def hms(s): return '%d:%02d:%02d' % (s // 3600, s // 60 % 60, s % 60)


def frase(linha):
    """Uma linha do registro -> 'tempo  passo tal de 202  o que está fazendo'."""
    d = json.loads(linha); p = d.get('passo')
    if 'zerou' in d: return '%s  ZEROU! Hall da Fama, com %d derrota(s) no caminho.' % (hms(d['zerou']), d['derrotas'])
    if p not in ORDEM: return None
    n = ORDEM.index(p); que, porque = textos.passo(p, rota.ROTA[n].tipo); insig = sum(textos.passo(i, '')[0].startswith('Ginásio ') for i in ORDEM[:n])
    return '%s  passo %3d de %d, %d insígnia(s)  %s. %s' % (hms(d['t']), n + 1, len(ORDEM), insig, que, porque)


def linhas(arq):
    try:
        with open(arq, encoding='utf-8') as f: return [l for l in f.read().split('\n')[:-1] if l]        # a última pode estar pela metade
    except OSError: return []


def jogar():
    """Abre uma partida com a janela à vista e vai contando o que acontece. Devolve o código de saída do robô."""
    os.makedirs(config.LOGS, exist_ok=True); base = os.path.join(config.LOGS, 'partida-' + time.strftime('%Y%m%d-%H%M%S')); dito = ''; n = 0
    print('\nO emulador vai abrir e o robô vai jogar sozinho, do começo ao fim.')
    print('Na velocidade normal leva umas 3 horas e 10 minutos. Pode usar o computador, mas não feche nem clique na janela do jogo.')
    print('Para parar, feche esta janela ou aperte Ctrl+C. A partida não fica salva: a próxima começa do zero.\n', flush=True)
    with open(base + '.txt', 'w', encoding='utf-8') as saida:
        p = subprocess.Popen([sys.executable, '-u', os.path.join(RAIZ, 'robo', 'jogar.py'), '--janela', '--registro', base + '.jsonl'] + sys.argv[2:], stdout=saida, stderr=saida)
        if os.name == 'nt': ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)                    # o computador não dorme no meio da partida (só enquanto este programa roda)
        import maratona; g = maratona.Grupo(); g.poe(p)                                                  # fechar a janela preta fecha também o emulador
        try:
            while True:
                acabou = p.poll() is not None; novas = linhas(base + '.jsonl')
                for l in novas[n:]:
                    f = frase(l)
                    if f and f.split('  ', 1)[1] != dito: dito = f.split('  ', 1)[1]; print(f, flush=True)
                n = len(novas)
                if acabou: break
                time.sleep(1)
        except KeyboardInterrupt: p.wait(20); print('\nPartida encerrada.'); return 0
    if p.returncode not in (0, 3):
        with open(base + '.txt', encoding='utf-8', errors='replace') as f: fim = f.read().strip().split('\n')[-12:]
        print('\nA PARTIDA PAROU POR UM ERRO. Copie o texto abaixo e cole para o seu Claude:\n\n  ' + '\n  '.join(fim) + '\n\nO registro inteiro está em ' + base + '.txt')
    return p.returncode


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    arqs = sorted(glob.glob(os.path.join(config.LOGS, 'partida-*.jsonl')), key=os.path.getmtime); boas = [f for f in map(frase, linhas(arqs[-1])[-200:]) if f] if arqs else []
    if not boas: sys.exit('Ainda não há notícia de partida. Se ela acabou de abrir, espere dois minutos e tente de novo.')
    parado = time.time() - os.path.getmtime(arqs[-1]); print(boas[-1]); print('Última notícia do robô há %d segundos.%s' % (parado, ' A partida deve ter acabado ou parado.' if parado > 600 else ''))
