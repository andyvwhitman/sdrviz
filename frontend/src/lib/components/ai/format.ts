/** How the AI panel writes times, ages, counts and money (docs/sprint-7/direction.md, global rule 3 and 4). */

const ZONE = "America/New_York";
const BLANK = "—";

const hm = new Intl.DateTimeFormat("en-GB", { timeZone: ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const hms = new Intl.DateTimeFormat("en-GB", { timeZone: ZONE, hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });

const toDate = (time: string | number | Date): Date => new Date(time);

/** `14:03`, always Eastern: the answer text says local times, so the panel ignores the bar's UTC toggle. */
export function clockHM(time: string | number | Date): string {
  const date = toDate(time);
  return Number.isNaN(date.getTime()) ? BLANK : hm.format(date);
}

/** `14:03:12` */
export function clockHMS(time: string | number | Date): string {
  const date = toDate(time);
  return Number.isNaN(date.getTime()) ? BLANK : hms.format(date);
}

/** `14:03–14:41` */
export const span = (from: string, to: string): string => `${clockHM(from)}–${clockHM(to)}`;

/** `JUST NOW`, `4 MIN AGO`, `1 H 12 MIN AGO`, `2 D AGO` */
export function agoText(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s < 60) return "JUST NOW";
  const minutes = Math.floor(s / 60);
  if (minutes < 60) return `${minutes} MIN AGO`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return minutes % 60 === 0 ? `${hours} H AGO` : `${hours} H ${minutes % 60} MIN AGO`;
  return `${Math.floor(hours / 24)} D AGO`;
}

/** `1,890` */
export const count = (n: number): string => n.toLocaleString("en-US");

/** `$0.42` */
export const money = (usd: number): string => `$${usd.toFixed(2)}`;

/** Airtime as the traffic rows show it: whole minutes, `<1 MIN` under a minute. */
export const airtime = (seconds: number): string => (seconds < 60 ? "<1 MIN" : `${Math.round(seconds / 60)} MIN`);

/** `/frequency/<id>?at=<utc ISO>`, the page the link half of a chip opens */
export function frequencyHref(freq: string, time?: string): string {
  const base = `/frequency/${encodeURIComponent(freq)}`;
  return time ? `${base}?at=${encodeURIComponent(new Date(time).toISOString())}` : base;
}
