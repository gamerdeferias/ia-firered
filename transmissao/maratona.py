"""A maratona: uma partida atrás da outra, sem ninguém cuidando.

    python transmissao/maratona.py                     joga e transmite
    python transmissao/maratona.py --sem-transmissao   só joga

Quando uma partida termina, começa outra. Se o emulador fecha, o robô trava ou fica dando voltas, encerra a partida, anota o motivo e recomeça.
Depois de várias falhas seguidas para de insistir e entra em manutenção: tenta de novo só de 6 em 6 horas (ou quando existir o arquivo RETOMAR).
Para parar: Ctrl+C, ou criar um arquivo PARAR na pasta "estado". Só fecha os processos que ela mesma abriu.
"""
import argparse, ctypes, glob, json, os, signal, socket, subprocess, sys, time
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(RAIZ, 'robo'))
import config

MIN = 60
CALADO = 20 * MIN             # sem escrever nada no registro (a luta mais longa leva uns 6 min)
SEM_PASSO = 60 * MIN          # sem concluir nenhum passo da rota (o mais longo leva uns 8 min)
TETO = 6 * 60 * MIN           # uma partida normal leva pouco mais de 3 h
ESPERAS = (10, 30, MIN, 5 * MIN, 15 * MIN)      # antes de recomeçar, conforme as falhas seguidas
CURTAS, SEM_ZERAR = 5, 8      # falhas em menos de 30 min seguidas / partidas seguidas sem zerar que levam à manutenção
MANUTENCAO = 6 * 60 * MIN
WINDOWS = os.name == 'nt'
FILHO = dict(creationflags=0x08000000) if WINDOWS else dict(start_new_session=True)      # sem janela no Windows; no Linux, cada partida num grupo de processos só dela


def diz(*a): print(time.strftime('%d/%m %H:%M:%S'), *a, flush=True)


class GrupoLinux:
    """O mesmo que Grupo, com grupos de processos: fechar uma partida mata o robô, o emulador e a tela de mentira dela, e mais nada."""
    def __init__(s): s.p = []
    def poe(s, p): s.p.append((p.pid, os.getpgid(p.pid) == p.pid))
    def fecha(s):
        for pid, lider in s.p:
            try: (os.killpg if lider else os.kill)(pid, signal.SIGKILL)
            except ProcessLookupError: pass
        s.p = []


class Grupo:
    """Job Object do Windows: tudo que a maratona abre morre junto com ela, e fechar uma partida leva só o emulador dela."""
    def __init__(s):
        k = s.k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateJobObjectW.restype = ctypes.c_void_p; s.h = k.CreateJobObjectW(None, None); info = (ctypes.c_byte * 144)()
        ctypes.c_uint32.from_buffer(info, 16).value = 0x2000                                    # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(ctypes.c_void_p(s.h), 9, info, 144): raise ctypes.WinError(ctypes.get_last_error())
    def poe(s, p):
        if not s.k.AssignProcessToJobObject(ctypes.c_void_p(s.h), ctypes.c_void_p(int(p._handle))): raise ctypes.WinError(ctypes.get_last_error())
    def fecha(s):
        if s.h: s.k.TerminateJobObject(ctypes.c_void_p(s.h), 1); s.k.CloseHandle(ctypes.c_void_p(s.h)); s.h = None

if not WINDOWS: Grupo = GrupoLinux


class Livro:
    """estado/partidas.json: número da próxima partida, histórico e recordes."""
    def __init__(s):
        s.arq = os.path.join(config.ESTADO, 'partidas.json'); s.d = dict(proxima=1, hist=[], rec={}, zerou=0, acabadas=0)
        if os.path.exists(s.arq):
            with open(s.arq, encoding='utf-8') as f: s.d.update(json.load(f))
        a = s.d.get('aberta')
        if a:                                                                                    # faltou luz ou mataram tudo no meio de uma partida: ela entra no histórico assim mesmo
            _, zerou, der, _, ult = ler(a['reg']); s.anota(a['n'], 'zerou' if zerou else 'parou', zerou or ult, der, a['vel'], '' if zerou else 'interrompida')
    def grava(s):
        with open(s.arq + '.novo', 'w', encoding='utf-8') as f: json.dump(s.d, f, ensure_ascii=False, indent=1)
        os.replace(s.arq + '.novo', s.arq)
    def nova(s, reg, vel): n = s.d['proxima']; s.d.update(proxima=n + 1, aberta=dict(n=n, reg=reg.replace('NNNN', '%04d' % n), vel=vel)); s.grava(); return n
    def anota(s, n, fim, seg, derrotas, vel, motivo=''):
        s.d['hist'] = (s.d['hist'] + [dict(n=n, fim=fim, seg=int(seg), derrotas=derrotas, vel=vel, quando=int(time.time()), motivo=motivo)])[-50:]
        s.d['aberta'] = None; s.d['acabadas'] += motivo not in ('desligado', 'interrompida')                                                # desligar de propósito não conta como falha
        if fim == 'zerou':
            s.d['zerou'] += 1; r = s.d['rec'].get(vel)
            if not r or seg < r['seg']: s.d['rec'][vel] = dict(n=n, seg=int(seg))
        s.grava()


