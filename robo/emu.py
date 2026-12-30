"""Mãos e olhos do jogador: só existe tela(), apertar(), segurar() e rodar().
Não há leitura de memória, savestate nem trapaça, nem aqui nem na ponte Lua que roda dentro do emulador."""
import glob, io, json, os, socket, subprocess, threading, time
import numpy as np
from PIL import Image
import config

AQUI = os.path.dirname(os.path.abspath(__file__)); WINDOWS = os.name == 'nt'
# O BizHawk cai quando um controle conecta (SDL2Gamepad.AddDevice): o do robô nem enxerga controles.
SEM_CONTROLE = {k: '0' for k in ('SDL_XINPUT_ENABLED', 'SDL_DIRECTINPUT_ENABLED', 'SDL_JOYSTICK_HIDAPI', 'SDL_JOYSTICK_RAWINPUT', 'SDL_JOYSTICK_WGI')}
SEM_SOM = 3                                                # ESoundOutputMethod.Dummy do BizHawk
PEDACO = 4                                                 # com plateia, no máximo tantos quadros seguidos sem mostrar a tela (4 = 15 imagens por segundo)


class Corrida:
    def __init__(self, nome='robo', palco=None):
        self.nome = nome; self.porta = config.PORTA_EMULADOR; self.pasta = config.EMULADOR; self.c = self.proc = self.xvfb = None; self.palco = palco
        self.quadros = 0                                   # quadros que EU mandei passar (relógio do jogador)

    def abrir(self, espera=90, mostrar=False):
        self._preparar(); srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0 if WINDOWS else 1); srv.bind(('127.0.0.1', self.porta))
        srv.listen(1); srv.settimeout(espera)
        args = ['--socket_ip=127.0.0.1', '--socket_port=%d' % self.porta, '--lua=' + os.path.join(AQUI, 'ponte.lua'), config.ROM]; amb = dict(os.environ, VEL=str(config.VELOCIDADE), **SEM_CONTROLE)
        (self._abre_windows if WINDOWS else self._abre_linux)(args, amb, mostrar)
        try: self.c, _ = srv.accept()
        except OSError: self.fechar(); raise ConnectionError('o emulador não abriu em %d s. Abra o EmuHawk uma vez à mão: ele pode estar esperando você fechar um aviso%s.' % (espera, ' ou pedindo o Visual C++ Redistributable, da Microsoft' if WINDOWS else ''))
        finally: srv.close()
        self.c.settimeout(120); self.c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._f = self.c.makefile('rb'); self._recv(); return self

    def _abre_windows(self, args, amb, mostrar):
        import ctypes; si = subprocess.STARTUPINFO()
        if not mostrar: si.dwFlags |= subprocess.STARTF_USESHOWWINDOW; si.wShowWindow = 7      # minimizado e sem roubar o foco de quem está usando o PC
        u = ctypes.windll.user32; u.GetForegroundWindow.restype = ctypes.c_void_p; u.SetForegroundWindow.argtypes = [ctypes.c_void_p]; antes = u.GetForegroundWindow()
        self.proc = subprocess.Popen([os.path.join(self.pasta, 'EmuHawk.exe')] + args, cwd=self.pasta, startupinfo=si, env=amb)
        threading.Thread(target=self._janelas, args=(mostrar, antes), daemon=True).start()

    def _abre_linux(self, args, amb, mostrar):
        """No Linux o BizHawk roda no Mono e precisa de uma tela: abre numa de mentira (Xvfb), que não aparece para ninguém."""
        if not mostrar:                                                                       # sem MIT-SHM: com ela o cairo às vezes espera para sempre um aviso que a janela já leu, e o emulador congela
            r, w = os.pipe(); self.xvfb = subprocess.Popen(['Xvfb', '-displayfd', str(w), '-screen', '0', '640x480x24', '-nolisten', 'tcp', '-extension', 'MIT-SHM'], pass_fds=(w,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); os.close(w)
            with os.fdopen(r) as f: n = f.readline().strip()                                  # ele mesmo escolhe um número livre e avisa quando está pronto
            if not n: raise ConnectionError('o Xvfb não abriu')
            amb['DISPLAY'] = ':' + n
        self.proc = subprocess.Popen(['sh', os.path.join(self.pasta, 'EmuHawkMono.sh')] + args, cwd=self.pasta, env=amb, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _preparar(self):
        """Emulador fechado à força deixa um autosave, e o BizHawk para na abertura perguntando se carrega: desliga e apaga."""
        c = os.path.join(self.pasta, 'config.ini')
        if not WINDOWS:                                                                       # sem placa de vídeo nem som: desenho simples (GDI+), som desligado; e sem procurar versão nova
            d = {}
            if os.path.exists(c):
                with open(c, encoding='utf-8-sig') as f: d = json.load(f)
            d.setdefault('LastWrittenFrom', '2.11.1')                                         # sem isto o BizHawk diz que o arquivo está estragado e para num aviso
            d.update(AutosaveSaveRAM=False, DispMethod=1, SoundEnabled=False, SoundOutputMethod=SEM_SOM, UpdateAutoCheckEnabled=False)
            with open(c, 'w', encoding='utf-8') as f: json.dump(d, f, indent=2)
        elif os.path.exists(c):
            with open(c, encoding='utf-8-sig') as f: t = f.read()
            n = t.replace('"AutosaveSaveRAM": true', '"AutosaveSaveRAM": false')
            if n != t:
                with open(c, 'w', encoding='utf-8') as f: f.write(n)
        for f in glob.glob(os.path.join(self.pasta, 'GBA', 'SaveRAM', '*.AutoSaveRAM.SaveRAM*')):
            try: os.remove(f)
            except OSError: pass

    def _janelas(self, mostrar, antes, seg=10):
        """Esconde o Lua Console e mantém o jogo minimizado assim que aparecem, e devolve o teclado à janela que estava em uso (antes)."""
        import ctypes, ctypes.wintypes as w
        meu = ctypes.windll.kernel32.GetCurrentThreadId()
        u = ctypes.windll.user32; P = ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM); fim = time.time() + seg
        def cada(h, _):
            p = w.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == self.proc.pid and u.IsWindowVisible(h):
                b = ctypes.create_unicode_buffer(80); u.GetWindowTextW(h, b, 80)
                if b.value == 'Lua Console':
                    if mostrar or not antes or u.GetForegroundWindow() != h: u.ShowWindow(h, 0)
                elif not mostrar and 'BizHawk' in b.value and not u.IsIconic(h): u.ShowWindow(h, 7)
            return True
        f = P(cada)
        while time.time() < fim and self.proc.poll() is None:
            p = w.DWORD(); dono = u.GetWindowThreadProcessId(w.HWND(u.GetForegroundWindow()), ctypes.byref(p))
            if p.value == self.proc.pid and not mostrar and antes:                            # o Windows só deixa quem mexeu por último passar o foco adiante: uma tecla que não existe (0xE8), entregue ao próprio emulador
                u.keybd_event(0xE8, 0, 0, 0); u.keybd_event(0xE8, 0, 2, 0); u.AttachThreadInput(meu, dono, True); u.SetForegroundWindow(antes); u.AttachThreadInput(meu, dono, False)
            u.EnumWindows(f, 0)                                                              # só depois: escondida ainda com o foco, a janela não o larga mais
            time.sleep(.03)

    def _recv(self):
        t = b''
        try:
            while not t.endswith(b' '):
                d = self._f.read(1)
                if not d: raise ConnectionError('BizHawk fechou')
                t += d
            n = int(t); d = self._f.read(n)
        except TimeoutError: raise ConnectionError('BizHawk fechou ou parou de responder') from None
        if len(d) < n: raise ConnectionError('BizHawk fechou')
        return d

    def _env(self, s): b = s.encode(); self.c.sendall(b'%d ' % len(b) + b)
    def cmd(self, s): self._env(s); return self._recv().decode()
    def _tela(self): self._env('TELA'); return np.asarray(Image.open(io.BytesIO(self._recv())).convert('RGB'))
    def _passa(self, teclas, n):
        """n quadros com as teclas seguradas (ou nenhuma). Com plateia vai em pedaços e mostra a tela entre eles: o jogo não percebe,
        porque nenhum quadro passa entre um pedaço e outro."""
        while n > 0:
            k = min(n, PEDACO) if self.palco else n; n -= k
            self.cmd('HOLD %s %d 0' % (teclas, k) if teclas else 'RUN %d' % k)
            if self.palco:
                self.palco.apertou(teclas)
                if self.palco.quer(): self.palco.mostra(self._tela())

    # --- o que o jogador pode usar ---
    def tela(self):
        """Imagem na tela agora: array uint8 (160, 240, 3), RGB."""
        t = self._tela()
        if self.palco and self.palco.quer(): self.palco.mostra(t)
        return t
    def rodar(self, n): self.quadros += n; self._passa('', n)
    def apertar(self, teclas, quadros=4, solta=4): self.quadros += quadros + solta; self._passa(teclas, quadros); self._passa('', solta)
    def segurar(self, teclas, quadros): self.apertar(teclas, quadros, 0)

    def fechar(self):
        for p in (self.proc, self.xvfb):
            try: p.kill(); p.wait(15)
            except Exception: pass

