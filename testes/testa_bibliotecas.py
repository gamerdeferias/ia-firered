"""Toda biblioteca que o código importa, até no meio de uma função, está instalada? Roda na montagem da imagem.
Sem isto, uma que falte só aparece quando o robô chega na parte do jogo que a usa."""
import ast, glob, importlib.util, os, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); usa = {}
arqs = [f for p in ('robo', 'transmissao', 'testes') for f in glob.glob(os.path.join(RAIZ, p, '*.py'))] + glob.glob(os.path.join(RAIZ, '*.py'))
nossos = {os.path.splitext(os.path.basename(f))[0] for f in arqs}
for f in arqs:
    with open(f, encoding='utf-8') as a: arvore = ast.parse(a.read())
    for n in ast.walk(arvore):
        nomes = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ''] if isinstance(n, ast.ImportFrom) else []
        for x in (m.split('.')[0] for m in nomes):
            if x and x not in sys.stdlib_module_names and x not in nossos: usa.setdefault(x, os.path.relpath(f, RAIZ))
falta = {x: f for x, f in usa.items() if importlib.util.find_spec(x) is None}
print('bibliotecas usadas:', ', '.join(sorted(usa)))
if falta: sys.exit('FALTA instalar: ' + ', '.join('%s (usada em %s)' % k for k in sorted(falta.items())))
print('todas instaladas')
