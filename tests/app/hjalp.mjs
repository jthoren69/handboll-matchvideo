// Gemensamt för apptesterna. Alla uppgifter är påhittade.
import { readFileSync } from 'node:fs';
import { tolkaSchema } from '../../app/js/schema.js';

export const lasJson = (sokvag) => JSON.parse(readFileSync(new URL(sokvag, import.meta.url), 'utf8'));
export const schema = tolkaSchema(lasJson('../../app/kodschema.json'));

const HUVUD = 'handelse_id;halvlek;matchtid;klockslag;lag;handelse;trojnummer;stallning;videotid_original;videotid_klippt;justerad;kommentar';

/** Ett påhittat arbetsprotokoll. Halvlek 2 ligger 600 s tidigare i den klippta filen än halvlek 1. */
export function protokoll({ namn = false } = {}) {
  const rader = [
    '1;1;00:00;;AAA;Spelare aktiverad;4;0-0;0:03:00.0;0:00:30.0;nej;',
    '2;1;01:00;;AAA;Mål;4;1-0;0:04:00.0;0:01:30.0;ja;tid från publikljudet',
    '3;1;03:00;;BBB;Mål;9;1-1;0:06:00.0;0:03:30.0;ja;AVVIKELSE: tavlans ställning +31 s mot protokollets tid (normalt +6 s); tid från publikljudet',
    '4;1;07:00;;AAA;Mål;4;2-1;0:10:00.0;0:07:30.0;ja;tid från publikljudet',
    '5;1;09:00;;BBB;Time-out;;2-1;0:12:00.0;0:09:30.0;nej;klockan visade tiden två gånger, första tillfället valt',
    '6;1;12:00;;BBB;7-m mål;9;2-2;0:15:00.0;0:12:30.0;ja;',
    '7;2;31:00;;BBB;Mål;9;2-3;0:50:00.0;0:37:30.0;ja;',
    '8;2;33:00;;AAA;Mål;4;3-3;0:52:00.0;0:39:30.0;ja;',
    '9;2;38:00;;BBB;Mål;9;3-4;0:57:00.0;0:44:30.0;ja;',
    '10;2;39:00;;AAA;Spelare aktiverad;4;3-4;;;nej;klockvärdet syns inte på tavlan',
  ];
  if (!namn) return `\uFEFF${[HUVUD, ...rader].join('\r\n')}\r\n`;
  // Med --namn får protokollet en namnkolumn och fri text i kommentaren.
  return `\uFEFF${[`${HUVUD};namn`, ...rader.map((r) => `${r}${r.endsWith(';') ? '' : '; '}Hemlig anteckning om Testspelare;Testspelare Efternamn`)].join('\r\n')}\r\n`;
}
