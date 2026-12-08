// The two pages. No framework, no external script; all submitter-controlled text is set with textContent.
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const CSS = `body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a;background:#fff}
@media (prefers-color-scheme:dark){body{color:#eee;background:#111}input,select,textarea{background:#222;color:#eee}}
label{display:block;margin:.8rem 0 .2rem;font-weight:600}input,select,textarea{font:inherit;padding:.4rem;width:100%;box-sizing:border-box;border:1px solid #888;border-radius:4px}
.row{display:flex;gap:1rem;flex-wrap:wrap}.row>div{flex:1 1 12rem}.note{font-size:.9rem;opacity:.85}button{font:inherit;padding:.6rem 1.2rem;margin-top:1rem;background:#0b57d0;color:#fff;border:0;border-radius:6px;cursor:pointer}
button[disabled]{opacity:.5}#out{white-space:pre-wrap;margin-top:1rem;padding:.8rem;border:1px solid #888;border-radius:4px}.chk{display:flex;gap:.5rem;align-items:flex-start;font-weight:400}.chk input{width:auto;margin-top:.3rem}`;

export function formPage(sets, gate) {
  const setFields = Object.entries(sets).map(([k, s]) =>
    `<fieldset><legend>${esc(s.en)} (${esc(s.id)}) · ${esc(s.he)}</legend>
<label for="f_${esc(k)}">ZIP, one .txt per image id · קובץ ZIP</label><input type="file" id="f_${esc(k)}" name="file_${esc(k)}" accept=".zip">
<label for="trained_${esc(k)}">Was this system trained on this set's images or references? · המערכת אומנה על תמונות המערך או תמליליו?</label>
<select id="trained_${esc(k)}" name="trained_${esc(k)}"><option value="">choose…</option><option value="yes">yes · כן</option><option value="no">no · לא</option><option value="unknown">not known · לא ידוע</option></select></fieldset>`).join("");
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>HeOCR open leaderboard · submit</title><style>${CSS}</style>
<h1>Open leaderboard: submit a result · הגשת תוצאה</h1>
${gate ? '<p class="note"><strong>Private test.</strong> Not open to the public yet.</p>' : ""}
<p class="note">Upload one ZIP per open set: one UTF-8 text file per image id (named <code>&lt;image id&gt;.txt</code>), the system's whole reading in its own reading order, at most 20 MB. Missing images score as empty output; unknown or repeated ids are refused.
Declare training for each set you upload. Entries declared trained are flagged and unranked on that set. Entries with unknown training are labeled accordingly. A row shows on the board after our review. Outputs are published under CC0.
Your contact is optional and never published. We keep a hashed network address for 30 days, only to limit abuse.</p>
<form id="f">
<div class="row"><div><label for="name">System name · שם המערכת</label><input id="name" name="name" maxlength="80" required></div>
<div><label for="version">Version · גרסה</label><input id="version" name="version" maxlength="40" required></div></div>
<div class="row"><div><label for="type">Type · סוג</label><select id="type" name="type" required><option value="">choose…</option><option value="open">open weights</option><option value="free-closed">free, closed</option><option value="paid">paid</option></select></div>
<div><label for="run">Runs · הרצה</label><select id="run" name="run" required><option value="">choose…</option><option value="local">locally</option><option value="cloud">in the cloud</option></select></div>
<div><label for="params">Size, parameters (optional) · גודל</label><input id="params" name="params" inputmode="numeric"></div></div>
<label for="settings">Settings, command or container · הגדרות</label><textarea id="settings" name="settings" rows="3" maxlength="500" required></textarea>
<div class="row"><div><label for="by">Public name or organisation · שם להצגה</label><input id="by" name="by" maxlength="80" required></div>
<div><label for="contact">Contact (optional, never published) · יצירת קשר</label><input id="contact" name="contact" maxlength="200"></div></div>
${setFields}
<label class="chk"><input type="checkbox" name="consent" required> The scores, my outputs and the name above are published under CC0 · התוצאות והפלטים יפורסמו ב־CC0</label>
<button id="go" type="submit">Upload and score · שליחה</button></form>
<div id="out" hidden role="status"></div>
<script>
const gate=${JSON.stringify(gate || "")};const f=document.getElementById("f"),out=document.getElementById("out"),go=document.getElementById("go");
for(const file of f.querySelectorAll('input[type="file"]')){
 const declaration=f.elements.namedItem("trained_"+file.name.slice(5));
 const requireDeclaration=()=>{declaration.required=file.files.length>0};
 file.addEventListener("change",requireDeclaration);requireDeclaration();
}
f.addEventListener("submit",async(e)=>{e.preventDefault();go.disabled=true;out.hidden=false;out.textContent="Uploading…";
 try{const r=await fetch("/api/submit"+(gate?"?k="+encodeURIComponent(gate):""),{method:"POST",body:new FormData(f)});const j=await r.json();
  if(!r.ok){out.textContent="Not accepted: "+(j.error||r.status);go.disabled=false;return}
  out.textContent="Received. Scoring runs once a day (about 02:00 UTC). Keep this link, it is the only way to see your result:\\n"+location.origin+"/r/"+j.token+(gate?"?k="+encodeURIComponent(gate):"");
  const a=document.createElement("a");a.href="/r/"+j.token+(gate?"?k="+encodeURIComponent(gate):"");a.textContent=" Open the result page";out.appendChild(a);
 }catch(err){out.textContent="Network problem. Nothing was saved.";go.disabled=false}});
</script></html>`;
}

export function resultPage(token, gate) {
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>HeOCR open leaderboard · your result</title><style>${CSS}</style><h1>Your submission · ההגשה שלך</h1>
<div id="out" role="status">Looking up…</div><p class="note">A row shows on the board only after our review. This page is private to whoever holds the link.</p>
<script>const out=document.getElementById("out");const url="/api/status/${esc(token)}"+${JSON.stringify(gate ? "?k=" + encodeURIComponent(gate) : "")};
async function look(){out.textContent="Looking up…";try{const r=await fetch(url);if(r.status===404){out.textContent="Unknown link.";return}const j=await r.json();
 const lines=[];lines.push({received:"Received. Waiting for the daily scoring job (about 02:00 UTC); it can take up to a day.",scored:"Scored. Pending our review.",refused:"Not accepted."}[j.state]||j.state);
 if(j.message)lines.push(j.message);for(const s of (j.results||[]))lines.push(s.set+": "+s.cer_percent+"% character errors ("+s.view+" view, reading order included); scorer "+s.scorer_version);
 out.textContent=lines.join("\\n");if(j.state==="received"){const a=document.createElement("a");a.href="";a.textContent="Check again";a.addEventListener("click",(e)=>{e.preventDefault();look()});out.appendChild(document.createElement("br"));out.appendChild(a)}}catch(e){out.textContent="Network problem. Reload this page to try again."}}look();</script></html>`;
}
