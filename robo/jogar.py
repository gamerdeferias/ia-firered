"""O jogador: segue a ROTA do NEW GAME ao Hall da Fama, só com a tela e os botões. Junta mapa (andar), menus, luta (estrategia) e enigmas.

    python robo/jogar.py             uma partida do zero, na velocidade do config.json (a janela do emulador abre minimizada)
    python robo/jogar.py --janela    a mesma coisa, com a janela aberta para você ver
    python robo/jogar.py --help      as outras opções

Nada aqui lê memória. Saída: 0 = zerou, 2 = erro, 3 = acabou o tempo do teste.
"""
import argparse, hashlib, json, os, random, re, sys, threading, time, traceback
import numpy as np
from PIL import Image
import config
if __name__ == '__main__':                                                       # antes do resto: importar os olhos com a ROM errada deixaria dados errados gravados
    _op = argparse.ArgumentParser(description='Joga uma partida de Pokémon FireRed, do NEW GAME ao Hall da Fama.')
    _op.add_argument('--janela', action='store_true', help='abre a janela do emulador para você ver (sem isto, ela fica minimizada)')
    _op.add_argument('--segundos', type=float, help='para depois deste tempo (teste)')
    _op.add_argument('--registro', metavar='ARQ.jsonl', help='onde escrever o que fez e quando (padrão: pasta de registros)')
    _op.add_argument('--palco', action='store_true', help=argparse.SUPPRESS)      # uso da maratona: mostra a tela ao transmissor
    _op.add_argument('--creditos', type=int, default=0, help=argparse.SUPPRESS)   # uso da maratona: segundos de créditos no fim
    _op = _op.parse_args(); _ruim = config.pronta()
    if _ruim: sys.exit(_ruim)
import emu, mapas, andar, olho_mapa, olho_texto as ot, olho_luta as ol, menus, estrategia, rota
try: import enigmas
except ImportError: enigmas = None

SEMPRE = {'nickname': 'nao'}                                                     # respostas que valem em qualquer fala
INSIGNIA = {414: 1, 415: 2, 416: 3, 417: 4, 418: 5, 420: 6, 419: 7, 350: 8}
LADEIRA = (3, 35)                                                                       # Ciclovia (Rota 17)
ELEVADOR = {(1, 46): (1, 46, 0, 2), (1, 58): (1, 58, 0, 2)}                                # mapa do elevador -> o painel
SILPH = {(1, k) for k in range(47, 59)}; ESCONDERIJO = {(1, k) for k in range(42, 47)}; MANSAO = {(1, k) for k in range(59, 63)}
ELITE = {410, 411, 412, 413, 439}
LIGA = {(1, 75): (6, 3), (1, 76): (6, 3), (1, 77): (6, 3), (1, 78): (6, 6)}                                  # tile embaixo da porta do fundo
LUTAR_SELVAGEM = ('MAROWAK',)                                                    # o fantasma da torre não deixa fugir
CURA = (('POTION', 20), ('SUPER POTION', 50), ('HYPER POTION', 200), ('MAX POTION', 998), ('FULL RESTORE', 999))


class Preso(Exception): pass
class Demonstracao(Exception): pass                                             # luta que joga sozinha (o velho de Viridian ensinando a capturar)


