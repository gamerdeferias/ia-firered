"""Cria a senha do transmissor e a chave da página de visitas (uma vez): guarda em segredos/ (token.txt e visitas.txt) e em site/.dev.vars, para o teste local.

    python transmissao/gerar_token.py          cria se ainda não existe
    python transmissao/gerar_token.py --novo   troca a senha do transmissor por outra
Tudo isso fica fora do git. Na publicação, os mesmos valores vão para o servidor com: npx wrangler pages secret put TOKEN_TRANSMISSOR e CHAVE_VISITAS (na pasta site/pages)"""
import os, secrets, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(RAIZ, 'robo'))
import config

novo = '--novo' in sys.argv or not os.path.exists(config.TOKEN)
if novo:
    os.makedirs(os.path.dirname(config.TOKEN), exist_ok=True)
    with open(config.TOKEN, 'w', encoding='utf-8') as f: f.write(secrets.token_urlsafe(32))
with open(config.TOKEN, encoding='utf-8') as f: t = f.read().strip()
VISITAS = os.path.join(os.path.dirname(config.TOKEN), 'visitas.txt')
if not os.path.exists(VISITAS):
    with open(VISITAS, 'w', encoding='utf-8') as f: f.write(secrets.token_urlsafe(24))
with open(VISITAS, encoding='utf-8') as f: v = f.read().strip()
with open(os.path.join(RAIZ, 'site', '.dev.vars'), 'w', encoding='utf-8', newline='\n') as f: f.write('TOKEN_TRANSMISSOR="%s"\nCHAVE_VISITAS="%s"\n' % (t, v))
print('token novo criado' if novo else 'o token já existia; mantido')
