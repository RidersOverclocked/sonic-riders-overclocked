// Favourites and nicknames of library models (user 2026-12-11), shared by the library viewer and the
// track editor. Stored in strecken/modell_namen.json, written only through BOOST (/api/modellnamen,
// the server merges each change). Key = "<archive path>|<original model name>"; library files and
// recipes keep the original names.
(function () {
  let namen = {}, geladen = null;
  const hoerer = new Set();
  const key = (archive, raw) => archive + "|" + raw;
  async function laden() {
    try {
      const r = await fetch("/strecken/modell_namen.json", { cache: "no-store" });
      namen = r.ok ? await r.json() : {};
    } catch (e) { namen = {}; }
    if (!namen || typeof namen !== "object") namen = {};
    hoerer.forEach(f => f());
    return namen;
  }
  async function setzen(archive, raw, felder) {     // felder: {fav} and / or {name}
    const r = await fetch("/api/modellnamen", { method: "POST", headers: { "Content-Type": "application/json" },
                                                 body: JSON.stringify(Object.assign({ key: key(archive, raw) }, felder)) });
    const j = await r.json();
    if (j.error || !j.namen) throw new Error(j.error || "Speichern fehlgeschlagen");
    namen = j.namen; hoerer.forEach(f => f());
    return namen;
  }
  window.ModellNamen = {
    bereit: () => geladen || (geladen = laden()),
    neuLaden: laden,
    eintrag: (archive, raw) => namen[key(archive, raw)] || {},
    spitzname: (archive, raw) => (namen[key(archive, raw)] || {}).name || "",
    fav: (archive, raw) => !!(namen[key(archive, raw)] || {}).fav,
    favoritSetzen: (archive, raw, an) => setzen(archive, raw, { fav: !!an }),
    spitznameSetzen: (archive, raw, name) => setzen(archive, raw, { name: name || "" }),
    beiAenderung: f => hoerer.add(f),
    favoriten: () => Object.keys(namen).filter(k => namen[k] && namen[k].fav),   // keys "<archive>|<raw>"
    // search text matches the original name, the nickname or extra text
    passt: (q, archive, raw, ...weitere) => !q || [raw, (namen[key(archive, raw)] || {}).name || "", ...weitere]
      .some(t => String(t || "").toLowerCase().includes(q)),
  };
  // another window changed the names: pick them up when this one becomes visible again
  document.addEventListener("visibilitychange", () => { if (!document.hidden && geladen) laden(); });
})();
