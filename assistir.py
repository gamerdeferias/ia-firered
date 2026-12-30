"""Assistir no seu computador: abre a página e põe o robô para jogar, com um comando só. Nada vai para a internet.

    python assistir.py

Depois, abra http://127.0.0.1:8787 no navegador. Ctrl+C fecha tudo."""
import os, socket, subprocess, sys, time
RAIZ = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(RAIZ, 'robo'), os.path.join(RAIZ, 'transmissao')]
import config, maratona

W = os.path.join(RAIZ, 'site', 'node_modules', 'wrangler', 'bin', 'wrangler.js')


def responde():
    with socket.socket() as s: s.settimeout(1); return s.connect_ex(('127.0.0.1', 8787)) == 0


def main():
    if not os.path.exists(W): sys.exit('Falta instalar o servidor local, uma vez só (precisa do Node.js): entre na pasta "site", rode "npm install" e volte.')
    ruim = config.pronta()
    if ruim: sys.exit(ruim)
    if not config.SERVIDOR.startswith('ws://127.0.0.1:8787/'): sys.exit('O "servidor" do config.json não é o local. Para transmitir de verdade, use transmissao/maratona.py.')
    if responde(): sys.exit('A porta 8787 já está em uso: a página já deve estar aberta em http://127.0.0.1:8787')
    subprocess.run([sys.executable, os.path.join(RAIZ, 'transmissao', 'gerar_token.py')], check=True, env=dict(os.environ, PYTHONUTF8='1')); os.makedirs(config.LOGS, exist_ok=True)
    g = maratona.Grupo(); amb = dict(os.environ, PYTHONUTF8='1', WRANGLER_SEND_METRICS='false')
    def abre(args, pasta=RAIZ, **k): p = subprocess.Popen(args, cwd=pasta, env=amb, stdin=subprocess.DEVNULL, start_new_session=not maratona.WINDOWS, **k); g.poe(p); return p
    try:
        with open(os.path.join(config.LOGS, 'servidor.txt'), 'w', encoding='utf-8') as f: srv = abre(['node', W, 'dev', '--port', '8787', '--ip', '127.0.0.1', '--show-interactive-dev-session=false'], os.path.join(RAIZ, 'site'), stdout=f, stderr=f)
        fim = time.time() + 90
        while not responde():
            if srv.poll() is not None or time.time() > fim: sys.exit('O servidor local não abriu. Veja servidor.txt em ' + config.LOGS)
            time.sleep(1)
        print('\n  Página: http://127.0.0.1:8787   (Ctrl+C fecha tudo)\n', flush=True); py = [sys.executable, '-u']
        abre(py + ['transmissao/maratona.py']).wait()
    except KeyboardInterrupt: pass
    finally: g.fecha()


if __name__ == '__main__': main()
