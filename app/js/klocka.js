// Telefonklockans avvikelse mot serverns HTTP Date-huvud (kravspec F3).
// avvikelse_ms = referenstid − telefonens tid. Positivt värde: telefonen går efter.

const vanta = (ms) => new Promise((ok) => setTimeout(ok, ms));

/**
 * Varje svar säger att serverns tid låg i [S, S+1000) någon gång mellan frågan och svaret,
 * alltså att avvikelsen ligger i [S − efter, S + 1000 − fore]. Snittet av intervallen
 * snävar in värdet långt under huvudets upplösning på en sekund.
 * prov: [{fore, efter, server}] i millisekunder.
 */
export function beraknaAvvikelse(prov) {
  if (!prov.length) return null;
  let lag = -Infinity;
  let hog = Infinity;
  for (const p of prov) {
    lag = Math.max(lag, p.server - p.efter);
    hog = Math.min(hog, p.server + 1000 - p.fore);
  }
  if (lag <= hog) {
    return { avvikelse_ms: Math.round((lag + hog) / 2), osakerhet_ms: Math.ceil((hog - lag) / 2), antal: prov.length };
  }
  // Motsägande svar (klockan ställdes om, eller ett mellanlager svarade): ta mittvärdet.
  const mitt = prov.map((p) => ({ v: p.server + 500 - (p.fore + p.efter) / 2, u: 500 + (p.efter - p.fore) / 2 }))
    .sort((a, b) => a.v - b.v)[Math.floor(prov.length / 2)];
  return { avvikelse_ms: Math.round(mitt.v), osakerhet_ms: Math.ceil(Math.max(mitt.u, lag - hog)), antal: prov.length };
}

/**
 * Mäter mot appens egen server. GitHub Pages sätter Date till aktuell tid även för svar ur
 * mellanlagret (kontrollerat 2026-11-30), så Age-huvudet läggs inte till. Ger null utan nät.
 */
export async function matKlockan({ hamta = fetch, antal = 9, paus = 130, nu = () => Date.now() } = {}) {
  const prov = [];
  for (let i = 0; i < antal; i += 1) {
    try {
      const fore = nu();
      const svar = await hamta(`./kodschema.json?tid=${fore}`, { method: 'HEAD', cache: 'no-store', signal: AbortSignal.timeout(4000) });
      const efter = nu();
      const server = Date.parse(svar.headers.get('date'));
      if (Number.isFinite(server)) prov.push({ fore, efter, server });
    } catch {
      if (!prov.length) return null;
      break;
    }
    // Ojämna mellanrum gör att svaren träffar olika ställen i serverns sekund.
    if (i < antal - 1) await vanta(paus);
  }
  const resultat = beraknaAvvikelse(prov);
  return resultat && { ...resultat, kalla: 'http-date', matt: new Date(nu()).toISOString() };
}
