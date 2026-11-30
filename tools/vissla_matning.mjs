#!/usr/bin/env node
// Mäter visseldetekteringen mot ljudspåret i en videofil (kravspec kapitel 6).
//
//   node tools/vissla_matning.mjs VIDEO [--facit FIL.json] [--protokoll FIL.csv] [--ut FIL.json]
//
// Ljudet avkodas av ffmpeg och analyseras som i webbläsaren (AnalyserNode: fftSize 2048,
// Blackman-fönster, ingen utjämning). Flera trösklar provas i samma körning.
// --facit: handmärkta visslor i sekunder: {"segment": [[från, till]], "visslor": [[start, slut]],
//   "osakra": [[start, slut]]}. Detektioner på osäkra räknas varken som träff eller falsklarm.
// --protokoll: verktygets arbetsprotokoll; händelser som alltid blåses ger ett andra mått.
// Inget ljud sparas. Utdata innehåller bara tider och styrka.

import { spawn } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { skapaDetektor } from '../app/js/vissla.js';
import { skapaSpektrum } from './spektrum.mjs';

const SR = 48000;
const N = 2048;
const HOPP = 1024; // cirka 21 ms, som när appen läser av spektrumet
const TROSKLAR = [-7, -6, -5, -4, -3, -2]; // andel_db; övriga inställningar som i appen
const MARGINAL = 0.5; // s, när en detektion räknas som samma vissling som facit

function argument(argv) {
  const a = { video: null };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i].startsWith('--')) a[argv[i].slice(2)] = argv[(i += 1)];
    else a.video = argv[i];
  }
  if (!a.video) {
    console.error('Användning: node tools/vissla_matning.mjs VIDEO [--facit F.json] [--protokoll P.csv] [--ut D.json]');
    process.exit(2);
  }
  return a;
}

function analysera(video) {
  const detektorer = TROSKLAR.map((t) => skapaDetektor(SR, N, { andel_db: t }));
  const fynd = TROSKLAR.map(() => []);
  const spektrum = skapaSpektrum(N);
  return new Promise((ok, nej) => {
    const p = spawn('ffmpeg', ['-v', 'error', '-nostdin', '-i', video, '-vn', '-ac', '1', '-ar', String(SR), '-f', 'f32le', 'pipe:1']);
    let rest = Buffer.alloc(0);
    let ruta = 0;
    let fel = '';
    p.stderr.on('data', (d) => { fel += d; });
    p.stdout.on('data', (d) => {
      const allt = Buffer.concat([rest, d]);
      const prov = new Float32Array(allt.buffer, allt.byteOffset, Math.floor(allt.length / 4));
      let pos = 0;
      while (pos + N <= prov.length) {
        const s = spektrum(prov, pos);
        const tid = (ruta * HOPP) / SR;
        detektorer.forEach((d, i) => fynd[i].push(...d.ny(s, tid)));
        pos += HOPP;
        ruta += 1;
      }
      rest = Buffer.from(allt.subarray(pos * 4));
    });
    p.on('close', (kod) => {
      if (kod) { nej(new Error(`ffmpeg misslyckades: ${fel.trim().slice(-300)}`)); return; }
      const tid = (ruta * HOPP) / SR;
      detektorer.forEach((d, i) => fynd[i].push(...d.slut(tid)));
      ok({ langd: tid, fynd });
    });
  });
}

const overlappar = (d, [a, b], m = MARGINAL) => d.start_s <= b + m && d.slut_s >= a - m;

function motFacit(fynd, facit) {
  const iSegment = (t) => facit.segment.some(([a, b]) => t >= a && t <= b);
  const visslor = facit.visslor.filter(([a]) => iSegment(a));
  const egna = fynd.filter((d) => iSegment(d.start_s) && !(facit.osakra || []).some((o) => overlappar(d, o)));
  const hittade = visslor.filter((v) => egna.some((d) => overlappar(d, v))).length;
  const falska = egna.filter((d) => !visslor.some((v) => overlappar(d, v)));
  const minuter = facit.segment.reduce((s, [a, b]) => s + b - a, 0) / 60;
  return { visslor: visslor.length, hittade, detektioner: egna.length, falska: falska.length, minuter, falskaTider: falska.map((d) => d.start_s) };
}

function tid(text) {
  const m = /^(\d+):(\d\d):(\d\d(?:\.\d+)?)$/.exec(text || '');
  return m ? Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]) : null;
}

/** Händelser som alltid blåses: 7-m, utvisning, varning, time-out, och avkastet efter mål. */
function ankare(csv) {
  const [huvud, ...rader] = csv.replace(/^﻿/, '').trim().split(/\r?\n/).map((r) => r.split(';'));
  const kol = (namn) => huvud.indexOf(namn);
  const ut = [];
  for (const r of rader) {
    const t = tid(r[kol('videotid_klippt')]);
    const h = r[kol('handelse')];
    if (t === null) continue;
    if (['Tilldömd 7-m', 'Utvisning', 'Varning', 'Time-out'].includes(h)) ut.push({ typ: 'avblåsning', fonster: [t - 8, t + 4] });
    if (['Mål', '7-m mål'].includes(h)) ut.push({ typ: 'avkast efter mål', fonster: [t + 3, t + 45] });
  }
  return ut;
}

const procent = (a, b) => (b ? `${Math.round((100 * a) / b)} %` : '–');

const a = argument(process.argv.slice(2));
const { langd, fynd } = await analysera(a.video);
console.log(`Ljud: ${(langd / 60).toFixed(1)} min`);
const facit = a.facit ? JSON.parse(readFileSync(a.facit, 'utf8')) : null;
const ankaren = a.protokoll ? ankare(readFileSync(a.protokoll, 'utf8')) : [];
const rader = [];
TROSKLAR.forEach((troskel, i) => {
  const rad = { 'tröskel dB': troskel, 'larm/min': (fynd[i].length / (langd / 60)).toFixed(2) };
  if (facit) {
    const f = motFacit(fynd[i], facit);
    Object.assign(rad, {
      träffsäkerhet: `${procent(f.hittade, f.visslor)} (${f.hittade}/${f.visslor})`,
      precision: `${procent(f.detektioner - f.falska, f.detektioner)}`,
      'falsklarm/min': (f.falska / f.minuter).toFixed(2),
    });
  }
  for (const typ of ['avblåsning', 'avkast efter mål']) {
    const urval = ankaren.filter((x) => x.typ === typ);
    if (urval.length) {
      const med = urval.filter((x) => fynd[i].some((d) => overlappar(d, x.fonster, 0))).length;
      rad[typ] = `${procent(med, urval.length)} (${med}/${urval.length})`;
    }
  }
  rader.push(rad);
});
console.table(rader);
if (facit) console.log(`Facit: ${facit.visslor.length} visslor på ${motFacit([], facit).minuter.toFixed(1)} min`);
if (a.ut) {
  writeFileSync(a.ut, JSON.stringify({ trosklar: TROSKLAR, fynd }, null, 0));
  console.log(`Detektioner: ${a.ut}`);
}
