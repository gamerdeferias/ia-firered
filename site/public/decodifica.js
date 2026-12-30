// Abre as mensagens da transmissão. O formato está explicado em transmissao/formato.py.
export const L = 240, A = 160, N = L * A, CHAVE = 2;
export const BOTOES = ["A", "B", "Up", "Down", "Left", "Right", "Start", "Select", "L", "R"];

// cor de 15 bits do GBA -> pixel RGBA do navegador
export const RGBA = new Uint32Array(32768);
for (let c = 0; c < 32768; c++) {
  const v = (x) => Math.round((x & 31) * 255 / 31);
  RGBA[c] = (255 << 24 | v(c) << 16 | v(c >> 5) << 8 | v(c >> 10)) >>> 0;
}

async function infla(bytes) {
  const s = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate"));
  return new Uint8Array(await new Response(s).arrayBuffer());
}

export class Decodificador {
  ant = null;
  // Devolve { painel, quadros: [{ ms, botoes, cores }] }, ou null se ainda falta a mensagem chave.
  async mensagem(buf) {
    const b = new Uint8Array(buf), chave = b[0] === CHAVE;
    if (!chave && !this.ant) return null;
    const d = await infla(b.subarray(1)), v = new DataView(d.buffer);
    let p = 2 + v.getUint16(0, true);
    const painel = JSON.parse(new TextDecoder().decode(d.subarray(2, p))), nq = d[p++], cab = [];
    for (let k = 0; k < nq; k++, p += 7) cab.push([v.getUint16(p, true), v.getUint16(p + 2, true), d[p + 4], v.getInt8(p + 5), v.getInt8(p + 6)]);
    const nc = v.getUint16(p, true), cores = new Uint16Array(nc + 1); p += 2;
    for (let k = 1; k <= nc; k++, p += 2) cores[k] = v.getUint16(p, true);
    const altos = nc > 255 ? nq * N : 0, quadros = [];
    let ant = chave ? new Uint16Array(N) : this.ant;
    for (let k = 0; k < nq; k++, p += N) {
      const [ms, botoes, rola, dx, dy] = cab[k], q = new Uint16Array(N);
      for (let y = 0, i = 0; y < A; y++) {
        const ly = ((y - dy + A) % A) * L;
        for (let x = 0; x < L; x++, i++) {
          const s = altos ? d[p + i] | d[p + i + altos] << 8 : d[p + i];
          q[i] = s ? cores[s] : rola ? ant[ly + (x - dx + L) % L] : ant[i];
        }
      }
      quadros.push({ ms, botoes, cores: q }); ant = q;
    }
    this.ant = ant;
    return { chave, painel, quadros };
  }
}
