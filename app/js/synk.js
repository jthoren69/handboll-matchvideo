// Ger livetaggar (klockslag) en videotid, med appens mål mot protokollets mål. Ren logik.

import { oversattTid } from './import.js';

export const median = (x) => {
  if (!x.length) return null;
  const s = [...x].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

/** Parar ihop mål för en given förskjutning c (klockslag − videotid), närmaste först. */
function para(appMal, empMal, c, tolerans) {
  const kandidater = [];
  for (const a of appMal) {
    for (const e of empMal) {
      if (a.lag && e.lag && a.lag !== e.lag) continue;
      const avvikelse = a.t - c - e.t;
      if (Math.abs(avvikelse) <= tolerans) kandidater.push({ app: a, emp: e, avvikelse });
    }
  }
  kandidater.sort((x, y) => Math.abs(x.avvikelse) - Math.abs(y.avvikelse));
  const upptagna = new Set();
  return kandidater.filter((k) => {
    if (upptagna.has(k.app) || upptagna.has(k.emp)) return false;
    upptagna.add(k.app).add(k.emp);
    return true;
  });
}

/**
 * Hittar den förskjutning där flest appmål stämmer med ett protokollmål för samma lag.
 * appMal: [{t: klockslag i sekunder, lag}], empMal: [{t: videotid, lag}].
 */
export function uppskattaForskjutning(appMal, empMal, { tolerans = 5, minst = 3 } = {}) {
  let bast = null;
  for (const a of appMal) {
    for (const e of empMal) {
      if (a.lag && e.lag && a.lag !== e.lag) continue;
      const par = para(appMal, empMal, a.t - e.t, tolerans);
      const fel = par.reduce((s, p) => s + Math.abs(p.avvikelse), 0);
      if (!bast || par.length > bast.par.length || (par.length === bast.par.length && fel < bast.fel)) {
        bast = { c: a.t - e.t, par, fel };
      }
    }
  }
  if (!bast || bast.par.length < minst) return null;
  const c = median(bast.par.map((p) => p.app.t - p.emp.t));
  const par = para(appMal, empMal, c, tolerans);
  return { c, par, antal: par.length, medianavvikelse: median(par.map((p) => Math.abs(p.avvikelse))) };
}

/**
 * Sätter videotid på taggar med klockslag, per halvlek (den klippta filen saknar pausen, så
 * förskjutningen skiljer sig mellan halvlekarna). Manuella ankare går före målen.
 * Taggar som flyttats för hand rörs inte.
 */
export function synkaLivetaggar(session, schema, nu = Date.now()) {
  const videotyp = session.video?.typ || 'klippt';
  const lever = session.taggar.filter((t) => !t.borttagen);
  const emp = lever.filter((t) => t.kalla === 'emp' && t.start !== null);
  // Bara livetaggar. Taggar från efterhandsläget och verktyget har redan sin videotid.
  const medKlocka = lever.filter((t) => t.kalla !== 'emp' && t.klockslag && t.ursprung?.lage === 'live');
  const appMal = medKlocka.filter((t) => schema.kod(t.kod)?.resultat === 'mal')
    .map((t) => ({ id: t.id, t: Date.parse(t.klockslag) / 1000, lag: t.lag }));

  const halvlekar = [...new Set(emp.map((t) => t.emp.halvlek))].sort().map((nr) => {
    const delen = emp.filter((t) => t.emp.halvlek === nr);
    const tider = delen.map((t) => t.start);
    const mal = delen.filter((t) => ['mal', '7m_mal'].includes(t.emp.typ)).map((t) => ({ t: t.start, lag: t.lag }));
    const skattning = uppskattaForskjutning(appMal, mal);
    return {
      halvlek: nr, fran: Math.min(...tider), till: Math.max(...tider), mal: mal.length,
      c: skattning?.c ?? null, matchade: skattning?.antal ?? 0,
      medianavvikelse: skattning?.medianavvikelse ?? null, manuell: false,
    };
  });

  const ankare = (session.synk?.ankare || []).map((a) => ({
    t: Date.parse(a.klockslag) / 1000,
    video: oversattTid(a.video_s, a.videotyp || videotyp, videotyp, emp),
  })).filter((a) => Number.isFinite(a.t) && a.video !== null);

  const utanfor = (h, v) => Math.max(h.fran - v, v - h.till, 0);
  for (const a of ankare) { // senare ankare går före tidigare
    const h = [...halvlekar].sort((x, y) => utanfor(x, a.video) - utanfor(y, a.video))[0];
    if (h) Object.assign(h, { c: a.t - a.video, manuell: true });
  }
  const kanda = halvlekar.filter((h) => h.c !== null);

  let uppdaterade = 0;
  let osynkade = 0;
  for (const tagg of medKlocka) {
    if (tagg.start_manuell) continue;
    const t = Date.parse(tagg.klockslag) / 1000;
    let video = null;
    if (kanda.length) {
      const val = kanda.map((h) => ({ v: t - h.c, ute: utanfor(h, t - h.c), mitt: Math.abs(t - h.c - (h.fran + h.till) / 2) }))
        .sort((a, b) => a.ute - b.ute || a.mitt - b.mitt)[0];
      video = val.v;
    } else if (ankare.length) {
      const a = [...ankare].sort((x, y) => Math.abs(x.t - t) - Math.abs(y.t - t))[0];
      video = a.video + (t - a.t);
    }
    if (video === null) { osynkade += 1; continue; }
    video = Math.round(Math.max(video, 0) * 1000) / 1000;
    if (tagg.start !== video) { tagg.start = video; uppdaterade += 1; }
  }
  const rapport = { halvlekar, uppdaterade, osynkade };
  if (uppdaterade) {
    session.logg.push({
      nr: (session.logg.at(-1)?.nr || 0) + 1, tid: new Date(nu).toISOString(), atgard: 'synk',
      tagg: null, fore: null, efter: null, synk: rapport,
    });
    session.andrad = new Date(nu).toISOString();
  }
  return rapport;
}
