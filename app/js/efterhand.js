// Efterhandsläget (kravspec 5.1): tagga, rätta och gå igenom händelser mot en lokal video.

import { dialog, el, fyll, lamnaUt, meddela, val, valjFil } from './dom.js';
import { filnamn, tidtext, tillCsv, tillExport, tolkaExport } from './export.js';
import { empTaggar, oversattTid, slaIhop, tolkaProtokoll, videotypUrNamn } from './import.js';
import * as modell from './modell.js';
import { synkaLivetaggar } from './synk.js';
import { T } from './texter.js';
import { skapaTidslinje, taggfarg, taggnamn } from './tidslinje.js';

const HASTIGHETER = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2];
const FORSPOLNING = 3; // sekunder före en händelse när man hoppar dit
const FORSPOLNING_KONTROLL = 5;
const lagnamn = (lag) => ({ vi: T.vi, mot: T.mot }[lag] || T.inget);
const rund = (t) => Math.round(t * 1000) / 1000;

export function tolkaTid(text) {
  const s = text.trim().replace(',', '.');
  if (/^\d+(\.\d+)?$/.test(s)) return Number(s);
  const m = /^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$/.exec(s);
  return m ? Number(m[1] || 0) * 3600 + Number(m[2]) * 60 + Number(m[3]) : null;
}

