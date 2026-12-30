# Publicar a sua página

Opcional: um endereço seu, `NOME.pages.dev`, na sua conta (grátis) da Cloudflare, para outras pessoas verem o seu robô.

```
robô  ->  transmissor (Python)  ->  sala (Cloudflare)  ->  visitantes
```

O robô solta a tela numa porta do próprio computador e não espera resposta: se a transmissão cair, ele nem fica sabendo. O transmissor junta 15 imagens por segundo, manda só o que mudou, uma mensagem por segundo, e reconecta sozinho. A **sala** (`site/sala`), um Worker sem endereço próprio, repassa a mensagem a quem está assistindo. A **página** (`site/pages`) fica no Cloudflare Pages.

1. Escolha o NOME e ponha no lugar de `gamerdeferias` em `site/pages/wrangler.jsonc` e no endereço da imagem `capa.png`, em `site/public/index.html`. O nome da sala, `ia-firered-sala`, pode ficar como está.
2. Crie o token, a senha que só o seu transmissor conhece. Ele fica em `segredos/token.txt`, fora do git:
   ```
   python transmissao/gerar_token.py
   ```
3. Publique. O comando do meio pede o token: cole o conteúdo do arquivo. Se o NOME já tiver dono, o endereço sai com um final a mais: use o que ele mostrar. A página é publicada de novo no fim porque o token só vale a partir da publicação seguinte.
   ```
   cd site
   npm install
   npx wrangler pages project create NOME --production-branch main --force
   npm run publicar
   cd pages
   npx wrangler pages secret put TOKEN_TRANSMISSOR
   cd ..
   npm run publicar:pagina
   ```
4. Ligue o robô transmitindo:
   - **Windows**: ponha `"servidor": "wss://NOME.pages.dev/transmitir"` no `config.json` e rode `python transmissao/maratona.py`.
   - **Linux**: escreva `ZERA_SERVIDOR=wss://NOME.pages.dev/transmitir` em `linux/ambiente` e rode `sh linux/robo.sh ligar`.

**Quanto gasta.** Medido em velocidade normal: uns 8 KB/s de envio, 0,7 GB por dia, e o mesmo tanto para cada pessoa assistindo. Com gente assistindo as 24 horas são 86.400 mensagens por dia, que a Cloudflare conta como 4.320 requisições, de 100 mil grátis. Abrir a página não gasta nada; assistir soma uma requisição da porta e uma da sala. Sem ninguém assistindo, vai uma imagem por minuto.

**Quantas pessoas entraram.** A página `NOME.pages.dev/visitas` mostra o total de cada dia, sem cookies e sem guardar quem são. Ela só abre com a sua chave, que o `gerar_token.py` deixa em `segredos/visitas.txt`. Em `site/pages`, rode `npx wrangler pages secret put CHAVE_VISITAS`, cole a chave, publique a página de novo e abra `https://NOME.pages.dev/visitas#CHAVE`.
