// Telefonens funktioner under match: tänd skärm och haptisk bekräftelse (kravspec F7).

/**
 * Håller skärmen tänd så länge vyn är öppen. Låset släpps av webbläsaren när appen göms,
 * så det tas om när den syns igen. andrad(true/false) anropas när läget ändras.
 */
export function hallSkarmenTand(andrad) {
  let las = null;
  let slut = false;
  let pagar = false;
  async function ta() {
    if (slut || pagar || (las && !las.released) || document.visibilityState !== 'visible') return;
    pagar = true;
    try {
      las = await navigator.wakeLock.request('screen');
      las.addEventListener('release', () => andrad(false));
      if (slut) await las.release();
      else andrad(true);
    } catch {
      andrad(false);
    } finally {
      pagar = false;
    }
  }
  if (!('wakeLock' in navigator)) {
    andrad(false);
    return { forsok: () => {}, slapp: () => {} };
  }
  document.addEventListener('visibilitychange', ta);
  ta();
  return {
    forsok: ta,
    slapp: () => {
      slut = true;
      document.removeEventListener('visibilitychange', ta);
      las?.release().catch(() => {});
    },
  };
}

let reglage = null;

/**
 * Kort vibration. iPhone saknar navigator.vibrate; där används att Safari (iOS 18) ger en
 * haptisk puls när en omkopplare slås om. Måste anropas direkt från ett tryck.
 */
export function vibrera(monster = 35) {
  if (navigator.vibrate) {
    navigator.vibrate(monster);
    return;
  }
  if (!reglage) {
    reglage = document.createElement('label');
    reglage.className = 'dold';
    reglage.setAttribute('aria-hidden', 'true');
    const ruta = document.createElement('input');
    ruta.type = 'checkbox';
    ruta.setAttribute('switch', '');
    reglage.append(ruta);
    // Klicket ska inte nå appens egna lyssnare.
    reglage.addEventListener('click', (e) => e.stopPropagation());
    document.body.append(reglage);
  }
  reglage.click();
}
