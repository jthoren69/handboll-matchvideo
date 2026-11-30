// Visseldetektorn mot syntetiska ljud. Inget riktigt ljud används.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { skapaDetektor, STANDARD } from '../../app/js/vissla.js';
import { skapaSpektrum } from '../../tools/spektrum.mjs';

const SR = 48000;
const N = 2048;
const HOPP = 1024;

/** Brus plus toner: [start_s, slut_s, frekvens(t) i Hz, amplitud]. */
function ljud(sekunder, toner, brus = 0.05) {
  let slump = 12345;
  const prov = new Float32Array(Math.round(sekunder * SR));
  const fas = toner.map(() => 0);
  for (let i = 0; i < prov.length; i += 1) {
    slump = (slump * 1103515245 + 12345) % 2147483648;
    const t = i / SR;
    let v = brus * ((slump / 2147483648) * 2 - 1);
    toner.forEach(([a, b, f, amp], j) => {
      if (t >= a && t < b) {
        fas[j] += (2 * Math.PI * f(t - a)) / SR;
        v += amp * Math.sin(fas[j]);
      }
    });
    prov[i] = v;
  }
  return prov;
}

function detektera(prov, installningar) {
  const d = skapaDetektor(SR, N, installningar);
  const spektrum = skapaSpektrum(N);
  const ut = [];
  let ruta = 0;
  for (let pos = 0; pos + N <= prov.length; pos += HOPP, ruta += 1) ut.push(...d.ny(spektrum(prov, pos), (ruta * HOPP) / SR));
  return [...ut, ...d.slut((ruta * HOPP) / SR)];
}

const fast = (hz) => () => hz;

test('en stabil vissling hittas med rätt tid och frekvens', () => {
  const [v, ...resten] = detektera(ljud(3, [[1, 1.4, fast(3850), 0.3]]));
  assert.equal(resten.length, 0);
  assert.ok(Math.abs(v.start_s - 1) < 0.1, JSON.stringify(v));
  assert.ok(Math.abs(v.frekvens_hz - 3850) < 15, JSON.stringify(v));
  assert.ok(v.varaktighet_ms >= 300 && v.varaktighet_ms <= 420, JSON.stringify(v));
});

test('korta signaler i följd blir en vissling', () => {
  const ut = detektera(ljud(3, [[0.5, 0.8, fast(3900), 0.3], [1.0, 1.3, fast(3900), 0.3]]));
  assert.equal(ut.length, 1);
  assert.equal(ut[0].toner, 2);
});

test('glidande ton (röst, sång) larmar inte', () => {
  assert.deepEqual(detektera(ljud(3, [[1, 1.5, (t) => 3350 + 1800 * t, 0.3]])), []);
});

test('för kort ton, fel frekvens och svag ton larmar inte', () => {
  assert.deepEqual(detektera(ljud(2, [[0.5, 0.6, fast(3850), 0.3]])), []);
  assert.deepEqual(detektera(ljud(2, [[0.5, 1.0, fast(2500), 0.3]])), []);
  assert.deepEqual(detektera(ljud(2, [[0.5, 1.0, fast(3850), 0.004]], 0.2)), []);
});

test('tröskeln styr känsligheten', () => {
  // Tonen har ungefär −4,5 dB av bredbandet.
  const svag = ljud(2, [[0.5, 1.0, fast(3850), 0.07]], 0.2);
  assert.equal(detektera(svag, { andel_db: -7 }).length, 1);
  assert.equal(detektera(svag, { andel_db: -2 }).length, 0);
  assert.equal(STANDARD.andel_db, -5);
});
