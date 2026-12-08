// Field checks (port of space/lib/validate.py check_form). Everything refused carries a reason the submitter can act on.
import * as L from "./limits.js";
const BAD_TEXT = /[<>\u0000-\u0008\u000b\u000c\u000e-\u001f‪-‮⁦-⁩]/;
const SAFE_VERSION = /^[A-Za-z0-9._+\- ]+$/;

export class Refused extends Error {}

function clean(value, label, max, required = true) {
  let v = String(value ?? "").trim().replace(/\s+/g, " ");
  if (required && !v) throw new Refused(`${label}: required`);
  if (v.length > max) throw new Refused(`${label}: at most ${max} characters`);
  if (BAD_TEXT.test(v)) throw new Refused(`${label}: no < > or control characters`);
  return v;
}

export function checkForm(f, uploadedSets) {
  const out = {
    name: clean(f.name, "System name", L.NAME_MAX),
    version: clean(f.version, "Version", L.VERSION_MAX),
    settings: clean(f.settings, "Settings and command or container", L.SETTINGS_MAX),
    by: clean(f.by, "Name to show", L.BY_MAX),
    contact: clean(f.contact, "Contact", L.CONTACT_MAX, false),
  };
  if (!SAFE_VERSION.test(out.version)) throw new Refused("Version: letters, digits and . _ + - only");
  for (const [key, allowed, label] of [["type", L.TYPES, "Type"], ["run", L.RUNS, "Where it runs"]]) {
    if (!allowed.includes(f[key])) throw new Refused(`${label}: choose one of ${allowed.join(", ")}`);
    out[key] = f[key];
  }
  out.trained = Object.fromEntries(Object.entries(uploadedSets).map(([key, set]) => {
    const declaration = f.trained[key];
    if (!L.TRAINED.includes(declaration)) throw new Refused(`${set.en}: declare training as yes, no or not known`);
    return [key, declaration];
  }));
  if (f.params === undefined || f.params === null || String(f.params).trim() === "") out.params = null;
  else {
    const n = Number(String(f.params).trim());
    if (!Number.isInteger(n) || n <= 0 || n >= 1e13) throw new Refused("Size: a whole number of parameters, or leave empty");
    out.params = n;
  }
  if (f.consent !== "on" && f.consent !== "true" && f.consent !== true) throw new Refused("Tick the box: the scores, the outputs and the name are published under CC0");
  out.consent = true;
  return out;
}

export async function checkZip(file, label) {
  if (!file || typeof file === "string" || !file.size) return null;
  if (file.size > L.MAX_UPLOAD_BYTES) throw new Refused(`${label}: larger than ${L.MAX_UPLOAD_BYTES / 2 ** 20} MB`);
  const head = new Uint8Array(await file.slice(0, 4).arrayBuffer());
  if (!(head[0] === 0x50 && head[1] === 0x4b && head[2] === 0x03 && head[3] === 0x04)) throw new Refused(`${label}: not a ZIP file`);
  return file;
}
