// Abre as mensagens gravadas em ARQUIVO com o decodificador da página e imprime um resumo (SHA-256) dos quadros. Usado por testa_transmissao.py.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { Decodificador } from "../site/public/decodifica.js";
const b = readFileSync(process.argv[2]), dec = new Decodificador(), h = createHash("sha256"); let p = 0, n = 0, msgs = 0, painel = {};
while (p < b.length) {
  const t = b.readUInt32LE(p); p += 4; const m = await dec.mensagem(b.subarray(p, p + t)); p += t; msgs++;
  for (const q of m?.quadros ?? []) { h.update(new Uint8Array(q.cores.buffer)); n++; }
  Object.assign(painel, m?.painel);
}
console.log(JSON.stringify({ msgs, quadros: n, resumo: h.digest("hex"), painel }));
