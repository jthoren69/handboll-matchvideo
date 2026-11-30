// dB-spektrum som AnalyserNode.getFloatFrequencyData (Blackman-fönster, ingen utjämning).
// Används av mätningen och testerna; i appen räknar webbläsaren spektrumet.

export function skapaSpektrum(N = 2048) {
  const rev = new Uint32Array(N);
  for (let i = 0; i < N; i += 1) {
    let r = 0;
    for (let b = 1, x = i; b < N; b <<= 1, x >>= 1) r = (r << 1) | (x & 1);
    rev[i] = r;
  }
  const fonster = Float64Array.from({ length: N },
    (_, i) => 0.42 - 0.5 * Math.cos((2 * Math.PI * i) / N) + 0.08 * Math.cos((4 * Math.PI * i) / N));
  const cos = Float64Array.from({ length: N / 2 }, (_, j) => Math.cos((-2 * Math.PI * j) / N));
  const sin = Float64Array.from({ length: N / 2 }, (_, j) => Math.sin((-2 * Math.PI * j) / N));
  const re = new Float64Array(N);
  const im = new Float64Array(N);
  const ut = new Float32Array(N / 2);
  return (prov, pos = 0) => {
    for (let i = 0; i < N; i += 1) { re[rev[i]] = (prov[pos + i] || 0) * fonster[i]; im[rev[i]] = 0; }
    for (let l = 2; l <= N; l <<= 1) {
      const steg = N / l;
      for (let i = 0; i < N; i += l) {
        for (let j = 0; j < l / 2; j += 1) {
          const a = i + j;
          const b = a + l / 2;
          const c = cos[j * steg];
          const s = sin[j * steg];
          const tr = re[b] * c - im[b] * s;
          const ti = re[b] * s + im[b] * c;
          re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
        }
      }
    }
    for (let k = 0; k < N / 2; k += 1) ut[k] = 20 * Math.log10(Math.hypot(re[k], im[k]) / N + 1e-12);
    return ut;
  };
}