def ler(reg):
    """Do registro da partida: (hora do último passo concluído, segundos até zerar ou None, derrotas, passos feitos, hora da última linha)."""
    ok = zerou = None; der = n = ult = 0
    try:
        with open(reg, encoding='utf-8') as f:
            for l in f:
                try: x = json.loads(l)
                except ValueError: continue
                ult = x.get('t', ult)
                if x.get('ok'): ok = x['t']; n += 1
                if x.get('luta') == 'perdeu': der += 1
                if 'zerou' in x: zerou = x['zerou']; der = x.get('derrotas', der)
    except OSError: pass
    return ok, zerou, der, n, ult


class Maratona:
    def __init__(s, transmite=True):
        s.livro = Livro(); s.transmite = transmite; s.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sock.setblocking(False); s.vel = 'normal' if config.VELOCIDADE == 100 else 'acelerada'
        s.sit = 'intervalo'; s.aviso = ''; s.n = 0; s.tx = None; s.tx_grupo = None; s.tx_espera = 10; s.tx_hora = 0.0; s.seguidas = s.curtas = 0; s.fim = False
    def parar(s): return s.fim or os.path.exists(os.path.join(config.ESTADO, 'PARAR'))
    def conta(s):
        """Conta à página em que pé está a maratona."""
        m = dict(partida=s.n, sit=s.sit, aviso=s.aviso, vel=s.vel)
        try: s.sock.sendto(b'M' + json.dumps(m, ensure_ascii=False).encode(), ('127.0.0.1', config.PORTA_PALCO))
        except OSError: pass
    def cuida_transmissor(s):
        if not s.transmite or s.tx and s.tx.poll() is None or time.time() < s.tx_hora: return
        if s.tx: diz('o transmissor saiu com', s.tx.returncode, '- abro de novo'); s.tx_grupo.fecha(); s.tx_espera = min(600, s.tx_espera * 2)
        s.tx_hora = time.time() + s.tx_espera; arq = os.path.join(config.LOGS, 'transmissor.txt')
        if os.path.exists(arq) and os.path.getsize(arq) > 2 ** 21: os.replace(arq, arq + '.antigo')
        with open(arq, 'a', encoding='utf-8') as f: s.tx = s.abre('transmissao/transmissor.py', [], f)
        s.tx_grupo = Grupo(); s.tx_grupo.poe(s.tx)
    def abre(s, prog, args, saida): return subprocess.Popen([sys.executable, '-u', os.path.join(RAIZ, *prog.split('/')), *args], cwd=RAIZ, stdin=subprocess.DEVNULL, stdout=saida, stderr=saida, env=dict(os.environ, PYTHONUTF8='1', ZERA_CONFIG=config.ARQUIVO), **FILHO)
    def espera(s, seg, acorda=None):
        fim = time.time() + seg
        while time.time() < fim and not s.parar() and not (acorda and os.path.exists(acorda)): s.conta(); s.cuida_transmissor(); time.sleep(2)

    def partida(s):
        """Joga uma partida do começo ao fim. Devolve o motivo da falha, ou '' se zerou."""
        base = os.path.join(config.LOGS, 'partida-NNNN-%s' % time.strftime('%Y%m%d-%H%M%S')); s.n = s.livro.nova(base + '.jsonl', s.vel); base = base.replace('NNNN', '%04d' % s.n); s.sit = 'jogando'; s.aviso = ''; reg = base + '.jsonl'; ini = time.time(); g = Grupo(); motivo = ''; zerou = None
        diz('partida', s.n, 'começou')
        with open(base + '.txt', 'w', encoding='utf-8') as f:
            p = s.abre('robo/jogar.py', ['--palco', '--registro', reg, '--creditos', '60'], f); g.poe(p)
            try:
                while p.poll() is None:
                    s.conta(); s.cuida_transmissor(); time.sleep(2); t = time.time() - ini
                    if s.parar(): motivo = 'desligado'; break
                    if int(t) % 20 > 1: continue                                                       # o registro só é relido a cada ~20 s
                    ok, z = ler(reg)[:2]; zerou = zerou or z; mexeu = os.path.getmtime(reg) if os.path.exists(reg) else ini
                    if zerou and t - zerou > 15 * MIN: break                                            # já zerou, falta só fechar
                    if zerou: continue
                    if time.time() - mexeu > CALADO: motivo = 'calado'; break
                    if t - (ok or 0) > SEM_PASSO: motivo = 'sem_progresso'; break
                    if t > TETO: motivo = 'tempo'; break
            finally: g.fecha(); p.wait(30)
        ok, zerou, der, passos, _ = ler(reg); seg = zerou or time.time() - ini
        if zerou: motivo = ''
        elif not motivo:
            with open(base + '.txt', encoding='utf-8', errors='replace') as f: fim = f.read()[-4000:]
            motivo = 'emulador' if any(x in fim for x in ('BizHawk fechou', 'emulador não abriu', 'ConnectionResetError', 'ConnectionAbortedError', 'BrokenPipeError')) else 'erro'
        s.livro.anota(s.n, 'zerou' if zerou else 'parou', seg, der, s.vel, motivo); diz('partida', s.n, 'zerou em %d min' % (seg / 60) if zerou else 'parou (%s) depois de %d min e %d passos' % (motivo, seg / 60, passos), '| derrotas:', der)
        s.limpa(); s.curta = seg < 30 * MIN; return motivo
    def limpa(s):
        """Não deixa os registros e as telas de depuração crescerem para sempre."""
        for padrao, n in ((os.path.join(config.LOGS, 'partida-*.*'), 60), (os.path.join(config.TELAS, '*.png'), 100)):
            for f in sorted(glob.glob(padrao), key=os.path.getmtime)[:-n]:
                try: os.remove(f)
                except OSError: pass

    def rodar(s):
        retomar = os.path.join(config.ESTADO, 'RETOMAR')
        while not s.parar():
            motivo = s.partida()
            if motivo == 'desligado': break
            s.sit = 'intervalo'; s.aviso = motivo
            if not motivo: s.seguidas = s.curtas = 0; s.espera(20); continue
            s.seguidas += 1; s.curtas = s.curtas + 1 if s.curta else 0
            if s.curtas >= CURTAS or s.seguidas >= SEM_ZERAR:
                s.sit = 'manutencao'; diz('falhou demais (%s): manutenção. Crie o arquivo RETOMAR em "estado" para tentar já.' % motivo); s.espera(MANUTENCAO, retomar)
                if os.path.exists(retomar): os.remove(retomar); s.seguidas = s.curtas = 0                # alguém consertou: conta do zero
                continue
            s.espera(ESPERAS[min(s.seguidas, len(ESPERAS)) - 1])
        s.sit = 'manutencao'; s.aviso = 'desligado'; s.conta(); time.sleep(2)
        diz('maratona encerrada')