export function visaEfterhand(rot, { session, schema, spara, tillbaka, appVersion }) {
  let vald = null;
  let filter = 'alla';
  let videoAdress = null;
  let anfall = [];
  let flaggfokus = null;
  const rensa = [];

  // ---------- element ----------
  const video = el('video', { id: 'video', playsinline: true, preload: 'metadata' });
  const fasruta = el('div', { class: 'fasruta', id: 'fasruta' });
  const stallning = el('div', { class: 'stallning' });
  const oppnaKnapp = el('button', { class: 'primar stor', id: 'oppna-stor', text: T.oppnaVideo, onclick: oppnaVideo });
  const tomvideo = el('div', { class: 'tomvideo' }, el('p', { text: T.ingenVideo }), oppnaKnapp);
  const sparstatus = el('span', { class: 'sparstatus', id: 'sparstatus' });
  const videotypVal = val([['klippt', T.klippt], ['original', T.original]], session.video?.typ || 'klippt', {
    id: 'videotyp', onchange: (e) => bytVideotyp(e.target.value),
  });
  const tidvisning = el('span', { class: 'tid', id: 'tidvisning', text: '0:00:00.0' });
  const spelaKnapp = el('button', { id: 'spela', title: T.spela, text: '▶', onclick: spelaPaus });
  const hastighetVal = val(HASTIGHETER.map((h) => [String(h), `${String(h).replace('.', ',')}×`]), '1', {
    id: 'hastighet', title: T.hastighet, onchange: (e) => sattHastighet(Number(e.target.value)),
  });
  const transport = el('div', { class: 'transport' },
    el('button', { title: T.bakat, text: '−5 s', onclick: () => hoppa(-5) }),
    el('button', { title: T.bildBak, text: '◀|', onclick: () => bildsteg(-1) }),
    spelaKnapp,
    el('button', { title: T.bildFram, text: '|▶', onclick: () => bildsteg(1) }),
    el('button', { title: T.framat, text: '+5 s', onclick: () => hoppa(5) }),
    hastighetVal, tidvisning);
  const tidslinje = skapaTidslinje({ schema, onValj: (id) => valj(id, { hopp: true }), onSok: (t) => sok(t) });
  const granska = el('div', { class: 'granska', id: 'granska' });
  const kodpanel = el('div', { class: 'kodpanel' });
  const zonpanel = el('div', { class: 'zonrad', id: 'zonrad' });
  const redigera = el('section', { class: 'redigera', id: 'redigera' });
  const listruta = el('div', { class: 'tagglista', id: 'tagglista' });
  const filterVal = val(Object.entries(T.filter), filter, {
    id: 'filter', onchange: (e) => { filter = e.target.value; ritaLista(); e.target.blur(); },
  });
  const synkinfo = el('p', { class: 'synkinfo', id: 'synkinfo' });

  for (const grupp of schema.grupper) {
    kodpanel.append(el('div', { class: `kodgrupp ${grupp.id}` }, schema.iGrupp(grupp.id).map((k) => el('button', {
      type: 'button', class: 'kodknapp', 'data-kod': k.id, style: `--farg:${k.farg}`,
      onmousedown: (e) => e.preventDefault(), onclick: () => tryck(k.id),
    }, el('span', { text: k.namn }), k.tangent && el('kbd', { text: k.tangent.toUpperCase() })))));
  }
  zonpanel.append(...schema.zoner.map((z) => el('button', {
    type: 'button', class: 'zonknapp', 'data-zon': z.id,
    onmousedown: (e) => e.preventDefault(), onclick: () => zon(z.id),
  }, el('span', { text: z.namn }), z.tangent && el('kbd', { text: z.tangent }))));

  const rubrik = `${session.match.datum} ${session.match.motstandare}`.trim();
  rot.replaceChildren(
    el('header', { class: 'topp' },
      el('button', { text: T.tillbaka, onclick: tillbaka }),
      el('h1', { text: rubrik }),
      sparstatus,
      el('div', { class: 'knapprad' },
        el('button', { id: 'oppna-video', text: T.oppnaVideo, onclick: oppnaVideo }),
        el('label', { class: 'inline' }, `${T.videotyp} `, videotypVal),
        el('button', { id: 'las-protokoll', text: T.lasProtokoll, onclick: lasProtokoll }),
        el('button', { id: 'las-taggar', text: T.lasTaggar, onclick: lasTaggar }),
        el('button', { id: 'export-json', class: 'primar', text: T.exportJson, onclick: () => exportera('json') }),
        el('button', { id: 'export-csv', text: T.exportCsv, onclick: () => exportera('csv') }),
        el('button', { id: 'hjalp', title: T.hjalpRubrik, text: '?', onclick: visaHjalp }))),
    el('main', { class: 'efterhand' },
      el('div', { class: 'vanster' },
        el('div', { class: 'videoruta' }, video, tomvideo, fasruta, stallning),
        transport, tidslinje.element, granska, synkinfo),
      el('div', { class: 'hoger' },
        kodpanel, zonpanel, redigera,
        el('section', { class: 'listsektion' },
          el('div', { class: 'listrubrik' }, el('h2', { text: T.taggar }),
            el('button', { id: 'angra', text: T.angra, onclick: angra }), filterVal),
          listruta))));

  // ---------- lagring ----------
  let sparnr = 0;
  async function sparaNu() {
    const nr = ++sparnr;
    sparstatus.textContent = T.sparar;
    sparstatus.classList.remove('fel');
    try {
      await spara(session);
      if (nr === sparnr) sparstatus.textContent = T.sparat;
    } catch (fel) {
      sparstatus.textContent = T.sparfel;
      sparstatus.classList.add('fel');
      meddela(`${T.sparfel}: ${fel.message || fel}`, true);
    }
  }
  const andrat = () => { sparaNu(); rita(); };

  // ---------- video ----------
  const harVideo = () => Boolean(videoAdress) && video.readyState >= 1;

  async function oppnaVideo() {
    const fil = await valjFil('video/mp4,video/*', 'videofil');
    if (!fil) return;
    if (videoAdress) URL.revokeObjectURL(videoAdress);
    videoAdress = URL.createObjectURL(fil);
    video.dataset.filnamn = fil.name;
    video.dataset.storlek = String(fil.size);
    video.src = videoAdress;
    tomvideo.hidden = true;
  }

  video.addEventListener('loadedmetadata', () => {
    const filnamnet = video.dataset.filnamn;
    const storlek = Number(video.dataset.storlek);
    const forut = session.video;
    if (forut?.storlek && forut.storlek !== storlek) meddela(T.annanVideo, true);
    const typ = forut?.filnamn === filnamnet && forut.typ ? forut.typ : videotypUrNamn(filnamnet);
    if (forut && forut.typ && forut.typ !== typ) oversattAlla(forut.typ, typ);
    session.video = { ...forut, filnamn: filnamnet, storlek, langd_s: rund(video.duration), typ };
    videotypVal.value = typ;
    const sist = Number(sessionStorage.getItem(`lage:${session.id}`));
    if (sist > 0 && sist < video.duration) video.currentTime = sist;
    andrat();
  });
  video.addEventListener('error', () => { if (videoAdress) { meddela(T.videofel, true); tomvideo.hidden = false; } });
  video.addEventListener('click', spelaPaus);
  for (const h of ['play', 'pause']) video.addEventListener(h, () => { spelaKnapp.textContent = video.paused ? '▶' : '⏸'; });

  function spelaPaus() {
    if (!harVideo()) return;
    if (video.paused) video.play().catch(() => {});
    else video.pause();
  }
  function sok(t) {
    if (!harVideo()) return;
    video.currentTime = Math.min(Math.max(t, 0), video.duration);
    visaTid();
  }
  const hoppa = (s) => sok(video.currentTime + s);
  function bildsteg(riktning) {
    if (!harVideo()) return;
    video.pause();
    hoppa(riktning / (session.video?.bildfrekvens || 30));
  }
  function sattHastighet(h) {
    video.playbackRate = h;
    video.defaultPlaybackRate = h;
    hastighetVal.value = String(h);
    hastighetVal.blur();
  }
  function stegaHastighet(riktning) {
    const i = HASTIGHETER.indexOf(video.playbackRate);
    sattHastighet(HASTIGHETER[Math.min(Math.max((i < 0 ? 3 : i) + riktning, 0), HASTIGHETER.length - 1)]);
  }

  // Bildfrekvensen mäts under uppspelning, för stegning bild för bild.
  if ('requestVideoFrameCallback' in HTMLVideoElement.prototype) {
    const steg = [];
    let forra = null;
    const matning = (_, bild) => {
      if (forra !== null && !video.paused && video.playbackRate === 1) {
        const d = bild.mediaTime - forra;
        if (d > 0.005 && d < 0.2) steg.push(d);
        if (steg.length === 60 && session.video) {
          const m = [...steg].sort((a, b) => a - b)[30];
          session.video.bildfrekvens = Math.round(100 / m) / 100;
        }
      }
      forra = bild.mediaTime;
      video.requestVideoFrameCallback(matning);
    };
    video.requestVideoFrameCallback(matning);
  }

  function visaTid() {
    const t = video.currentTime || 0;
    tidvisning.textContent = `${tidtext(t)} / ${tidtext(session.video?.langd_s || video.duration || 0, 0)}`;
    tidslinje.flytta(t);
    const a = [...anfall].reverse().find((x) => (x.start ?? Infinity) <= t && (x.slut === null || t < x.slut));
    fasruta.className = `fasruta ${a?.lag || 'stopp'}`;
    fasruta.textContent = a ? `${schema.kod(`anfall_${a.lag}`)?.namn || lagnamn(a.lag)} · ${tidtext(t - a.start, 0).slice(2)}` : '';
    const h = [...session.taggar].filter((x) => x.kalla === 'emp' && !x.borttagen && x.start !== null && x.start <= t)
      .sort((x, y) => x.start - y.start).at(-1);
    stallning.textContent = h ? `H${h.emp.halvlek} ${h.emp.stallning}` : '';
  }
  let bildruta = requestAnimationFrame(function varv() {
    if (!video.paused) {
      visaTid();
      sessionStorage.setItem(`lage:${session.id}`, String(video.currentTime));
    }
    bildruta = requestAnimationFrame(varv);
  });
  rensa.push(() => cancelAnimationFrame(bildruta));
  video.addEventListener('seeked', () => { visaTid(); sessionStorage.setItem(`lage:${session.id}`, String(video.currentTime)); });
  video.addEventListener('timeupdate', visaTid);

  // ---------- taggning ----------
  function tryck(kodId) {
    if (!harVideo()) { meddela(T.forstVideo); return; }
    const kod = schema.kod(kodId);
    const tagg = modell.laggTill(session, schema, { kod: kodId, start: rund(video.currentTime) });
    vald = tagg.id;
    andrat();
    if (kod.text) skrivText();
  }

  /** Zonen går till vald tagg, annars till det senast skapade avslutet. */
  function zonmal() {
    const harZon = (t) => t && !t.borttagen && schema.kod(t.kod)?.zon;
    const v = modell.hitta(session, vald);
    if (harZon(v)) return v;
    return v ? null : [...session.taggar].reverse().find(harZon);
  }
  function zon(zonId) {
    const t = zonmal();
    if (!t) return;
    modell.andra(session, schema, t.id, { zon: t.zon === zonId ? null : zonId });
    vald = t.id;
    andrat();
  }

  function andraVald(andringar) {
    if (!vald) return;
    modell.andra(session, schema, vald, andringar);
    andrat();
  }

  function taBort() {
    if (!vald) return;
    modell.taBort(session, schema, vald);
    vald = null;
    andrat();
  }

  function angra() {
    const t = modell.angra(session, schema);
    if (!t) { meddela(T.angratInget); return; }
    vald = t.borttagen ? null : t.id;
    andrat();
  }

  function sattTill(falt) {
    if (!harVideo() || !vald) return;
    andraVald({ [falt]: rund(video.currentTime) });
  }

  function skrivText() {
    const f = redigera.querySelector('#tagg-text');
    if (!f) return;
    const spelade = !video.paused;
    video.pause();
    f.focus();
    f.addEventListener('blur', () => { if (spelade) video.play().catch(() => {}); }, { once: true });
  }

  function valj(id, { hopp = false, fore = FORSPOLNING } = {}) {
    vald = id;
    const t = modell.hitta(session, id);
    if (hopp && t && t.start !== null) sok(t.start - fore);
    rita();
  }

  // ---------- flaggade händelser (E6) ----------
  const flaggade = () => modell.sorterade(session.taggar.filter((t) => t.kontroll?.flaggad), 'video');
  const oklara = () => flaggade().filter((t) => t.kontroll.status === 'oklar');

  function gaTill(riktning, baraOklara) {
    const alla = flaggade();
    if (!alla.length) { meddela(T.ingaFlaggade); return; }
    const nu = alla.findIndex((t) => t.id === flaggfokus);
    for (let steg = 1; steg <= alla.length; steg += 1) {
      const utgang = nu < 0 ? (riktning > 0 ? -1 : 0) : nu;
      const t = alla[(((utgang + riktning * steg) % alla.length) + alla.length) % alla.length];
      if (!baraOklara || t.kontroll.status === 'oklar') {
        flaggfokus = t.id;
        valj(t.id, { hopp: true, fore: FORSPOLNING_KONTROLL });
        if (harVideo()) video.play().catch(() => {});
        return;
      }
    }
    meddela(T.allaKontrollerade);
  }

  function kontrollerad() {
    const t = modell.hitta(session, vald);
    if (!t?.kontroll?.flaggad) return;
    flaggfokus = t.id;
    if (t.kontroll.status === 'oklar') andraVald({ kontroll: { ...t.kontroll, status: 'kontrollerad' } });
    if (oklara().length) gaTill(1, true);
    else { video.pause(); meddela(T.allaKontrollerade); }
  }

  // ---------- import och export ----------
  function oversattAlla(fran, till) {
    const emp = session.taggar.filter((t) => t.kalla === 'emp');
    let missade = 0;
    for (const t of session.taggar) {
      if (t.start === null) continue;
      const eget = t.kalla === 'emp' && !t.start_manuell
        ? t.emp[till === 'original' ? 'videotid_original' : 'videotid_klippt'] : undefined;
      const ny = eget ?? oversattTid(t.start, fran, till, emp);
      if (ny === null) { missade += 1; continue; }
      if (t.slut !== null) t.slut = rund(oversattTid(t.slut, fran, till, emp) ?? t.slut);
      t.start = rund(ny);
    }
    if (missade) meddela(T.utanTid(missade), true);
  }

  function bytVideotyp(typ) {
    videotypVal.blur();
    const fran = session.video?.typ || 'klippt';
    if (typ === fran) return;
    session.video = { ...session.video, typ };
    oversattAlla(fran, typ);
    andrat();
  }

  async function lasProtokoll() {
    const fil = await valjFil('.csv,text/csv', 'protokollfil');
    if (!fil) return;
    try {
      const p = tolkaProtokoll(await fil.text());
      if (!p.lag.length) throw new Error('Protokollet saknar lag');
      const forslag = p.hemma
        ? (session.match.vi === 'hemma' ? p.hemma : p.lag.find((l) => l !== p.hemma))
        : p.lag[0];
      const lagVal = val(p.lag.map((l) => [l, l === p.hemma ? `${l} (${T.hemma.toLowerCase()})` : l]), forslag, { id: 'vi-lag' });
      const typVal = val([['klippt', T.klippt], ['original', T.original]], session.video?.typ || 'klippt', { id: 'protokoll-videotyp' });
      const ok = await dialog(T.protokollRubrik, el('div', { class: 'falt' },
        el('label', {}, T.viLag, lagVal), el('label', {}, T.videotyp, typVal)), { ok: T.lasIn });
      if (!ok) return;
      if (p.hemma) session.match.vi = lagVal.value === p.hemma ? 'hemma' : 'borta';
      if (typVal.value !== (session.video?.typ || 'klippt')) bytVideotyp(typVal.value);
      session.video = { ...session.video, typ: typVal.value };
      videotypVal.value = typVal.value;
      const nya = empTaggar(p, { videotyp: typVal.value, viLag: lagVal.value });
      const antal = slaIhop(session, schema, nya, { slag: 'protokoll', fil: fil.name });
      efterImport(antal);
    } catch (fel) {
      meddela(fel.message, true);
    }
  }

  async function lasTaggar() {
    const fil = await valjFil('.json,application/json', 'taggfil');
    if (!fil) return;
    try {
      const annan = tolkaExport(await fil.text());
      const typ = session.video?.typ || annan.video?.typ || 'klippt';
      const annanTyp = annan.video?.typ || typ;
      const par = [...session.taggar, ...annan.taggar].filter((t) => t.kalla === 'emp');
      const nya = annan.taggar.map((t) => {
        const ny = { ...t, ursprung: t.ursprung || { session: annan.id, lage: annan.lage } };
        if (annan.lage === 'live') {
          if (!ny.start_manuell) ny.start = null; // sätts av synken
        } else if (annanTyp !== typ && ny.start !== null) {
          ny.start = oversattTid(ny.start, annanTyp, typ, par);
          ny.slut = ny.slut === null ? null : oversattTid(ny.slut, annanTyp, typ, par);
        }
        // En redan synkad videotid skrivs inte över av en oändrad rad.
        const gammal = modell.hitta(session, ny.id);
        if (gammal && ny.start === null) ny.start = gammal.start;
        return ny;
      });
      const antal = slaIhop(session, schema, nya, { slag: 'taggar', session: annan.id, lage: annan.lage });
      for (const s of annan.segment) if (!session.segment.some((x) => x.id === s.id)) session.segment.push(s);
      session.klocka ??= annan.klocka;
      efterImport(antal);
    } catch (fel) {
      meddela(fel.message, true);
    }
  }

  function efterImport(antal) {
    const rapport = session.taggar.some((t) => t.klockslag && t.ursprung?.lage === 'live') ? synkaLivetaggar(session, schema) : null;
    if (rapport) synkinfo.textContent = T.synkrapport(rapport);
    meddela(T.inlast(antal));
    andrat();
  }

  function synkaHar() {
    const t = modell.hitta(session, vald);
    if (!harVideo() || !t?.klockslag) return;
    t.start_manuell = false;
    session.synk.ankare.push({
      tagg: t.id, klockslag: t.klockslag, video_s: rund(video.currentTime), videotyp: session.video?.typ || 'klippt',
    });
    synkinfo.textContent = T.synkrapport(synkaLivetaggar(session, schema));
    andrat();
  }

  async function exportera(format) {
    const innehall = format === 'json'
      ? JSON.stringify(tillExport(session, { appVersion }), null, 1)
      : tillCsv(session, schema);
    await lamnaUt(filnamn(session, format), innehall, format === 'json' ? 'application/json' : 'text/csv');
  }

  function visaHjalp() {
    dialog(T.hjalpRubrik, el('dl', { class: 'hjalp' }, T.hjalp.map(([k, v]) => [el('dt', {}, el('kbd', { text: k })), el('dd', { text: v })])),
      { ok: 'OK', avbryt: 'Stäng' });
  }

  // ---------- ritning ----------
  function rita() {
    anfall = modell.harledAnfall(session.taggar, schema, 'video').anfall;
    const lever = modell.sorterade(session.taggar, 'video');
    tidslinje.uppdatera({ taggar: lever, anfall, langd: session.video?.langd_s, vald });
    ritaRedigera();
    ritaGranska();
    ritaLista();
    const z = zonmal();
    for (const b of zonpanel.children) {
      b.disabled = !z;
      b.classList.toggle('vald', Boolean(z) && z.zon === b.dataset.zon);
    }
    visaTid();
  }

  function ritaGranska() {
    const alla = flaggade();
    granska.hidden = !alla.length;
    const kvar = oklara().filter((t) => !t.borttagen).length;
    const t = modell.hitta(session, vald);
    const aktiv = t?.kontroll?.flaggad ? t : null;
    granska.replaceChildren(
      el('strong', { id: 'kvar', text: `${T.attKontrollera}: ${kvar} av ${alla.filter((x) => !x.borttagen).length}` }),
      el('button', { id: 'foregaende', text: T.foregaende, onclick: () => gaTill(-1, false) }),
      el('button', { id: 'nasta', class: 'primar', text: T.nasta, onclick: () => gaTill(1, true) }),
      el('button', { id: 'kontrollerad', text: T.kontrollerad, disabled: !aktiv, onclick: kontrollerad }),
      el('span', { class: 'orsak', text: aktiv ? `${taggnamn(aktiv, schema)}: ${aktiv.kontroll.orsak} (${T.statusar[aktiv.kontroll.status]})` : '' }));
  }

  function ritaRedigera() {
    const t = modell.hitta(session, vald);
    if (!t || t.borttagen) {
      redigera.replaceChildren(el('p', { class: 'tom', text: T.ingenVald }));
      return;
    }
    const emp = t.kalla === 'emp';
    const kod = schema.kod(t.kod);
    const tidfalt = (falt, etikett, nuText) => el('div', { class: 'tidrad' },
      el('label', {}, etikett, el('input', {
        id: `tagg-${falt}`, value: t[falt] === null ? '' : tidtext(t[falt]), inputmode: 'decimal',
        onchange: (e) => {
          const v = e.target.value.trim() === '' && falt === 'slut' ? null : tolkaTid(e.target.value);
          if (v === null && falt === 'start') { meddela(T.ogiltigTid, true); rita(); return; }
          andraVald({ [falt]: v });
        },
      })),
      el('button', { type: 'button', text: nuText, onclick: () => sattTill(falt) }),
      falt === 'slut' && t.slut !== null && el('button', { type: 'button', text: T.rensa, onclick: () => andraVald({ slut: null }) }));

    fyll(redigera,
      el('h2', { style: `--farg:${taggfarg(t, schema)}`, text: taggnamn(t, schema) }),
      emp && el('p', { class: 'meta', text: `H${t.emp.halvlek} ${t.emp.matchtid} · ${t.emp.stallning} · ${lagnamn(t.lag)}` }),
      t.kontroll?.flaggad && el('p', { class: 'meta flagga', text: `${t.kontroll.orsak} (${T.statusar[t.kontroll.status]})` }),
      !emp && el('div', { class: 'falt' },
        el('label', {}, T.kod, val(schema.koder.map((k) => [k.id, k.namn]), t.kod, {
          id: 'tagg-kod', onchange: (e) => andraVald({ kod: e.target.value }),
        })),
        el('label', {}, T.lag, val([['', T.inget], ['vi', T.vi], ['mot', T.mot]], t.lag || '', {
          id: 'tagg-lag', disabled: kod?.grupp === 'fas',
          onchange: (e) => andraVald({ lag: e.target.value || null, lag_manuell: Boolean(e.target.value) }),
        })),
        kod?.zon && el('label', {}, T.zon, val([['', T.inget], ...schema.zoner.map((z) => [z.id, z.namn])], t.zon || '', {
          id: 'tagg-zon', onchange: (e) => andraVald({ zon: e.target.value || null }),
        }))),
      tidfalt('start', T.start, T.nuStart),
      tidfalt('slut', T.slut, T.nuSlut),
      el('label', { class: 'textfalt' }, T.text, el('input', {
        id: 'tagg-text', value: t.text, placeholder: T.exempelText, maxlength: 2000, autocomplete: 'off',
        onchange: (e) => andraVald({ text: e.target.value.trim() }),
      })),
      el('div', { class: 'knapprad' },
        t.start !== null && el('button', { type: 'button', text: T.hoppa, onclick: () => valj(t.id, { hopp: true }) }),
        t.klockslag && t.ursprung?.lage === 'live' && el('button', { type: 'button', id: 'synka-har', title: T.synkaHarHjalp, text: T.synkaHar, onclick: synkaHar }),
        el('button', { type: 'button', id: 'ta-bort', class: 'fara', text: T.taBort, onclick: taBort })));
  }

  function ritaLista() {
    const urval = {
      alla: () => true,
      app: (t) => t.kalla !== 'emp',
      emp: (t) => t.kalla === 'emp',
      flaggade: (t) => t.kontroll?.flaggad,
      markeringar: (t) => t.kod === 'markering' || t.text,
    }[filter];
    const taggar = modell.sorterade(session.taggar, 'video').filter(urval);
    const utan = session.taggar.filter((t) => !t.borttagen && t.start === null).length;
    const rader = taggar.map((t) => el('li', {}, el('button', {
      type: 'button', 'data-id': t.id, class: `rad${t.id === vald ? ' vald' : ''}${t.kalla === 'emp' ? ' emp' : ''}`,
      style: `--farg:${taggfarg(t, schema)}`, onclick: () => valj(t.id, { hopp: true }),
    },
      el('span', { class: 'tid', text: t.start === null ? T.ejSynkad : tidtext(t.start) }),
      el('span', { class: 'namn', text: taggnamn(t, schema) }),
      el('span', { class: 'lag', text: t.lag ? lagnamn(t.lag) : '' }),
      el('span', { class: 'zon', text: t.zon ? schema.zon(t.zon)?.namn || t.zon : '' }),
      t.kontroll?.flaggad && el('span', { class: `flagg ${t.kontroll.status}`, text: t.kontroll.status === 'oklar' ? '⚑' : '✓', title: t.kontroll.orsak }),
      t.text && el('span', { class: 'anteckning', text: t.text }))));
    const rull = listruta.scrollTop;
    listruta.replaceChildren(
      utan ? el('p', { class: 'meta flagga', text: T.utanTid(utan) }) : '',
      rader.length ? el('ul', {}, rader) : el('p', { class: 'tom', text: T.ingaTaggar }));
    listruta.scrollTop = rull;
    const aktiv = listruta.querySelector('.rad.vald');
    if (aktiv) {
      const r = aktiv.getBoundingClientRect();
      const l = listruta.getBoundingClientRect();
      if (r.top < l.top || r.bottom > l.bottom) listruta.scrollTop += r.top - l.top - l.height / 2;
    }
  }

  // ---------- kortkommandon (E5) ----------
  function tangent(e) {
    if (document.querySelector('dialog[open]')) return;
    const i = e.target;
    if (i.matches?.('input, textarea, select')) {
      if (e.key === 'Escape' || (e.key === 'Enter' && i.matches('input'))) { e.preventDefault(); i.blur(); }
      return;
    }
    if (e.altKey || e.metaKey) return;
    const k = e.key.toLowerCase();
    if (e.ctrlKey) {
      if (k === 'z') { e.preventDefault(); angra(); }
      return;
    }
    const upprepbara = {
      arrowleft: () => hoppa(e.shiftKey ? -1 : -5),
      arrowright: () => hoppa(e.shiftKey ? 1 : 5),
      ',': () => bildsteg(-1),
      '.': () => bildsteg(1),
    };
    const kommandon = {
      ' ': spelaPaus,
      '+': () => stegaHastighet(1),
      '-': () => stegaHastighet(-1),
      0: () => sattHastighet(1),
      n: () => gaTill(1, true),
      p: () => gaTill(-1, false),
      enter: kontrollerad,
      i: () => sattTill('start'),
      o: () => sattTill('slut'),
      t: skrivText,
      u: angra,
      delete: taBort,
      backspace: taBort,
      escape: () => { vald = null; rita(); },
      '?': visaHjalp,
    };
    const traff = schema.medTangent(k);
    const gor = upprepbara[k] || kommandon[k] || (traff?.kod && (() => tryck(traff.kod.id))) || (traff?.zon && (() => zon(traff.zon.id)));
    if (!gor) return;
    // Enter på en fokuserad knapp ska trycka på knappen.
    if (k === 'enter' && i.matches?.('button')) return;
    e.preventDefault();
    if (e.repeat && !upprepbara[k]) return;
    gor();
  }
  const slapp = (e) => { if (e.key === ' ' && !e.target.matches?.('input, textarea, select')) e.preventDefault(); };
  // Musklick ska inte lämna fokus kvar på knappar, så att mellanslag och Enter styr videon.
  const efterKlick = (e) => { if (e.detail > 0) e.target.closest?.('button')?.blur(); };
  document.addEventListener('keydown', tangent);
  document.addEventListener('keyup', slapp);
  rot.addEventListener('click', efterKlick);
  rensa.push(() => {
    document.removeEventListener('keydown', tangent);
    document.removeEventListener('keyup', slapp);
    rot.removeEventListener('click', efterKlick);
    video.pause();
    if (videoAdress) URL.revokeObjectURL(videoAdress);
    videoAdress = null;
  });

  sparstatus.textContent = T.sparat;
  rita();
  return () => rensa.forEach((f) => f());
}