class Jogador:
    def __init__(s, e, log):
        s.e = e; s.mem = dict(time=[], bolsa={}, bolas=0, insignias=[], pensar=.8, _perdas=0); s.venceu = set(); s.falas = []; s.t0 = time.time(); s.arq = log; s.perdas = 0; s.passo = None; s.capturou = None; s.aberta = None; s.zerou = None
        menus.falas.clear(); andar.esquecer()

    # ---------- registro ----------
    def log(s, *a, **k):
        t = time.time() - s.t0; q = (s.e.quadros - getattr(s, 'q0', 0)) / 59.7275; s.ultimo = time.time()
        print('%s | jogo %s | %s' % (hms(t), hms(q), ' '.join(str(x) for x in a)), flush=True)
        with open(s.arq, 'a', encoding='utf-8') as f: f.write(json.dumps(dict(t=round(t, 1), jogo=round(q, 1), passo=s.passo and s.passo.id, txt=' '.join(str(x) for x in a), **k), ensure_ascii=False) + '\n')

    # ---------- o que eu sei do que a tela mostrou ----------
    def eu(s): return next((p for p in s.mem['time'] if p['nome'] in rota.EU), s.mem['time'][0] if s.mem['time'] else None)
    def recolhe(s):
        novas = [t for t in menus.falas if t]; s.falas += novas; menus.falas.clear()
        if any('wore off' in t and 'REPEL' in t for t in novas): s.mem['repel'] = False
    def repelir(s, p):
        """Passo com repel=True: mantém um REPEL ligado (Pokémon mais fraco que o 1º do time não aparece). Cada fuga custa ~480 quadros; ligar, ~300."""
        s.recolhe()
        if not p or not p.op.get('repel') or s.mem.get('repel') or not s.no_mapa(): return
        for it in ('MAX REPEL', 'SUPER REPEL', 'REPEL'):
            if not s.mem['bolsa'].get(it): continue
            q = s.e.quadros; ok = menus.usar_item(s.e, it); menus.fechar(s.e); s.log('liguei' if ok else 'não liguei', it, s.e.quadros - q, 'quadros', '' if ok else menus.motivo)
            if ok: s.mem['bolsa'][it] -= 1; s.mem['repel'] = True; return
            s.mem['bolsa'][it] = 0
    def visto(s, lugar=True):
        s.recolhe(); l = andar.localizar(s.e) if lugar and s.no_mapa() else None
        return dict(lugar=l and ((l.mapa, l.x, l.y)), falas=s.falas, venceu=s.venceu, time=s.mem['time'] or None, bolsa=s.mem['bolsa'], opcoes=None)
    def no_mapa(s):
        """Estou no mapa? Vale também com o boneco tapado por um telhado, se o cenário bate com certeza."""
        t = s.e.tela(); k = ot.cena(t)
        if k != 'outra': return k == 'mapa'
        o = olho_mapa.olhar(t, andar.ONDE); return bool(o.lugar and o.nota > .97)
    def feito(s, p):
        if p.tipo == 'pegar' and p.op.get('item'):                                     # 'A found one X!' ou, item-chave, 'Obtained the X!': o nome tem de ser o do item
            s.recolhe(); q = menus._n(p.op['item']); return any(q in menus._n(t) and re.search('found|btained|put the', t) for t in s.falas)
        return rota.confere(p, s.visto()) is True

    # ---------- interrupções ----------
    def resolver(s, resp=None, tid=None, calma=8):
        """Passa falas, perguntas e lutas até eu poder andar. True = no mapa e livre."""
        e = s.e; q = e.quadros; livre = 0; tapado = 0; r = dict(SEMPRE); r.update(resp or {}); lutou = None
        while e.quadros - q < 40000:
            c = menus._ver(e); k = ot.cena(c)
            if k == 'mapa' and ot.caixa(c) is None:
                livre += 1
                if livre > calma and s.capturou: s.capturou = None; s.olhar_time(); s.log('time:', [m['nome'] for m in s.mem['time']]); continue
                if livre > calma: return True
                e.rodar(1); continue
            livre = 0; tapado = tapado + 1 if k == 'outra' else 0
            if tapado > 70 and tapado % 40 == 0:                                         # boneco tapado por um telhado (porta da Safari): o mapa bate, então estou livre
                o = olho_mapa.olhar(e.tela(), andar.ONDE)
                if o.lugar and o.nota > .97: andar._guardar(o.lugar); return True
            if k == 'luta':
                if s.lutar(tid) != 'acabou': tid = None                                 # 'acabou' no meio = alguém falou durante a luta (Oak na 1ª)
            elif k in ('texto', 'pergunta') or ot.caixa(c) is not None:
                if not menus.avancar_texto(e, r) and menus.motivo != 'luta':
                    s.recolhe(); s.log('texto parado:', menus.motivo); q1 = re.search(r"pergunta sem resposta: (['\"])(.+?)\1 \['YES', 'NO'\]", menus.motivo)
                    s.duvidas = getattr(s, 'duvidas', 0) + 1 if q1 else 0
                    if s.duvidas >= 3 and q1: r[' '.join(q1.group(2).replace('\\n', ' ').split()[:3])] = 'nao'; s.duvidas = 0; s.log('não conheço a pergunta: respondo NÃO'); continue
                    return False
                s.recolhe()
            elif k in ('preto', 'escuro', 'outra', 'transicao'): e.rodar(1)
            else:
                if not menus.fechar(e) and menus.motivo != 'luta':
                    if ot.cena(e.tela()) != 'time': return False
                    s.log('a tela do time não fecha: o jogo quer outro Pokémon'); s.lutar(tid)          # desmaiou e ficou sem ninguém cuidando
        return False

    def lutar(s, tid=None):
        e = s.e; mapa = andar.ONDE.mapa if andar.ONDE else None; q = e.quadros
        if not s.mem['time']: s.mem['time'] = [estrategia.novo_mon('SQUIRTLE', 5)]
        if s.aberta: cab, subst, novo, nomes, d, L, turnos = s.aberta; s.mem['luta'] = L; s.log('retomo a mesma luta')       # parou no meio: continuo sabendo tudo
        else: cab, subst, novo, nomes = estrategia.jogador(s.mem, None, mapa); d = ol.Diario(); L = s.mem['luta']; turnos = []
        s.aberta = (cab, subst, novo, nomes, d, L, turnos); s.tentativas = 0
        def pensar(st, d):
            for _ in range(20):
                if st.get('eu') and st.get('inimigo'): break
                e.rodar(4); st = ol.estado(e.tela())
            else: raise Demonstracao
            if st['fase'] != 'acao': raise Demonstracao
            if not L.get('procurei'):
                L['procurei'] = True; t = next((a.get('treinador') for a in d.eventos if a['tipo'] == 'desafio'), None); L['treinador'] = (s.quem_e(t, mapa, st, tid) if t else None) or (tid if d.treinador is not False else None)
            s.mem['fugir_selvagem'] = (st.get('inimigo') or {}).get('nome') not in LUTAR_SELVAGEM; t0 = time.perf_counter(); a = cab(st, d)
            if a == ('fugir',) and d.treinador is False and st['inimigo'].get('nome') in s.quero() and s.mem.get('bolas', 0) > 0: a = ('item', 'POKé BALL'); s.mem['bolas'] -= 1
            if a == ('fugir',) and (d.treinador or L['treinador'] is not None): a = ('golpe', 0)                                     # de treinador não se foge
            i, m = st['inimigo'], st['eu']
            turnos.append(dict(q=e.quadros - q, ele='%s %s' % (i.get('nome'), i.get('nivel')), hp_ele=round(i.get('hp_frac') or 0, 2), eu=m.get('nome'), hp=m.get('hp'), acao=a if a[0] != 'golpe' else ('golpe', (s.mem['_usou'] or ('', a[1]))[1]), pensei=round(time.perf_counter() - t0, 2))); return a
        try: r = menus.lutar(e, pensar, d, subst, novo, True, nomes)
        except Demonstracao:
            n = e.quadros
            while ot.cena(e.tela()) in ('luta', 'preto', 'escuro', 'outra') and e.quadros - n < 6000: e.rodar(6)
            s.log('demonstração: esperei', e.quadros - q, 'quadros'); s.aberta = None; return 'demonstracao'
        s.apos_luta(d); s.capturou = (d.inimigo or {}).get('nome') if r == 'capturou' else None; t = s.mem['luta'].get('treinador') or tid
        if r is None:
            s.log('luta parou', menus.motivo, turnos=turnos, falas=(d.novos + [x.get('tipo') for x in d.eventos])[-8:]); s.log('últimas decisões:', [(x['ele'], x['eu'], x['hp'], x['acao']) for x in turnos[-6:]])
            Image.fromarray(e.tela()).save(os.path.join(config.TELAS, 'luta_%s.png' % e.nome)); raise Preso('luta parou: ' + menus.motivo)
        s.aberta = None
        if r == 'venceu' and d.treinador:
            if t is not None:
                s.venceu.add(t)
                if t in INSIGNIA and INSIGNIA[t] not in s.mem['insignias']: s.mem['insignias'].append(INSIGNIA[t])
                for m in ([mapa] if mapa else []):
                    for ob, _ in mapas.treinadores(m):
                        if ob['treinador'] == t: andar.VENCIDOS.add((m, ob['id']))
        p = s.eu(); s.log('LUTA', 'treinador %s' % t if d.treinador else 'selvagem', (d.inimigo or {}).get('nome'), '->', r, '| eu', p and '%s Nv %s HP %s/%s' % (p['nome'], p['nivel'], p['hp'], p['hpmax']), '| %d quadros' % (e.quadros - q), luta=r, quadros=e.quadros - q, turnos=turnos)
        if r == 'perdeu': s.perdas += 1; estrategia.curou(s.mem); andar.ONDE = None
        return r

    def quem_e(s, texto, mapa, st, tid):
        """Id de quem me desafiou. Nome repetido (GRUNT): decide pelo Pokémon e nível que saiu, por quem ainda não venci e por quem está mais perto."""
        rota.treinador('', mapa); T = estrategia.D.TREINADORES; limpa = lambda x: re.sub(r'[^A-Z0-9&]', '', x.upper().replace('É', 'E').replace('♂', 'M').replace('♀', 'F')); alvo = limpa(texto)
        c = [t for t in set(rota._QUEM) | {q.op['treinador'] for q in rota.ROTA if q.op.get('treinador')} if t < len(T) and limpa(T[t].classe) + limpa(T[t].nome) in alvo]
        if not c: return None
        n = max(len(T[t].nome) for t in c); c = [t for t in c if len(T[t].nome) == n]; i = st.get('inimigo') or {}; eu = andar.ONDE; ob = {o['treinador']: o for o, _ in mapas.treinadores(mapa)} if mapa else {}
        def nota(t):
            p = T[t].time[0]; o = ob.get(t); return ((p.especie.nome, p.nivel) == (i.get('nome'), i.get('nivel')), t == tid, o is not None, t not in s.venceu, -(abs(o['x'] - eu.x) + abs(o['y'] - eu.y)) if o and eu else -99)
        return max(c, key=nota)
    def quero(s):
        """Quem ainda falta capturar para os HMs (FLY, CUT, STRENGTH): vale pegar em qualquer lugar do caminho."""
        tem = [m['nome'] for m in s.mem['time']]
        if len(tem) >= 6: return ()
        return tuple(n for q in rota.ROTA if q.tipo == 'capturar' and not any(t in q.op['quais'] for t in tem) for n in q.op['quais'])
    def apos_luta(s, d):
        """O que mudou no time no fim da luta (nível, atributos, evolução, HP), pelo que o diário leu da tela."""
        for a in d.eventos:
            if a['tipo'] == 'evoluiu':
                for p in s.mem['time']:
                    if p['nome'] == a['nome']: p['nome'] = a['para']; p['atr'] = None
        for p in s.mem['time']:
            if p['nome'] in d.subiu:
                nv, at = d.subiu[p['nome']]; velho = p['hpmax']; p['nivel'] = nv
                if at: p.update(_nv=nv, hpmax=at['hpmax'], atr=(at['atk'], at['dfs'], at['vel'], at['spa'], at['spd']))
            if d.eu and d.eu.get('nome') == p['nome'] and d.eu.get('hp') is not None: p['hp'] = d.eu['hp']; p['hpmax'] = d.eu.get('hpmax') or p['hpmax']
            if d.eu and d.eu.get('nome') == p['nome']: p['status'] = d.eu.get('status') or ''

    # ---------- cuidar do time ----------
    def olhar_time(s):
        t = menus.ver_time(s.e)
        if t: estrategia.olhar_time(s.mem, t)
        return bool(t)
    def olhar_bolsa(s):
        b = menus.ver_bolsa(s.e); menus.fechar(s.e)
        if b is not None:
            for k in [k for k in s.mem['bolsa'] if menus.bolso_de(k) == 'ITEMS']: del s.mem['bolsa'][k]
            s.mem['bolsa'].update({norm(k): v for k, v in b.items()})
        return b is not None
    def cuidar(s, minimo=.45):
        """Fora da luta: poção se o principal está baixo, remédio se está com status."""
        for _ in range(8):
            p = s.eu(); b = s.mem['bolsa']
            if not p or not p['hpmax']: return
            falta = p['hpmax'] - p['hp']; st = p.get('status')
            rem = {'PSN': 'ANTIDOTE', 'TOX': 'ANTIDOTE', 'SLP': 'AWAKENING', 'PAR': 'PARLYZ HEAL', 'BRN': 'BURN HEAL'}.get(st)
            if st and p['hp'] > 0 and (b.get(rem) or b.get('FULL HEAL')): it = rem if b.get(rem) else 'FULL HEAL'; alvo = 'status'
            elif p['hp'] < p['hpmax'] * minimo:
                tem = [(n, v) for n, v in CURA if b.get(n)]
                if not tem: return
                it = next((n for n, v in tem if v >= falta), tem[-1][0]); alvo = 'hp'
            else: return
            if not menus.usar_item(s.e, it, p['nome']):
                mot = menus.motivo or ''; s.log('não usei', it, mot); s.resolver(); menus.fechar(s.e)
                if 'START' in mot and not s.mem.get('menu_preso'): s.mem['menu_preso'] = 1; s.e.rodar(60); continue      # o jogo ainda estava falando: o item não tem culpa
                b[it] = 0; s.olhar_time(); return
            s.mem['menu_preso'] = 0
            b[it] -= 1
            if alvo == 'hp': p['hp'] = min(p['hpmax'], p['hp'] + dict(CURA)[it])
            if alvo == 'status' or it == 'FULL RESTORE': p['status'] = ''
            s.log('usei', it, '| HP %d/%d' % (p['hp'], p['hpmax']))
    def preparar(s, hp=.9, liga=False):
        """Entre as lutas da Liga: vida, status, PP e REVIVE nos ajudantes caídos (cada um em pé é uma volta a mais do principal), um item por vez, até estrategia.preparar não pedir mais nada."""
        s.resolver(); s.olhar_time(); teimou = 0
        for _ in range(16):
            a = estrategia.preparar(s.mem, hp, liga)
            if not a: break
            ok = menus.usar_item(s.e, a[1], a[2], golpe=a[3]); mot = '' if ok else menus.motivo or ''; menus.fechar(s.e)
            if not ok and 'START' in mot and teimou < 2: teimou += 1; s.resolver(); s.e.rodar(60); continue
            estrategia.usou(s.mem, a, ok); s.log('preparo:', *[x for x in a[1:] if x], '' if ok else 'NÃO: ' + mot)
        return True
    def cuidar_pp(s, centro=True):
        """Antes de chefe: golpe principal acabando? ELIXIR/ETHER; sem isso, Centro (na Liga não há)."""
        p = s.eu(); b = s.mem['bolsa']
        if not p or not p.get('pp'): return
        pp = dict(zip(p['golpes'], p['pp'])); baixo = [g for g, n in (('SURF', 6), ('BLIZZARD', 2), ('EARTHQUAKE', 3)) if g in pp and pp[g] < n] or ([] if 'SURF' in pp else [g for g in ('WATER GUN',) if pp.get(g, 99) < 8])
        if not baixo or baixo == ['BLIZZARD'] and centro: return
        for it in ('ELIXIR', 'MAX ELIXIR', 'ETHER', 'MAX ETHER'):
            if not b.get(it): continue
            tudo = 'ELIXIR' in it; ok = menus.usar_item(s.e, it, p['nome'], golpe=None if tudo else baixo[0]); menus.fechar(s.e); s.log('PP baixo', pp, '->', it, ok, '' if ok else menus.motivo)
            if not ok: b[it] = 0; continue
            b[it] -= 1; p['pp'] = [min(estrategia.D.G(g).pp, n + (99 if 'MAX' in it else 10)) if tudo or g == baixo[0] else n for g, n in zip(p['golpes'], p['pp'])]; return
        if centro: s.log('PP baixo', pp, '-> Centro'); s.ir_curar()
    def fraco(s):
        """Precisa de Centro: HP baixo sem poção, ou quase sem PP para bater."""
        p = s.eu()
        if not p or not p['hpmax']: return False
        pp = sum(n for g, n in zip(p['golpes'], p['pp']) if estrategia.VALOR.get(g, 0) >= 15)
        return p['hp'] < p['hpmax'] * .3 and not any(s.mem['bolsa'].get(n) for n, _ in CURA) or pp < 4
    def destino(s):
        """Os tiles (ou o mapa) do passo atual, para mapas.caminho; None se ele não tem lugar certo."""
        a = s.passo and s.passo.alvo
        if not a: return None
        if isinstance(a, list): return [dst(x) for x in a]
        return dst(a) if len(a) == 2 else [t for t, _ in mapas.ao_lado(*dst(a))] + [dst(a)]
    def ir_curar(s):
        """Volta ao Centro mais perto e cura. Só serve um de onde ainda se chega ao passo atual: degrau só se desce, e de Cerulean não se volta para a Rota 4."""
        if not andar.ONDE and not andar.localizar(s.e): return False
        cs = []
        for cid, alvo in rota.ENFERMEIRA.items():
            l = [t for t, _ in mapas.ao_lado(*dst(alvo))]; r = s.custo(l) if l else None
            if r is not None: cs.append((r[0], cid, alvo, olho_mapa.Lugar(*l[0], 'Down')))
        if not cs: return False
        cs.sort(); fim = s.destino(); la = s.custo(fim) if fim else None                  # daqui já não se chega ao passo: qualquer Centro serve
        best = next((c for c in cs if la is None or s.custo(fim, c[3]) is not None), None)
        if best is None or best is not cs[0] and la[0] < best[0]: s.log('de', cs[0][1], 'eu não voltaria: sigo sem curar'); return False
        s.log('vou curar em', best[1]); return s.ate(best[2], encostar=True) and s.faz_curar(None)

    # ---------- andar ----------
    def custo(s, alvos, de=None):
        """(quadros, None) a pé ou (quadros, (elevador, andar)) passando por um elevador; None se não há jeito. de = outro ponto de partida, em vez de onde estou."""
        op = {k: v for k, v in s.poderes().items() if k in ('correr', 'surf', 'cortar', 'bici', 'passes')}; op['vencidos'] = andar.VENCIDOS
        eu = de or andar.ONDE; r = mapas.caminho(eu, alvos, **op) if eu else None
        if r is not None: return r.quadros, None
        melhor = None
        for el in ELEVADOR:
            predio = range(42, 47) if el == (1, 46) else range(47, 59); ls = {x[0] if isinstance(x[0], tuple) else x for x in (alvos if isinstance(alvos, list) else [alvos])}
            if not eu or el == (1, 46) and 'LIFT KEY' not in s.mem['bolsa'] or not any(m[0] == 1 and m[1] in predio for m in ls | {eu.mapa}): continue
            ida = 0 if eu.mapa == el else getattr(mapas.caminho(eu, el, **op), 'quadros', None)
            if ida is None: continue
            for m, M in mapas.MAPAS.items():
                t = next((t for t, w in M.warps.items() if w and w[0] == el), None)
                if t is None: continue                                                  # o andar em que estou também vale: o B4F do esconderijo tem dois lados sem ligação
                r = mapas.caminho(andar.Lugar(m, t[0], t[1] + 1, 'Down'), alvos, **op)
                if r is not None and (melhor is None or ida + 600 + r.quadros < melhor[0]): melhor = (ida + 600 + r.quadros, (el, enigmas._andar_de(m)))
        return melhor
    def por_elevador(s, alvo, encostar):
        """Sem caminho a pé: se um elevador resolve, vai nele até o andar certo."""
        c = s.custo([t for t, _ in mapas.ao_lado(alvo[0], alvo[1], alvo[2])] if encostar else alvo) if enigmas and andar.ONDE else None
        if not c or not c[1]: return False
        s.log('pelo elevador:', c[1]); return enigmas.elevador(s.e, ELEVADOR[c[1][0]], c[1][1]) == 'feito'
    def poderes(s):
        op = rota.poderes(s.passo.id) if s.passo else dict(correr=False)
        if s.passo and s.passo.id == 'tenis': op['correr'] = False                 # ainda vou ganhar
        return op
    def desobstruir(s, motivo):
        """Um item no chão tapando o corredor: pega e segue."""
        m = re.search(r'parado no caminho em \(\((\d+), (\d+)\), (\d+), (\d+)\)', motivo or '')
        if not m: return False
        g, n, x, y = map(int, m.groups()); ob = next((o for o in mapas.MAPAS[(g, n)].objetos if (o['x'], o['y']) == (x, y) and o['item']), None)
        if not ob or andar.encostar(s.e, ((g, n), x, y), **{k: v for k, v in s.poderes().items() if k != 'bici'}) != 'chegou' or not menus.falar(s.e): return False
        s.resolver(); s.recolhe(); s.log('item no caminho:', s.falas[-2:]); return True
    def recarregar_mapa(s, motivo):
        """Treinador vencido fechou um corredor de uma casa só: sai do mapa e volta, que ele reaparece no lugar de origem."""
        m = re.search(r'parado no caminho em \(\((\d+), (\d+)\), (\d+), (\d+)\)', motivo or '')
        if not m or not andar.ONDE or (1, 39) <= andar.ONDE.mapa <= (1, 41): return False                     # Victory Road: sair desfaz as pedras
        g, n, x, y = map(int, m.groups()); t = ((g, n), x, y); aqui = andar.ONDE.mapa; fora = list({w[0] for w in mapas.MAPAS[aqui].warps.values() if w and w[0] != aqui})
        op = {k: v for k, v in s.poderes().items() if k in ('correr', 'surf', 'cortar', 'passes')}; r = mapas.caminho(andar.ONDE, fora, ocupados=[t], vencidos=andar.VENCIDOS, **op) if fora else None
        if r is None or not r.passos: return False
        s.log('corredor fechado em', t, '-> saio para', r.passos[-1].para[0], 'e volto'); alvo = r.passos[-1].para[0]
        for _ in range(4):
            k = andar.ir(s.e, alvo, evitar=[t], **op)
            if k == 'chegou': andar.FIXOS.clear(); s.e.rodar(20); return True
            if k not in ('luta', 'texto') or not s.resolver(): return False
        return False
    def porta_liga(s, onde, op):
        """Salas da Liga: a porta do fundo só existe depois da vitória, então o mapa da ROM não a conhece. Vai até embaixo dela e sobe até a tela virar outra sala."""
        aqui = andar.ONDE.mapa; r = andar.ir(s.e, (aqui,) + onde, **op)
        if r != 'chegou': return r
        for _ in range(8):
            s.e.segurar('Up', 24); s.e.rodar(8)
            if ot.caixa(ot.cor15(s.e.tela())): return 'texto'
            if not s.no_mapa() or not andar.localizar(s.e) or andar.ONDE.mapa != aqui: break
        else: return 'preso'
        q = s.e.quadros; ant = None; iguais = 0                                                # na sala nova o jogo anda sozinho uns passos e fecha a porta
        while s.e.quadros - q < 900 and iguais < 3:
            s.e.rodar(12)
            if ot.cena(s.e.tela()) == 'luta' or ot.caixa(ot.cor15(s.e.tela())): return 'texto'
            l = andar.localizar(s.e) if s.no_mapa() else None; iguais = iguais + 1 if l and l.mapa != aqui and l[:3] == ant else 0; ant = l and l[:3]
        s.log('entrei em', ant); return 'chegou' if ant and ant[0] != aqui else 'preso'
    def mover(s, alvo, encostar, op):
        """andar.ir / andar.encostar; na Silph e na Mansão passa antes por enigmas, que abre porta de cartão e toca estátua."""
        a0 = alvo[0] if isinstance(alvo, list) and alvo else alvo; m = a0[0] if len(a0) == 3 else tuple(a0); eu = andar.ONDE and andar.ONDE.mapa
        dst_ = [t for t, _ in mapas.ao_lado(alvo[0], alvo[1], alvo[2])] if encostar else alvo; r = None
        if eu in LIGA and m != eu:
            k = s.porta_liga(LIGA[eu], op)
            if k != 'chegou': return k
            if andar.ONDE and andar.ONDE.mapa in LIGA and m != andar.ONDE.mapa: return s.mover(alvo, encostar, op)
        if enigmas and m in SILPH and eu in SILPH:
            for _ in range(3):                                                           # a 1ª tentativa às vezes só descobre que a porta está fechada
                r = enigmas.ir(s.e, dst_, cartao='CARD KEY' in s.mem['bolsa'], **op)
                if r != 'preso': break
        elif enigmas and m in MANSAO and len(a0) == 3: r = enigmas.mansao(s.e, dst_, **{k: v for k, v in op.items() if k in ('repel', 'surf', 'cortar')})
        if r not in (None, 'feito', 'chegou'): return r
        return (andar.encostar if encostar else andar.ir)(s.e, alvo, **op)
    def ate(s, alvo, p=None, encostar=False, tid=None, para=None, **mais):
        """Vai até alvo resolvendo o que interromper. para() True encerra antes. True = cheguei."""
        op = s.poderes(); resp = p.op.get('respostas') if p else None; presos = 0; alvo = [dst(a) for a in alvo] if isinstance(alvo, list) else dst(alvo)
        for vez in range(120):
            s.cuidar(); s.repelir(p)
            if p and p.op.get('repel'): op['repel'] = bool(s.mem.get('repel'))
            r = s.mover(alvo, encostar, {**op, **mais})
            if r == 'chegou': return True
            if r in ('luta', 'texto'):
                if not s.resolver(resp, tid): return False
                if para and para(): return True
                if s.mem.get('_perdas') != s.perdas: s.mem['_perdas'] = s.perdas; s.log('perdi; volto do Centro')
                if s.fraco() and not (p and p.tipo == 'curar') and not s.mem.get('_indo'):
                    s.mem['_indo'] = 1
                    try: s.ir_curar()
                    finally: s.mem['_indo'] = 0
                continue
            if r == 'preso' and alvo[0] in ESCONDERIJO and s.por_elevador(alvo, encostar): continue               # pela escada eu cairia no lado do B4F que não chega ao Giovanni
            if isinstance(alvo, tuple) and len(alvo) == 3 and andar.ONDE and andar.ONDE.mapa != alvo[0] and mapas.caminho(andar.ONDE, alvo[0], vencidos=andar.VENCIDOS, **{k: v for k, v in op.items() if k in ('correr', 'surf', 'cortar', 'bici', 'passes')}) is not None:
                r = andar.ir(s.e, alvo[0], **{**op, **mais})
                if r != 'preso': s.e.rodar(60); s.resolver(resp, tid); continue
            if r == 'preso' and s.desobstruir(andar.ULTIMO.get('motivo')): continue
            if r == 'preso' and s.recarregar_mapa(andar.ULTIMO.get('motivo')): continue
            if r == 'preso' and 'sem caminho' in (andar.ULTIMO.get('motivo') or '') and s.por_elevador(alvo, encostar): continue
            presos += 1; s.log('preso:', andar.ULTIMO.get('motivo'), andar.ONDE)
            if 'não voltou para o mapa' in (andar.ULTIMO.get('motivo') or '') and s.passinho(resp, tid): continue
            if presos > 3: return False
            s.e.rodar(40); s.resolver(resp, tid); andar.BARRADOS.clear(); andar.FIXOS.clear()
            if andar.localizar(s.e) is None: s.e.rodar(60); andar.localizar(s.e)
        return False
    def passinho(s, resp=None, tid=None):
        """Estou no mapa mas não reconheço o lugar (alguém tapando a vista no escuro, boneco num canto estranho): dá um passo e olha de novo."""
        Image.fromarray(s.e.tela()).save(os.path.join(config.TELAS, 'perdido_%s_%d_%s.png' % (s.e.nome, s.e.quadros, '_'.join(map(str, andar.ONDE[:3])) if andar.ONDE else '')))
        for t in ('Down', 'Up', 'Right', 'Left') * 2:
            if not s.no_mapa(): return s.resolver(resp, tid)
            s.e.segurar(t, 16); s.e.rodar(12)
            if s.no_mapa() and andar.localizar(s.e): s.log('passinho', t, '->', andar.ONDE); return True
        return False
    def procurar(s, alvo):
        """Ninguém respondeu em `alvo`: procura o personagem de lá pelo desenho, na tela toda. Devolve o tile onde ele está, ou None."""
        ob = next((o for o in mapas.MAPAS[alvo[:2]].objetos if (o['x'], o['y']) == alvo[2:]), None); l = andar.localizar(s.e)
        if ob is None or ob['item'] or l is None or l.mapa != alvo[:2]: return None
        t = s.e.tela(); o = olho_mapa.olhar(t, l); cod = olho_mapa.codigo(t)
        if not o.lugar: return None
        X, Y = o.cam[1:]; melhor = None
        for ty in range(l.y - 5, l.y + 6):
            for tx in range(l.x - 8, l.x + 9):
                for d, p, m in mapas.SPR.get(ob['gfx']) or ():
                    h, w = p.shape; x, y = 16 * tx - X + 8 - w // 2, 16 * ty - Y + 16 - h; a, b, c, f = max(y, 0), min(y + h, 160), max(x, 0), min(x + w, 240)
                    if b <= a or f <= c: continue
                    k = m[a - y:b - y, c - x:f - x]; n = int(k.sum())
                    if n < 40: continue
                    v = float(((cod[a:b, c:f] == p[a - y:b - y, c - x:f - x]) & k).sum() / n)
                    if v > .8 and (melhor is None or v > melhor[0]): melhor = (v, tx, ty)
        return alvo[:2] + melhor[1:] if melhor and melhor[1:] != alvo[2:] else None
    def alvo_vivo(s, alvo):
        """Onde está agora o personagem que mora em `alvo` (uns andam): procura o desenho dele na tela. Fora da tela, fica o lugar da ROM."""
        ob = next((o for o in mapas.MAPAS[alvo[:2]].objetos if (o['x'], o['y']) == alvo[2:]), None)
        if ob is None or ob['mov'] in mapas.FICAM or not andar.ONDE or andar.ONDE.mapa != alvo[:2]: return alvo
        t = s.e.tela(); o = olho_mapa.olhar(t, andar.ONDE)
        if not o.lugar: return alvo
        v = next((x for x in olho_mapa._por_modelo(olho_mapa.codigo(t), o) if x['id'] == ob['id']), None)
        return alvo[:2] + (v['x'], v['y']) if v else alvo
    def encostar_vivo(s, p, para):
        """Encosta em quem o passo pede, mesmo que a pessoa ande enquanto eu chego."""
        alvo = p.alvo
        for _ in range(6):
            if not s.ate(alvo, p, encostar=True, para=para): return False
            if para(): return True
            v = s.alvo_vivo(p.alvo)
            if v == alvo: return True
            alvo = v
        return True
    def esperar(s, p, maxq=900):
        """Cena do jogo andando sozinha: deixa passar até a condição do passo valer."""
        q = s.e.quadros
        while s.e.quadros - q < maxq:
            if s.feito(p): return True
            s.e.rodar(8)
            if ot.cena(s.e.tela()) not in ('mapa', 'preto', 'escuro', 'outra'):
                if not s.resolver(p.op.get('respostas'), p.op.get('treinador')): return False
        return s.feito(p)

    # ---------- passos ----------
    def faz_novo_jogo(s, p):
        if not menus.novo_jogo(s.e, p.op['nome'], p.op['rival']): return False
        s.e.rodar(20); andar.localizar(s.e, andar.Lugar(p.feito[1], 4, 4, None)); return s.esperar(p, 200)
    def faz_opcoes(s, p): return menus.opcoes(s.e, p.op['quer'])
    def faz_ir(s, p):
        if p.op.get('enigma'): return s.enigma(p)
        if p.op.get('retirar') and andar.ONDE and (1, 63) <= andar.ONDE.mapa <= (1, 71):
            if not menus.abrir_start(s.e, 'RETIRE') or not s.resolver(p.op.get('respostas')): return False
            s.e.rodar(30); s.resolver(p.op.get('respostas')); andar.ONDE = None; andar.localizar(s.e)
        ok = s.ate(p.alvo, p, para=lambda: s.feito(p)); fim = p.feito[1] if p.feito[0] == 'em' else None
        if ok and fim and not s.esperar(p, 60) and tuple(fim[:2]) != tuple(p.alvo[:2]): ok = s.ate(fim, p, para=lambda: s.feito(p))      # passei pela conversa/portaria: entra
        return s.esperar(p) if ok else False
    def faz_falar(s, p):
        if p.op.get('enigma'): return s.enigma(p)
        if p.alvo is None: return s.resolver(p.op.get('respostas')) and s.esperar(p, 6000)
        for _ in range(4):
            if not s.encostar_vivo(p, lambda: s.feito(p)): return False
            if s.feito(p): return True
            if p.op.get('usa'): menus.usar_item(s.e, p.op['usa'])
            elif not menus.falar(s.e):
                v = s.procurar(p.alvo); s.log('ninguém respondeu em', p.alvo, '| achei em', v)
                if not v or not s.ate(v, p, encostar=True, para=lambda: s.feito(p)) or not (s.feito(p) or menus.falar(s.e)): continue
            if p.feito[0] == 'golpe': return s.tutor(p, s.eu()['nome'])
            if not s.resolver(p.op.get('respostas'), p.op.get('treinador')): return False
            if p.feito[0] == 'time': s.olhar_time()                                       # ganhei um Pokémon de presente: só a tela do time mostra
            if s.esperar(p, 400):
                if p.id == 'pokedex': s.mem['bolas'] = 5
                return True
        return False
    def tutor(s, p, nome):
        """Golpe ensinado por gente (Mega Punch): fala, SIM, escolhe quem na tela do time e esquece o golpe combinado."""
        e = s.e; golpe = p.feito[2]; esq = p.op.get('esquecer'); m = s.eu(); cheio = len(m['golpes']) == 4; resp = {**SEMPRE, **(p.op.get('respostas') or {}), 'Should a move be deleted': 'sim', 'Stop': 'sim'}
        if cheio and esq not in m['golpes']: esq = min(m['golpes'], key=lambda g: estrategia.VALOR.get(g, 0))
        fim = lambda c, k: 'time' if k == 'time' and menus._time_livre(c) and not ot.caixa(c) else 'aprender' if k == 'aprender' else None; escolhi = False
        for _ in range(6):
            r = menus.avancar_texto(e, resp, 3000, 60, fim, 'A', ('time',))
            if r == 'time' and not escolhi:
                if menus.apontar_time(e, nome) is None: return False
                escolhi = bool(menus.aperta_ate(e, 'A', lambda c: not menus._time_livre(c), menus._time_livre, 60, 8))
            elif r == 'aprender': menus._esquecer(e, esq)
            elif r == 'time': e.rodar(4)
            else: break
        s.recolhe(); ok = any('learned' in ' '.join(t.split()) and golpe in t for t in s.falas)
        if ok:
            g = [golpe if cheio and x == esq else x for x in m['golpes']] + ([] if cheio else [golpe]); velho = dict(zip(m['golpes'], m['pp'])); m['golpes'] = g; m['pp'] = [velho.get(x, estrategia.D.G(x).pp) for x in g]
        return ok
    def freio(s, liga):
        """Na Ciclovia a bicicleta desce sozinha; com B segurado ela para. Ligado, todo comando leva o B junto."""
        e = s.e; C = type(e)
        if not liga: [e.__dict__.pop(k, None) for k in ('rodar', 'apertar', 'segurar')]; return
        def apertar(t, q=4, solta=4):
            C.apertar(e, t if 'B' in t.split(',') else t + ',B', q, 0)
            if solta: C.apertar(e, 'B', solta, 0)
        e.rodar = lambda n: C.apertar(e, 'B', n, 0); e.apertar = apertar; e.segurar = lambda t, q: apertar(t, q, 0)
    def faz_pegar(s, p):
        g, n, x, y = p.alvo
        if (g, n) != LADEIRA: return s.pegar_item(p)
        lado = [t for t, _ in mapas.ao_lado((g, n), x, y)]; perto = [(m, a, b - 3) for m, a, b in lado if mapas.MAPAS[m].col[b - 3, a] == 0]
        if not s.ate(perto or lado, p): return False
        s.freio(True)
        try: ok = s.ate(p.alvo, p, encostar=True) and menus.falar(s.e)
        finally: s.freio(False)
        s.resolver(); ok = ok and s.feito(p)
        if ok: s.mem['bolsa'][p.op['item']] = s.mem['bolsa'].get(p.op['item'], 0) + 1
        return ok
    def pegar_item(s, p):
        ok = s.faz_falar(p)
        if ok: s.mem['bolsa'][p.op['item']] = s.mem['bolsa'].get(p.op['item'], 0) + 1
        return ok
    def faz_luta(s, p):
        t = p.op.get('treinador'); minimo = .7 if p.op.get('nivel') else .5; s.cuidar(minimo); eu = s.eu()
        if p.op.get('nivel') and t not in s.venceu and eu and (eu.get('status') or eu['hp'] < .5 * eu['hpmax']): s.log('chefe à frente com', eu.get('status'), eu['hp'], '-> Centro'); s.ir_curar()
        if p.op.get('nivel') and t not in s.venceu: s.cuidar_pp(p.trecho[:2] != '11')
        if p.op.get('enigma') and not s.enigma(p): return False
        for _ in range(3):
            if t in s.venceu: break
            if p.op.get('gatilho'): ok = s.ate(p.op['gatilho'], p, tid=t, para=lambda: t in s.venceu); s.resolver(p.op.get('respostas'), t); s.esperar_luta(p, t)
            else:
                ok = s.encostar_vivo(p, lambda: t in s.venceu)
                if ok and t not in s.venceu: s.cuidar(minimo); menus.falar(s.e); s.resolver(p.op.get('respostas'), t)
            if not ok: return False
            if p.op.get('pode_perder') and 'luta' in s.mem: return s.esperar(p, 1500) or True
            if s.feito(p): return True
        return s.esperar(p, 900) or t in s.venceu
    def esperar_luta(s, p, t, maxq=600):
        q = s.e.quadros
        while s.e.quadros - q < maxq and t not in s.venceu and not s.feito(p):
            if ot.cena(s.e.tela()) in ('texto', 'pergunta', 'luta', 'transicao'): s.resolver(p.op.get('respostas'), t)
            else: s.e.rodar(4)
    def faz_curar(s, p):
        if p and p.op.get('opcional') == 'pular se HP > 70%' and s.eu()['hp'] > .7 * s.eu()['hpmax'] and not s.fraco(): return True
        alvo = p.alvo if p else None
        if alvo and not s.ate(alvo, p, encostar=True): return False
        if not menus.curar(s.e): return False
        estrategia.curou(s.mem); s.recolhe(); return True
    def faz_comprar(s, p):
        if not s.ate(p.alvo, p, encostar=True): return False
        quer = dict(p.op['itens']); ok = menus.comprar(s.e, quer); m = re.search(r'não dá para (\d+) (.+) \(tenho (\d+), custa (\d+)\)', menus.motivo or '') if not ok else None
        if not ok: s.log('compra:', menus.motivo)
        if m and int(m[3]) // int(m[4]) > 0: ok = menus.comprar(s.e, {m[2]: int(m[3]) // int(m[4])})
        if not ok and 'dinheiro' not in menus.motivo: return False
        s.olhar_bolsa(); return True
    def faz_vender(s, p):
        if not s.ate(p.alvo, p, encostar=True): return False
        ok = menus.vender(s.e, p.op['itens'])
        if not ok: s.log('venda:', menus.motivo)
        if ok or 'não tenho' in menus.motivo:
            for k in p.op['itens']: s.mem['bolsa'].pop(k, None)
            return True
        return False
    def escapar(s, p):
        """Sai de caverna ou prédio: DIG (de graça), senão ESCAPE ROPE, senão a pé."""
        ok = any('DIG' in m['golpes'] for m in s.mem['time']) and menus._pelo_time(s.e, 'DIG', next(m['nome'] for m in s.mem['time'] if 'DIG' in m['golpes']))
        if not ok and s.mem['bolsa'].get('ESCAPE ROPE'): ok = menus.usar_item(s.e, 'ESCAPE ROPE')
        if ok:
            antes = andar.ONDE.mapa if andar.ONDE else None; q = s.e.quadros
            while s.e.quadros - q < 1200:
                s.e.rodar(10)
                if s.no_mapa():
                    l = olho_mapa.olhar(s.e.tela(), None).lugar
                    if l and l.mapa != antes: s.e.rodar(40); andar.ONDE = None; andar.localizar(s.e); break
        s.log('escapei:', ok, menus.motivo if not ok else '', andar.ONDE and tuple(andar.ONDE)[:3]); return s.ate(p.feito[1], p)
    def faz_usar_item(s, p):
        it = p.op.get('item')
        if p.op.get('preparo_liga'): return s.preparar(p.op.get('hp', .9), True)
        if it is None: return True
        if it == 'ESCAPE ROPE': return s.escapar(p)
        alvo = s.eu()['nome'] if p.op.get('alvo') == rota.EU else p.op.get('alvo'); n = 0
        while menus.usar_item(s.e, it, alvo, evoluir=True):
            n += 1; s.mem['bolsa'][it] = max(0, s.mem['bolsa'].get(it, 1) - 1); s.recolhe()
            if p.op.get('quantos', 1) is not None and n >= p.op.get('quantos', 1): break
        menus.fechar(s.e); s.olhar_time(); s.log('usei', n, it); return n > 0
    def faz_ensinar(s, p):
        al = p.op['alvo']; al = (al,) if isinstance(al, str) else al; m = next((x for x in s.mem['time'] if x['nome'] in al), None)
        if not m: s.olhar_time(); m = next((x for x in s.mem['time'] if x['nome'] in al), None)
        if not m: s.log('ninguém para aprender', p.op['golpe']); return False
        esq = p.op['esquecer']; cheio = len(m['golpes']) == 4
        if cheio and (esq is None or esq not in m['golpes']): i = min(range(4), key=lambda i: estrategia.VALOR.get(m['golpes'][i], 0)); esq = m['golpes'][i]
        if not menus.ensinar(s.e, p.op['golpe'], m['nome'], esq if cheio else None):
            s.log('ensinar:', menus.motivo)                                              # MT some da caixa quando é usada: sumiu depois de uma tentativa = aprendeu e eu é que não vi
            if not (p.op['mt'].startswith('TM') and 'não está na lista' in (menus.motivo or '') and s.mem.get('tentei') == p.id): s.mem['tentei'] = p.id; return False
            s.log(p.op['golpe'], 'já foi usado: dou como aprendido no lugar de', esq if cheio else None)
        g = [x for x in m['golpes'] if not (cheio and x == esq)] if not cheio else [p.op['golpe'] if x == esq else x for x in m['golpes']]
        if not cheio: g.append(p.op['golpe'])
        velho = dict(zip(m['golpes'], m['pp'])); m['golpes'] = g; m['pp'] = [velho.get(x, estrategia.D.G(x).pp) for x in g]; return True
    def faz_trocar_ordem(s, p): return menus.trocar_ordem(s.e, p.op['a'], p.op['b']) and s.olhar_time()
    def faz_registrar(s, p):
        if p.op['item'] == 'BICYCLE': andar.PASSES.add('bici')
        return menus.registrar(s.e, p.op['item'])
    def faz_campo(s, p):
        if not s.ate(p.alvo, p, encostar=True): return False
        return menus.campo(s.e, p.op['golpe'])
    def reabastecer(s, minimo=10):
        """Perdi na Liga: sem X SPECIAL os golpes não derrubam ninguém de uma vez e o PP acaba antes do campeão. Voa a Celadon, compra e volta."""
        if s.mem['bolsa'].get('X SPECIAL', 0) >= minimo: return True
        vai = rota.passo('voar-celadon2'); loja = rota.passo('loja-xis2'); s.log('X SPECIAL acabando: compro mais em Celadon')
        ok = s.executar(vai) and s.executar(loja._replace(op=dict(loja.op, itens={'X SPECIAL': 20})))
        return s.executar(vai._replace(feito=('em', (3, 9)), op=dict(vai.op, cidade='INDIGO PLATEAU'))) and ok
    def sair(s):
        """Vai para a rua (mapas do grupo 3), pela saída mais perto."""
        if not andar.ONDE and not andar.localizar(s.e): return False
        if andar.ONDE.mapa[0] == 3: return True
        rua = [m for m in mapas.MAPAS if m[0] == 3]; r = mapas.caminho(andar.ONDE, rua, correr=True, cortar=True, vencidos=andar.VENCIDOS)
        if r is None: c = s.custo(rua); return bool(c) and s.por_elevador(rua, False) and s.sair()
        return s.ate(r.passos[-1].para[0])
    def faz_voar(s, p):
        if not s.sair(): s.log('não achei a rua para voar')
        ok = menus.voar(s.e, p.op['cidade'])
        if ok: s.e.rodar(20); andar.ONDE = None; andar.localizar(s.e, andar.Lugar(p.feito[1], 10, 10, None))
        return ok and s.esperar(p, 300)
    def faz_elevador(s, p):
        if not s.ate(p.alvo, p): return False
        return enigmas.elevador(s.e, p.op['painel'], p.op['andar']) == 'feito'
    def faz_teclas(s, p): return s.enigma(p)
    def enigma(s, p):
        nome = p.op['enigma']; f = getattr(enigmas, {'vr': 'pedras'}.get(nome[:2], nome), None) if enigmas else None
        if not f: raise Preso('sem enigma ' + nome)
        for _ in range(30):
            s.repelir(p); r = f(s.e, nome) if nome[:2] == 'vr' else f(s.e)
            if r == 'feito': return True
            if r in ('luta', 'texto'): s.resolver(p.op.get('respostas'))
            elif 'STRENGTH' in (menus.motivo or '') and 'não usou' in menus.motivo and not s.mem.get('_forca'):      # ninguém sabe empurrar: ensina agora
                s.mem['_forca'] = 1; s.log('sem STRENGTH; ensino agora:', s.faz_ensinar(rota.passo('ensinar-strength2'))); menus.motivo = ''
            else: s.log('enigma', nome, r, menus.motivo); s.e.rodar(60)
        return False
    def faz_capturar(s, p):
        """Anda de um lado para o outro no lugar com encontros e joga bola em quem interessa."""
        mid = p.op['mapa']; quais = p.op['quais']; tem = lambda q: any(m['nome'] in q for m in s.mem['time'])
        if tem(quais): return True
        if p.op.get('opcional'): s.log('sem', quais[0], 'até aqui; sigo e pego se aparecer'); return True
        k = rota.ROTA.index(p); depois = [q.op['quais'] for q in rota.ROTA[k + 1:k + 4] if q.tipo == 'capturar' and q.op['mapa'] == mid]      # aproveita quem o próximo passo quer
        if not s.ate(mid, p): return False
        for _ in range(p.op.get('limite', 60)):
            if tem(quais): return True                                                   # veio numa luta do caminho: não precisa de outro
            par = s.vaivem(mid)
            if not par: s.log('sem lugar com encontros perto'); return False
            r = andar.ir(s.e, par[0], **{**s.poderes(), 'lutas': 'indiferente'})
            if r == 'chegou': r = andar.ir(s.e, par[1], **{**s.poderes(), 'lutas': 'indiferente'})
            if r not in ('luta', 'texto'): continue
            q = s.e.quadros
            while ot.cena(s.e.tela()) != 'luta' and s.e.quadros - q < 400: s.e.rodar(2)
            d = ol.Diario(); st = menus.proxima(s.e, d); alvo = st and st.get('inimigo') and st['inimigo']['nome']
            if st and st['fase'] == 'acao' and d.treinador is False and (alvo in quais or any(alvo in q and not tem(q) for q in depois)):
                pegou = False; estrategia.jogador(s.mem, None, mid); golpes = 0
                while st and st['fase'] == 'acao':
                    try: a = estrategia.pegar(st, s.mem) if golpes < 2 and (st['eu'] or {}).get('hp', 0) > .3 * (s.eu() or {'hpmax': 1})['hpmax'] else ('bola',)
                    except Exception as x: s.log('ERRO pegar', repr(x)[:150]); a = ('bola',)
                    if a[0] == 'golpe' and menus.executar(s.e, a, d):                       # enfraquecer primeiro dobra a chance da bola
                        golpes += 1; st = menus.proxima(s.e, d); continue
                    pegou = menus.capturar(s.e, d=d); s.mem['bolas'] = max(0, s.mem.get('bolas', 5) - 1)
                    if pegou or 'escapou' not in menus.motivo: break
                    st = menus.ultimo
                s.log('captura de', alvo, '->', pegou, '' if pegou else menus.motivo)
                if pegou:
                    s.resolver(); s.olhar_time()
                    if tem(quais): return True
                    continue
                if ot.cena(s.e.tela()) in ('luta', 'time'): s.resolver()                              # 'time' = o principal desmaiou e o jogo exige outro
                if (s.eu() or {'hp': 1})['hp'] == 0 or st and st.get('fase') == 'trocar': s.olhar_time()
                if s.fraco(): s.ir_curar()
                if not s.tem_bola() and not (s.comprar_bolas() and s.ate(mid, p)): return False
            else: s.resolver()
            s.cuidar()
        return False
    def tem_bola(s):
        b = menus.ver_bolsa(s.e, 'POKé BALLS'); menus.fechar(s.e); s.mem['bolas'] = sum((b or {}).values()); s.log('bolas:', b); return bool(b)
    def comprar_bolas(s):
        l = andar.ONDE or andar.localizar(s.e); op = {k: v for k, v in s.poderes().items() if k in ('correr', 'surf', 'cortar', 'passes')}; best = None
        for n in ('Viridian', 'Pewter', 'Cerulean', 'Vermilion'):
            a = rota.LOJA[n]; r = mapas.caminho(l, [t for t, _ in mapas.ao_lado(a[:2], a[2], a[3])], vencidos=andar.VENCIDOS, **op)
            if r is not None and (best is None or r.quadros < best[0]): best = (r.quadros, n, a)
        if not best: return False
        s.log('acabaram as bolas; compro em', best[1]); ok = s.ate(best[2], encostar=True) and menus.comprar(s.e, {'POKé BALL': 4}); m = s.eu()
        if m and m['hp'] < .5 * m['hpmax']: s.ir_curar()                            # o Centro é ao lado da loja
        return ok
    def vaivem(s, mid):
        """Dois tiles vizinhos com encontro, o mais perto de mim."""
        l = andar.localizar(s.e) or andar.ONDE; M = mapas.MAPAS[mid]
        if not l: return None
        bons = [(x, y) for y in range(M.h) for x in range(M.w - 1) if M.enc[y, x] == 1 and M.enc[y, x + 1] == 1 and M.col[y, x] == 0 and M.col[y, x + 1] == 0]
        bons.sort(key=lambda t: abs(t[0] - l.x) + abs(t[1] - l.y) if l.mapa == mid else t[1])
        for x, y in bons[:12]:
            if mapas.caminho(l, (mid, x, y)) is not None: return (mid, x, y), (mid, x + 1, y)
        return None

    # ---------- a corrida ----------
    def executar(s, p):
        s.passo = p; s.falas = []; menus.falas.clear(); q = s.e.quadros; o = str(p.op.get('opcional') or '')
        if 'quem use' in o and any(o.split()[-1] in m['golpes'] for m in s.mem['time']): s.log('pulei', p.id); return True
        for vez in range(1 if p.op.get('opcional') else 3):
            try: ok = getattr(s, 'faz_' + p.tipo)(p)
            except Preso as x: s.log('PRESO', x); ok = False
            if ok: break
            Image.fromarray(s.e.tela()).save(os.path.join(config.TELAS, 'naodeu_%s_%s.png' % (s.e.nome, p.id)))
            s.log('falas:', s.falas[-4:]); s.log('não deu (%d): %s | menus: %s | andar: %s' % (vez + 1, p.id, menus.motivo, andar.ULTIMO.get('motivo')))
            if ot.cena(s.e.tela()) == 'luta' or not s.resolver(p.op.get('respostas')): menus.fechar(s.e)
            andar.localizar(s.e)
        if ok and p.id in ('cura-silph', 'cura-torre'): estrategia.curou(s.mem)
        if ok and p.id == 'tenis': andar.CORRE[0] = True
        m = s.eu(); s.log(('ok    ' if ok else 'FALHOU') + ' %-18s %5d quadros' % (p.id, s.e.quadros - q), '|', m and '%s %s HP %s/%s' % (m['nome'], m['nivel'], m['hp'], m['hpmax']), '|', andar.ONDE and tuple(andar.ONDE)[:3], ok=ok, quadros=s.e.quadros - q)
        return ok


