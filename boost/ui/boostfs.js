// BOOST file access for the editors (user 2026-12-03: "es soll ab jetzt alles nur noch über Boost laufen").
// Imitates the browser's File System Access handles (getDirectoryHandle, getFileHandle, entries,
// getFile, createWritable, removeEntry) on top of the BOOST server API, so the editors keep their
// code but need no folder permission. BOOST keeps a version of every file before it is overwritten
// (<folder>/.versionen). Active when the page comes from the BOOST server.
(function () {
  const ON = (location.port === "8766" || location.port === "8799" || location.port === "8800") &&   // 8799/8800: test BOOST (launch.json "boost-test", 8800 when 8799 is taken)
    /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
  const enc = p => p.split("/").map(encodeURIComponent).join("/");
  const join = (a, b) => (a ? a + "/" + b : b);
  async function api(path, opts) {
    const r = await fetch(path, opts);
    if (!r.ok) { let m = r.statusText; try { m = (await r.json()).error || m; } catch (e) { /* not json */ } throw new DOMException(m, r.status === 404 ? "NotFoundError" : "InvalidStateError"); }
    return r;
  }
  class BFile {
    constructor(path, name) { this.kind = "file"; this.path = path; this.name = name; }
    async getFile() {
      const r = await api("/" + enc(this.path) + "?t=" + Date.now());
      const b = await r.blob();
      return new File([b], this.name, { type: b.type, lastModified: Date.parse(r.headers.get("Last-Modified")) || Date.now() });
    }
    async createWritable() {
      const parts = [], path = this.path;
      return {
        async write(d) {
          if (d && d.type === "write") d = d.data;
          parts.push(d instanceof Blob ? d : (typeof d === "string" ? new Blob([d]) : new Blob([d])));
        },
        async close() {
          await api("/api/fs/write?p=" + encodeURIComponent(path), { method: "POST", body: new Blob(parts) });
          forget(path.split("/").slice(0, -1).join("/"));
          if (window.BoostLog) BoostLog("datei_gespeichert", path);
        },
        async abort() { parts.length = 0; },
      };
    }
    async isSameEntry(o) { return o && o.path === this.path; }
    async queryPermission() { return "granted"; }
    async requestPermission() { return "granted"; }
  }
  // directory listings are cached for a few seconds: the editors look up hundreds of files one by
  // one (textures, library) - one listing per folder instead of one request per file
  const LIST = new Map();
  async function listing(path) {
    const c = LIST.get(path);
    if (c && Date.now() - c.t < 5000) return c.m;
    const r = await fetch("/api/fs/list?p=" + encodeURIComponent(path));
    const m = new Map();
    if (r.ok) for (const e of await r.json()) m.set(e.name, e.kind);
    LIST.set(path, { t: Date.now(), m });
    return m;
  }
  const forget = path => LIST.delete(path);
  class BDir {
    constructor(path, name) { this.kind = "directory"; this.path = path; this.name = name; }
    async _stat(name) {
      const m = await listing(this.path);
      return m.has(name) ? { exists: true, kind: m.get(name) } : { exists: false };
    }
    async getDirectoryHandle(name, opt) {
      const st = await this._stat(name);
      if (!st.exists) {
        if (!(opt && opt.create)) throw new DOMException("„" + name + "“ nicht gefunden", "NotFoundError");
        await api("/api/fs/mkdir?p=" + encodeURIComponent(join(this.path, name)), { method: "POST" });
        forget(this.path);
      } else if (st.kind !== "directory") throw new DOMException(name + " ist keine Ordner", "TypeMismatchError");
      return new BDir(join(this.path, name), name);
    }
    async getFileHandle(name, opt) {
      const st = await this._stat(name);
      if (!st.exists && !(opt && opt.create)) throw new DOMException("„" + name + "“ nicht gefunden", "NotFoundError");
      if (st.exists && st.kind !== "file") throw new DOMException(name + " ist keine Datei", "TypeMismatchError");
      return new BFile(join(this.path, name), name);
    }
    async removeEntry(name) { await api("/api/fs/delete?p=" + encodeURIComponent(join(this.path, name)), { method: "POST" }); forget(this.path); }
    async *entries() {
      const m = await listing(this.path);
      for (const e of [...m].map(([name, kind]) => ({ name, kind }))) yield [e.name, e.kind === "directory" ? new BDir(join(this.path, e.name), e.name) : new BFile(join(this.path, e.name), e.name)];
    }
    async *values() { for await (const [, h] of this.entries()) yield h; }
    async *keys() { for await (const [n] of this.entries()) yield n; }
    [Symbol.asyncIterator]() { return this.entries(); }
    async isSameEntry(o) { return o && o.path === this.path; }
    async queryPermission() { return "granted"; }
    async requestPermission() { return "granted"; }
  }
  window.BOOST_FS = ON;
  window.BoostFS = { root: () => new BDir("", "Projekt"), BDir, BFile };
  if (ON) window.showDirectoryPicker = async () => new BDir("", "Projekt");

  // ---- usage log (user 2026-12-03: watching the first track build at the weekend). Stays on this PC:
  // work/protokoll/<date>.jsonl via the BOOST server; actions, errors, undo, cancelled dialogs.
  const queue = [];
  let timer = null;
  window.BoostLog = function (what, detail) {
    if (!ON) return;
    queue.push({ t: new Date().toISOString(), seite: location.pathname.split("/").pop(), was: what, info: detail === undefined ? null : detail });
    clearTimeout(timer);
    timer = setTimeout(flush, 1500);
  };
  function flush() {
    if (!queue.length) return;
    const body = JSON.stringify(queue.splice(0));
    navigator.sendBeacon ? navigator.sendBeacon("/api/protokoll", new Blob([body], { type: "application/json" }))
                         : fetch("/api/protokoll", { method: "POST", body });
  }
  if (ON) {
    window.addEventListener("error", e => BoostLog("fehler", String(e.message || e)));
    window.addEventListener("unhandledrejection", e => BoostLog("fehler", String((e.reason && e.reason.message) || e.reason)));
    window.addEventListener("beforeunload", flush);
    BoostLog("seite_geoeffnet", location.search || null);
  }
})();
