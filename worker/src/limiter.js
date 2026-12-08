// Durable Object: exact rate limits on hashed IPs. Events are kept RETENTION_DAYS, then dropped (alarm and on every call).
import * as L from "./limits.js";
const DAY = 86400e3, HOUR = 3600e3;

export class Limiter {
  constructor(state) { this.state = state; }
  async load() {
    const cutoff = Date.now() - L.RETENTION_DAYS * DAY;
    const events = ((await this.state.storage.get("events")) || []).filter((e) => e.t >= cutoff);
    return events;
  }
  async fetch(request) {
    const { op, ip } = await request.json();
    const now = Date.now();
    const events = await this.load();
    const count = (kind, ms, who) => events.filter((e) => e.kind === kind && e.t >= now - ms && (who === undefined || e.ip === who)).length;
    let result = { ok: true };
    if (op === "attempt") {
      if (count("attempt", HOUR, ip) >= L.PER_IP_ATTEMPTS_PER_HOUR) result = { ok: false, reason: "Too many attempts from this address. Try again in an hour." };
      else events.push({ t: now, ip, kind: "attempt" });
    } else if (op === "reserve") {
      if (count("accepted", DAY, ip) >= L.PER_IP_ACCEPTED_PER_DAY) result = { ok: false, reason: `At most ${L.PER_IP_ACCEPTED_PER_DAY} uploads a day from one address.` };
      else if (count("accepted", DAY) >= L.GLOBAL_ACCEPTED_PER_DAY) result = { ok: false, reason: "The board has reached today's upload limit. Try again tomorrow." };
      else events.push({ t: now, ip, kind: "accepted" });
    } else if (op === "release") {
      const i = events.map((e) => e.kind + e.ip).lastIndexOf("accepted" + ip);
      if (i >= 0) events.splice(i, 1);
    }
    await this.state.storage.put("events", events);
    if (events.length && !(await this.state.storage.getAlarm())) await this.state.storage.setAlarm(now + DAY);
    return Response.json(result);
  }
  async alarm() {
    const events = await this.load();
    await this.state.storage.put("events", events);
    if (events.length) await this.state.storage.setAlarm(Date.now() + DAY);
  }
}