def dst(a): return ((a[0], a[1]), a[2], a[3]) if len(a) == 4 else tuple(a)       # rota.py escreve (g, n, x, y); andar quer ((g, n), x, y)
def vigiar(j, seg=40):
    """Sem novidade no registro por `seg` segundos: grava a última tela que eu vi e onde o código está (só para depurar)."""
    e = j.e; olha = e.tela; j.ultimo = time.time(); eu = threading.get_ident()
    def tela(): t = olha(); j.vista = t; return t
    e.tela = tela; j.vista = None
    def laco():
        n = 0
        while True:
            time.sleep(5)
            if time.time() - j.ultimo < seg: n = 0; continue
            if n % 8 == 0:
                q = [x for x in traceback.extract_stack(sys._current_frames()[eu]) if x.filename.startswith(config.RAIZ)]
                print('  [calado há %d s, quadro %d] %s | fala: %r' % (time.time() - j.ultimo, e.quadros, ' > '.join('%s:%d' % (x.name, x.lineno) for x in q[-7:]), (menus.falas or [''])[-1][-90:]), flush=True)
                if j.vista is not None: Image.fromarray(j.vista).save(os.path.join(config.TELAS, 'calado.png'))
            n += 1
    threading.Thread(target=laco, daemon=True).start()
def norm(k): return k.replace('é', 'é')
def hms(x): x = int(x); return '%d:%02d:%02d' % (x // 3600, x // 60 % 60, x % 60)


def recarregar(j):
    """Relê o código do disco no meio da partida (dá para consertar um erro sem perder a partida), guardando o que já sei do jogo."""
    import importlib
    import jogar as J
    a = andar; guarda = {k: getattr(a, k) for k in ('ONDE', 'CENTRO', 'AUSENTES', 'PRESENTES', 'BARRADOS', 'VENCIDOS', 'PASSES', 'CORRE')}
    for m in (ot, ol, olho_mapa, menus, estrategia, rota, a) + ((enigmas,) if enigmas else ()): importlib.reload(m)
    for k, v in guarda.items(): setattr(a, k, v)
    importlib.reload(J); j.__class__ = J.Jogador
def gloria(j):
    """Depois da última fala do Oak: segue apertando até o registro no Hall da Fama e guarda as telas."""
    e = j.e; q = e.quadros; n = 0; foto = -999; ult = ''
    while e.quadros - q < 5400:
        c = ot.cor15(e.tela()); cx = ot.caixa(c)
        if cx and cx.texto != ult: ult = cx.texto; j.log('fala:', repr(ult))
        if e.quadros - foto > 180: foto = e.quadros; n += 1; Image.fromarray(e.tela()).save(os.path.join(config.TELAS, 'hall_%02d.png' % n))
        if cx: e.apertar('A', 2, 6)
        else: e.rodar(8)

def correr(j):
    """A corrida: percorre a rota até o Hall da Fama e NUNCA desiste. Passo que falha é refeito, com o código relido do disco a cada nova tentativa."""
    id = rota.ROTA[0].id; falhas = 0
    while id:
        R = rota.ROTA; k = next(i for i, p in enumerate(R) if p.id == id); p = R[k]
        derrotas = j.perdas
        try: ok = j.executar(p)
        except (ConnectionError, KeyboardInterrupt): raise
        except Exception as x: j.log('ERRO', p.id, repr(x)[:200]); traceback.print_exc(); ok = False
        if ok and k == 0:                                                                # o jogo repete tudo igual se os botões caírem nos mesmos quadros: espera sorteada, para a sorte ser de verdade
            n = random.SystemRandom().randint(1, 400); j.e.rodar(n); j.log('sorte', n)
        if ok or p.op.get('opcional') or falhas >= 6 and p.op.get('dispensavel'): falhas = 0; id = R[k + 1].id if k + 1 < len(R) else None; continue
        if j.perdas > derrotas and p.op.get('treinador') in ELITE:                       # perdeu na Liga: ela recomeça do zero, com a experiência ganha e o time curado
            j.venceu -= ELITE; j.log('RECUPERAR', 'perdi na Liga em', p.id, '-> volto à Lorelei'); recarregar(j); andar.localizar(j.e); j.olhar_time(); j.olhar_bolsa(); falhas = 0; id = 'loja-indigo2'
            try: j.reabastecer()
            except (ConnectionError, KeyboardInterrupt): raise
            except Exception as x: j.log('ERRO ao reabastecer', repr(x)[:200])
            continue
        falhas += 1; Image.fromarray(j.e.tela()).save(os.path.join(config.TELAS, 'corrida_%s_%d.png' % (p.id, falhas))); j.log('RECUPERAR', p.id, 'falha', falhas)
        try:
            recarregar(j)
            menus.fechar(j.e); j.resolver(p.op.get('respostas')); andar.BARRADOS.clear(); andar.localizar(j.e)
            if falhas % 3 == 0 and andar.ONDE: andar.ONDE = None; andar.localizar(j.e)
            if falhas % 4 == 0: andar.FIXOS.clear(); j.passo = p; j.log('mesmo erro %d vezes: vou ao Centro e volto' % falhas, j.ir_curar())     # sair do mapa põe todo mundo de volta no lugar
        except (ConnectionError, KeyboardInterrupt): raise
        except Exception as x: j.log('ERRO ao recuperar', repr(x)[:200])
    j.zerou = time.time() - j.t0; j.log('HALL DA FAMA', '| derrotas:', j.perdas, zerou=round(j.zerou, 1), derrotas=j.perdas); gloria(j)


SAVES = os.path.join(config.EMULADOR, 'GBA', 'SaveRAM'); MARCA = os.path.join(SAVES, 'save-do-robo.txt')
def saves(): return [os.path.join(SAVES, f) for f in os.listdir(SAVES) if f.endswith('.SaveRAM') or '.SaveRAM.' in f] if os.path.isdir(SAVES) else []
def soma(arq):
    with open(arq, 'rb') as f: return hashlib.sha1(f.read()).hexdigest()


def jogo_novo():
    """Tira os saves da frente, para toda partida começar em NEW GAME. Vão para SaveRAM/antigos. Só o que é reconhecido, pela soma, como save que
    o robô deixou ganha o nome "robo ..." (ficam os 3 últimos). Qualquer outro pode ser seu: ganha o nome "seu save ..." e nunca é apagado."""
    v = os.path.join(SAVES, 'antigos'); os.makedirs(v, exist_ok=True); meus = ''
    if os.path.exists(MARCA):
        with open(MARCA, encoding='utf-8') as f: meus = f.read()
    for f in saves(): os.replace(f, os.path.join(v, ('robo ' if soma(f) in meus else 'seu save ') + time.strftime('%Y%m%d-%H%M%S ') + os.path.basename(f)))
    for f in sorted(f for f in os.listdir(v) if f.startswith('robo '))[:-3]: os.remove(os.path.join(v, f))


def assina():
    """No fim da partida: anota a soma do save que o robô deixou, para jogo_novo() saber que é dele."""
    with open(MARCA, 'w', encoding='utf-8') as f: f.write('Somas dos saves que o robô deixou nesta pasta (robo/jogar.py):\n' + '\n'.join(map(soma, saves())) + '\n')


def main(op):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace'); sys.stderr.reconfigure(encoding='utf-8', errors='replace')          # "> log.txt" no Windows não aguenta o símbolo do NIDORAN
    os.makedirs(config.LOGS, exist_ok=True); os.makedirs(config.TELAS, exist_ok=True); jogo_novo(); plateia = None
    if op.palco: import palco; plateia = palco.Palco()
    e = emu.Corrida(palco=plateia).abrir(mostrar=op.janela); cod = 0
    j = Jogador(e, op.registro or os.path.join(config.LOGS, 'partida-%s.jsonl' % time.strftime('%Y%m%d-%H%M%S')))
    if plateia: plateia.jogador = j
    vigiar(j, 60)
    acabou = threading.Event()
    def tempo(): acabou.set(); e.fechar(); assina(); print('Acabou o tempo pedido.', flush=True); os._exit(3)
    if op.segundos: threading.Timer(op.segundos, tempo).start()
    try:
        correr(j)
        for _ in range(op.creditos): e.rodar(60)                                           # deixa os créditos correrem, sem apertar nada
    except BaseException:
        if acabou.is_set(): time.sleep(30)                                                 # fui eu que fechei o emulador: tempo() encerra o programa
        traceback.print_exc(); cod = 2
        try: Image.fromarray(e.tela()).save(os.path.join(config.TELAS, 'erro.png'))
        except Exception: pass
    finally: e.fechar(); assina()
    sys.exit(cod)


if __name__ == '__main__': main(_op)
