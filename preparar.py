"""Prepara o robô neste computador: confere a ROM e tira dela os mapas, as fontes e os nomes que os "olhos" usam. Leva menos de um minuto.

    python preparar.py

Nada do jogo vem neste repositório: estes dados são gerados a partir da SUA cópia e ficam na pasta "dados", fora do git."""
import glob, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'robo'))
import config

ruim = config.pronta(emulador=False)
if ruim: sys.exit(ruim)
print('ROM certa: FireRed USA Rev 1.'); t = time.time()
for p in ('fontes.npz', 'nomes.json', 'mapas_v*'):                       # sempre do zero: sobra de outra ROM ou arquivo pela metade estragaria a leitura da tela
    for f in glob.glob(os.path.join(glob.escape(config.DADOS), p)): os.remove(f)
import mapas, olho_texto, olho_luta, dados_rom, rota                     # cada um gera o seu arquivo
print('Dados prontos em %.0f s: %d mapas, %d letras, %d espécies, %d golpes; a rota tem %d passos.' % (time.time() - t, len(mapas.MAPAS), len(olho_texto._z.files), len(olho_luta.ESPECIES), len(dados_rom.GOLPES), len(rota.ROTA)))
for f in sorted(os.listdir(config.DADOS)): print('  %-28s %6.1f MB' % (f, os.path.getsize(os.path.join(config.DADOS, f)) / 2 ** 20))
print('Emulador:', 'encontrado.' if os.path.exists(os.path.join(config.EMULADOR, 'EmuHawk.exe')) else 'não achei o EmuHawk.exe em %s. Baixe o BizHawk e aponte "emulador" no config.json.' % config.EMULADOR)
