// Protokollimport, sammanslagning, export och synk. Alla uppgifter är påhittade.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CSV_KOLUMNER, tidtext, tillCsv, tillExport, tolkaExport } from '../../app/js/export.js';
import { empTaggar, oversattTid, slaIhop, tolkaCsv, tolkaProtokoll, videotypUrNamn } from '../../app/js/import.js';
import * as m from '../../app/js/modell.js';
import { synkaLivetaggar, uppskattaForskjutning } from '../../app/js/synk.js';
import { protokoll, schema } from './hjalp.mjs';

const session = (lage = 'efterhand') => m.nySession({ lage, schema, nu: 0 });
const medProtokoll = (videotyp = 'klippt') => {
  const s = session();
  s.video = { typ: videotyp };
  slaIhop(s, schema, empTaggar(tolkaProtokoll(protokoll()), { videotyp, viLag: 'AAA', nu: 0 }), { slag: 'protokoll' }, 1);
  return s;
};

test('CSV med citattecken och semikolon', () => {
  assert.deepEqual(tolkaCsv('a;b\r\n"x;y";"säger ""hej"""\r\n'), [['a', 'b'], ['x;y', 'säger "hej"']]);
});

test('protokollet tolkas: hemmalag, flaggor och tider', () => {
  const p = tolkaProtokoll(protokoll());
  assert.equal(p.hemma, 'AAA');
  assert.deepEqual(p.rader.filter((r) => r.flaggad).map((r) => r.handelse_id), [3, 5, 10]);
  assert.equal(p.rader[1].videotid_klippt, 90);
});

test('namn och fri protokolltext följer aldrig med', () => {
  const taggar = empTaggar(tolkaProtokoll(protokoll({ namn: true })), { videotyp: 'klippt', viLag: 'AAA', nu: 0 });
  const allt = JSON.stringify(taggar);
  assert.ok(!allt.includes('Testspelare'));
  assert.ok(!allt.includes('Hemlig'));
  assert.equal(taggar.find((t) => t.id === 'emp-3').kontroll.flaggad, true);
});

test('spelaraktiveringar visas bara när de är flaggade', () => {
  const s = medProtokoll();
  assert.equal(m.hitta(s, 'emp-1'), undefined);
  assert.equal(m.hitta(s, 'emp-10').start, null);
  assert.equal(m.hitta(s, 'emp-10').kontroll.status, 'oklar');
  assert.equal(m.hitta(s, 'emp-6').zon, '7m');
  assert.equal(m.hitta(s, 'emp-2').lag, 'vi');
});

test('fel fil avvisas', () => {
  assert.throws(() => tolkaProtokoll('a;b\n1;2\n'), /arbetsprotokoll/);
  assert.throws(() => tolkaExport('inte json'), /JSON/);
  assert.throws(() => tolkaExport('{"format":"annat"}'), /ingen taggexport/);
  assert.throws(() => tolkaExport({ format: 'handboll-taggar', schemaversion: 2 }), /stöds inte/);
});

test('ny inläsning skriver inte över rättelser', () => {
  const s = medProtokoll();
  m.andra(s, schema, 'emp-3', { start: 215 }, 2);
  m.taBort(s, schema, 'emp-5', 3);
  const antal = slaIhop(s, schema, empTaggar(tolkaProtokoll(protokoll()), { videotyp: 'klippt', viLag: 'AAA', nu: 9 }), {}, 10);
  assert.deepEqual([antal.nya, antal.uppdaterade], [0, 0]);
  assert.equal(m.hitta(s, 'emp-3').start, 215);
  assert.equal(m.hitta(s, 'emp-5').borttagen, true);
});

test('videotypen känns igen på filnamnet', () => {
  assert.deepEqual(['a_klippt.mp4', 'a_paket.mp4', 'a.mp4', 'a_klippt_gammal.mp4'].map(videotypUrNamn),
    ['klippt', 'klippt', 'original', 'original']);
});

test('tid översätts mellan klippt fil och original, per del', () => {
  const taggar = medProtokoll().taggar;
  assert.equal(oversattTid(100, 'klippt', 'original', taggar), 250);
  assert.equal(oversattTid(2300, 'klippt', 'original', taggar), 3050);
  assert.equal(oversattTid(3050, 'original', 'klippt', taggar), 2300);
  assert.equal(oversattTid(5, 'klippt', 'original', []), null);
});

test('export och inläsning ger samma session, okända fält tas bort', () => {
  const s = medProtokoll();
  m.laggTill(s, schema, { kod: 'markering', start: 12.5, text: '=1+1; "x"' }, 5);
  const data = tillExport(s, { appVersion: 'test', nu: 6 });
  assert.equal(data.tidsbas, 'video');
  data.taggar[0].spelare = 'Testspelare';
  if (data.taggar[0].emp) data.taggar[0].emp.namn = 'Testspelare';
  const igen = tolkaExport(JSON.stringify(data));
  assert.ok(!JSON.stringify(igen).includes('Testspelare'));
  assert.equal(igen.taggar.length, s.taggar.length);
  assert.deepEqual(m.sorterade(igen.taggar, 'video'), m.sorterade(s.taggar, 'video'));
  assert.equal(igen.logg.length, s.logg.length);
});

