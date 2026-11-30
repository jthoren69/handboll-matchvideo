import assert from 'node:assert/strict';
import { test } from 'node:test';
import { beraknaAvvikelse, matKlockan } from '../../app/js/klocka.js';
import { varaktighet } from '../../app/js/live.js';

/** En server vars klocka går avvikelse ms före, med Date-huvud i hela sekunder. */
function server(avvikelse, rtt = 40) {
  let lokal = 1_900_000_000_123;
  return {
    nu: () => lokal,
    hamta: async (adress, val) => {
      assert.match(adress, /\?tid=\d+$/);
      assert.equal(val.cache, 'no-store');
      lokal += rtt / 2;
      const datum = new Date(Math.floor((lokal + avvikelse) / 1000) * 1000).toUTCString();
      lokal += rtt / 2 + 137;
      return { headers: { get: () => datum } };
    },
  };
}

for (const avvikelse of [0, 2345, -61_500]) {
  test(`klockavvikelsen ${avvikelse} ms bestäms inom osäkerheten`, async () => {
    const s = server(avvikelse);
    const r = await matKlockan({ hamta: s.hamta, nu: s.nu, antal: 9, paus: 0 });
    assert.ok(Math.abs(r.avvikelse_ms - avvikelse) <= r.osakerhet_ms, JSON.stringify(r));
    assert.ok(r.osakerhet_ms < 250, JSON.stringify(r));
    assert.equal(r.kalla, 'http-date');
  });
}

test('utan nät ges ingen referens', async () => {
  assert.equal(await matKlockan({ hamta: async () => { throw new TypeError('nät'); }, paus: 0 }), null);
  assert.equal(beraknaAvvikelse([]), null);
});

test('motsägande svar ger stor osäkerhet', () => {
  const r = beraknaAvvikelse([{ fore: 0, efter: 10, server: 1000 }, { fore: 20, efter: 30, server: 9000 }, { fore: 40, efter: 50, server: 9000 }]);
  assert.ok(r.osakerhet_ms >= 500);
});

test('anfallstiden visas i minuter och sekunder', () => {
  assert.equal(varaktighet(0.9), '0:00');
  assert.equal(varaktighet(75.2), '1:15');
});