def main():
    op = argparse.ArgumentParser(description='Joga uma partida atrás da outra e, se quiser, transmite para a página.')
    op.add_argument('--sem-transmissao', action='store_true', help='só joga'); op = op.parse_args(); ruim = config.pronta()
    if ruim: sys.exit(ruim)
    if not op.sem_transmissao and not os.path.exists(config.TOKEN): sys.exit('Falta o token da sua página em %s. Crie com "python transmissao/gerar_token.py" ou use --sem-transmissao, para só jogar.' % config.TOKEN)
    for d in (config.LOGS, config.TELAS): os.makedirs(d, exist_ok=True)
    unico = socket.socket()
    try: unico.bind(('127.0.0.1', config.PORTA_PALCO + 1))
    except OSError: sys.exit('A maratona já está rodando neste PC.')
    m = Maratona(not op.sem_transmissao)
    if m.parar(): sys.exit('Existe um arquivo PARAR em %s: apague para começar.' % config.ESTADO)
    def pedido(*_): m.fim = True                                                                 # "docker stop" ou o desligar do computador: encerra a partida direito e anota
    signal.signal(signal.SIGTERM, pedido)
    try: m.rodar()
    except KeyboardInterrupt: diz('interrompida')
    finally:
        if m.tx_grupo: m.tx_grupo.fecha()


if __name__ == '__main__': main()