test('CSV-exporten har fasta kolumner, decimalkomma och ofarliga formler', () => {
  const s = session();
  m.laggTill(s, schema, { kod: 'markering', start: 3723.45, text: '=1+1; x' }, 5);
  const t = m.laggTill(s, schema, { kod: 'avblasning', start: 1 }, 6);
  m.taBort(s, schema, t.id, 7);
  const text = tillCsv(s, schema);
  assert.ok(text.startsWith('\uFEFF'));
  const [huvud, rad, ...resten] = tolkaCsv(text);
  assert.deepEqual(huvud, CSV_KOLUMNER);
  assert.equal(resten.length, 0);
  const v = Object.fromEntries(huvud.map((k, i) => [k, rad[i]]));
  assert.equal(v.start_s, '3723,450');
  assert.equal(v.tid, '1:02:03.5');
  assert.equal(v.text, "'=1+1; x");
  assert.equal(v.namn, 'Markera');
});

test('tidtext', () => {
  assert.equal(tidtext(59.96), '0:01:00.0');
  assert.equal(tidtext(3600, 0), '1:00:00');
  assert.equal(tidtext(null), '');
});

const iso = (s) => new Date(Date.UTC(2030, 0, 1) + s * 1000).toISOString();

test('förskjutningen hittas trots missade och felaktiga mål', () => {
  const emp = [100, 190, 400, 520].map((t) => ({ t, lag: 'vi' }));
  const app = [100 + 5001, 190 + 4999, 400 + 5000.5, 9999 + 5000].map((t) => ({ t, lag: 'vi' }));
  const r = uppskattaForskjutning(app, emp);
  assert.ok(Math.abs(r.c - 5000.5) < 1);
  assert.equal(r.antal, 3);
  assert.equal(uppskattaForskjutning(app.slice(0, 2), emp.slice(0, 2)), null);
});

/** Livetaggar: klockan går 7000 s före den klippta filen i halvlek 1 och 7300 s i halvlek 2. */
function liveMedMal(s) {
  const mal = [[90, 'vi', 7000], [210, 'mot', 7000], [450, 'vi', 7000], [2250, 'mot', 7300], [2370, 'vi', 7300], [2670, 'mot', 7300]];
  mal.forEach(([v, lag, c], i) => s.taggar.push(m.tomTagg({
    id: `l${i}`, kod: 'mal', grupp: 'utfall', lag, klockslag: iso(v + c + 1), ursprung: { lage: 'live' },
  })));
  s.taggar.push(m.tomTagg({ id: 'f', kod: 'tekniskt_fel', grupp: 'utfall', lag: 'vi', klockslag: iso(2300 + 7300),
    ursprung: { lage: 'live' } }));
}

test('livetaggar synkas per halvlek mot protokollets mål', () => {
  const s = medProtokoll();
  liveMedMal(s);
  const r = synkaLivetaggar(s, schema, 20);
  assert.deepEqual(r.halvlekar.map((h) => h.matchade), [3, 3]);
  assert.ok(Math.abs(m.hitta(s, 'l0').start - 90) < 0.01);
  assert.ok(Math.abs(m.hitta(s, 'f').start - 2299) < 0.01);
  assert.equal(r.osynkade, 0);
});

test('manuellt ankare går före målen, och flyttade taggar rörs inte', () => {
  const s = medProtokoll();
  liveMedMal(s);
  synkaLivetaggar(s, schema, 20);
  m.andra(s, schema, 'l1', { start: 215 }, 21);
  s.synk.ankare.push({ tagg: 'f', klockslag: m.hitta(s, 'f').klockslag, video_s: 2310, videotyp: 'klippt' });
  synkaLivetaggar(s, schema, 22);
  assert.equal(m.hitta(s, 'f').start, 2310);
  assert.equal(m.hitta(s, 'l1').start, 215);
});

test('taggar med egen videotid synkas inte om', () => {
  const s = medProtokoll();
  liveMedMal(s);
  s.taggar.push(m.tomTagg({ id: 'v', kod: 'markering', grupp: 'ovrigt', start: 55, klockslag: iso(9999),
    ursprung: { lage: 'efterhand' } }));
  synkaLivetaggar(s, schema, 20);
  assert.equal(m.hitta(s, 'v').start, 55);
});

test('utan protokoll synkas allt mot ankaret', () => {
  const s = session();
  liveMedMal(s);
  assert.equal(synkaLivetaggar(s, schema, 1).osynkade, 7);
  s.synk.ankare.push({ klockslag: m.hitta(s, 'l0').klockslag, video_s: 50 });
  synkaLivetaggar(s, schema, 2);
  assert.equal(m.hitta(s, 'l1').start, 170);
});
