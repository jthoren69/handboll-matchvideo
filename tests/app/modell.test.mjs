import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as m from '../../app/js/modell.js';
import { tolkaSchema, UPPTAGNA_TANGENTER } from '../../app/js/schema.js';
import { lasJson, schema } from './hjalp.mjs';

for (const fall of lasJson('../fall/anfall.json').fall) {
  test(`anfall: ${fall.namn}`, () => {
    const taggar = fall.taggar.map(([start, kod, falt = {}], i) => m.tomTagg({ id: `t${i}`, kod, start, ...falt }));
    const ut = m.harledAnfall(taggar, schema, 'video').anfall;
    assert.deepEqual(ut.map((a) => [a.lag, a.start, a.slut, a.utfall, a.avslut]), fall.anfall);
  });
}

test('7-m och zon följer med anfallet', () => {
  const taggar = [[0, 'anfall_vi'], [15, 'sjumeter'], [25, 'mal', { zon: 'm6' }]]
    .map(([start, kod, f], i) => m.tomTagg({ id: `t${i}`, kod, start, ...f }));
  const [a] = m.harledAnfall(taggar, schema, 'video').anfall;
  assert.equal(a.sjumeter, true);
  assert.equal(a.zon, 'm6');
});

const session = () => m.nySession({ lage: 'efterhand', schema, nu: 0 });

test('avslut får laget från fasen, och följer med när fasen rättas', () => {
  const s = session();
  const fas = m.laggTill(s, schema, { kod: 'anfall_vi', start: 10 }, 1);
  const mal = m.laggTill(s, schema, { kod: 'mal', start: 20 }, 2);
  assert.equal(mal.lag, 'vi');
  m.andra(s, schema, fas.id, { kod: 'anfall_mot' }, 3);
  assert.equal(m.hitta(s, mal.id).lag, 'mot');
  assert.equal(m.fasVid(s.taggar, schema, 'video', 15).lag, 'mot');
  assert.equal(m.fasVid(s.taggar, schema, 'video', 25).lag, 'vi');
  assert.equal(m.fasVid(s.taggar, schema, 'video', 5), null);
});

test('ändringar loggas med före och efter, oförändrat loggas inte', () => {
  const s = session();
  const t = m.laggTill(s, schema, { kod: 'markering', start: 10 }, 1);
  m.andra(s, schema, t.id, { text: 'försvar för långt ut' }, 2);
  m.andra(s, schema, t.id, { text: 'försvar för långt ut' }, 3);
  assert.deepEqual(s.logg.map((l) => l.atgard), ['skapa', 'andra']);
  assert.equal(s.logg[1].fore.text, '');
  assert.equal(s.logg[1].efter.text, 'försvar för långt ut');
});

test('ångra går bakåt ett steg i taget', () => {
  const s = session();
  const a = m.laggTill(s, schema, { kod: 'anfall_vi', start: 10 }, 1);
  const b = m.laggTill(s, schema, { kod: 'mal', start: 20 }, 2);
  m.andra(s, schema, b.id, { zon: 'h6' }, 3);
  m.taBort(s, schema, a.id, 4);
  m.angra(s, schema, 5);
  assert.equal(m.hitta(s, a.id).borttagen, false);
  m.angra(s, schema, 6);
  assert.equal(m.hitta(s, b.id).zon, null);
  m.angra(s, schema, 7);
  assert.equal(m.hitta(s, b.id).borttagen, true);
  m.angra(s, schema, 8);
  assert.equal(m.aktiva(s).length, 0);
  assert.equal(m.angra(s, schema, 9), null);
});

test('ångra senaste tagg tar bort taggen även om zonen satts efteråt', () => {
  const s = session();
  m.laggTill(s, schema, { kod: 'anfall_vi', start: 10 }, 1);
  const b = m.laggTill(s, schema, { kod: 'raddning', start: 20 }, 2);
  m.andra(s, schema, b.id, { zon: '9m' }, 3);
  assert.equal(m.angraSenasteTagg(s, schema, 4).id, b.id);
  assert.equal(m.aktiva(s).length, 1);
  assert.equal(m.fasVid(s.taggar, schema, 'video', 30).lag, 'vi');
});

test('flyttad flaggad händelse blir rättad', () => {
  const s = session();
  s.taggar.push(m.tomTagg({ id: 'emp-1', kod: 'emp_mal', grupp: 'emp', kalla: 'emp', start: 100,
    kontroll: { flaggad: true, orsak: 'x', status: 'oklar' } }));
  m.andra(s, schema, 'emp-1', { start: 103 }, 1);
  assert.equal(m.hitta(s, 'emp-1').kontroll.status, 'rattad');
  assert.equal(m.hitta(s, 'emp-1').start_manuell, true);
});

test('kodschemat har unika tangenter utanför uppspelningens', () => {
  const tangenter = [...schema.koder, ...schema.zoner].map((x) => x.tangent);
  assert.equal(new Set(tangenter).size, tangenter.length);
  assert.ok(tangenter.every((t) => t && !UPPTAGNA_TANGENTER.includes(t)));
  const fel = lasJson('../../app/kodschema.json');
  fel.koder[0].tangent = 'n';
  assert.throws(() => tolkaSchema(fel), /upptagen/);
});

test('en ny kod i schemat fungerar utan kodändring', () => {
  const data = lasJson('../../app/kodschema.json');
  data.koder.push({ id: 'tackt', grupp: 'utfall', namn: 'Täckt', resultat: 'utanfor', byter_fas: true, zon: true, tangent: 'h' });
  const eget = tolkaSchema(data);
  const s = m.nySession({ lage: 'efterhand', schema: eget, nu: 0 });
  m.laggTill(s, eget, { kod: 'anfall_vi', start: 1 }, 1);
  m.laggTill(s, eget, { kod: 'tackt', start: 9 }, 2);
  assert.equal(m.harledAnfall(s.taggar, eget, 'video').anfall[0].resultat, 'utanfor');
});
