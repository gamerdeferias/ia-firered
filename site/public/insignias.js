// Desenhos simples para as oito insígnias, os mesmos do vídeo. Não são os do jogo.
const pol = (n, r, g = 0) => Array.from({ length: n }, (_, i) => [50 + r * Math.sin(2 * Math.PI * i / n + g), 50 - r * Math.cos(2 * Math.PI * i / n + g)].map((v) => v.toFixed(1)).join()).join(" ");
const est = (n, a, b) => Array.from({ length: 2 * n }, (_, i) => { const r = i % 2 ? b : a; return [50 + r * Math.sin(Math.PI * i / n), 50 - r * Math.cos(Math.PI * i / n)].map((v) => v.toFixed(1)).join(); }).join(" ");
const P = (pontos, cor) => `<polygon points="${pontos}" fill="${cor}"/>`, O = (x, y, rx, ry, cor) => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${cor}"/>`, R = 44;
const petalas = ["#eb5f5f", "#f5a546", "#f5dc5a", "#78cd6e", "#55b9cd", "#5a82e1", "#9669d7", "#e16eb4"].map((c, i) => O(50 + R * .62 * Math.sin(Math.PI * i / 4), 50 - R * .62 * Math.cos(Math.PI * i / 4), R * .36, R * .36, c)).join("");
export const NOMES = ["Brock, em Pewter", "Misty, em Cerulean", "Lt. Surge, em Vermilion", "Erika, em Celadon", "Koga, em Fuchsia", "Sabrina, em Saffron", "Blaine, em Cinnabar", "Giovanni, em Viridian"];
export const DESENHOS = [
  P(pol(8, R, Math.PI / 8), "#969ca8") + P(pol(8, R * .55, Math.PI / 8), "#cdd2dc"),
  P("50,2 82,59 18,59", "#4a96eb") + O(50, 62, 34, 32, "#4a96eb") + O(50, 61, 17, 11, "#aad4ff"),
  P(est(8, R * 1.05, R * .62), "#ffaa2d") + O(50, 50, R * .4, R * .4, "#ffe278"),
  petalas + O(50, 50, R * .36, R * .36, "#faf8eb"),
  O(29, 37, 23, 22, "#ee5c96") + O(71, 37, 23, 22, "#ee5c96") + P("9,49 91,49 50,94", "#ee5c96"),
  O(50, 50, R, R, "#d6a434") + O(50, 50, R * .58, R * .58, "#ffdc78"),
  P(pol(4, R * 1.1), "#de3e34") + P(pol(4, R * .6), "#ff965a"),
  P("50,2 81,41 70,83 50,94 30,83 19,41", "#46ac60") + '<path d="M50 15V94" stroke="#b4ebaa" stroke-width="6"/>',
].map((d) => `<svg viewBox="0 0 100 100" aria-hidden="true">${d}</svg>`);
