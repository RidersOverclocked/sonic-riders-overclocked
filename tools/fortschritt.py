"""Progress lines for long steps (laptop test 13.12.: "ROM umwandeln" sat for minutes without a sign of life).

  z = Zaehler("Bibliothek", 840, "Dateien")      # prints at most every 3 s, and always the last one:
  for ...: z.weiter()                            #   Bibliothek: 120 / 840 Dateien (14 %) · noch etwa 3 min
  z.fertig()

  for zeile in mit_lebenszeichen(p.stdout, p, melde): ...     # child process lines; when it stays silent
                                                               #   for 15 s: "  … läuft noch (2:30)"
Everything goes out with flush=True (BOOST reads the job output live)."""
import queue
import threading
import time


def _dauer(s):
    s = int(s)
    if s < 60:
        return "%d s" % s
    if s < 3600:
        return "%d:%02d min" % (s // 60, s % 60)
    return "%d:%02d h" % (s // 3600, s // 60 % 60)


def _print(text):
    print(text, flush=True)


class Zaehler:
    def __init__(self, titel, gesamt, einheit="", melde=None, alle=3.0, einruecken=""):
        self.titel, self.gesamt, self.einheit = titel, max(0, int(gesamt)), einheit
        self.melde, self.alle, self.ein = melde or _print, alle, einruecken
        self.n, self.t0, self.letzt, self.voll_gemeldet = 0, time.time(), 0.0, False

    def zeile(self, zusatz=""):
        g = self.gesamt
        t = "%s%s: %d / %d%s" % (self.ein, self.titel, self.n, g, " " + self.einheit if self.einheit else "")
        if g:
            t += " (%d %%)" % (100 * self.n // g)
            vergangen = time.time() - self.t0
            rest = vergangen / self.n * (g - self.n) if 0 < self.n < g else 0
            if vergangen > 5 and rest >= 5:
                t += " · noch etwa %s" % _dauer(rest)
        return t + (" · " + zusatz if zusatz else "")

    def weiter(self, schritte=1, zusatz="", auf=None):
        self.n = auf if auf is not None else self.n + schritte
        if self.gesamt:
            self.n = min(self.n, self.gesamt)
        jetzt = time.time()
        voll = bool(self.gesamt) and self.n >= self.gesamt and not self.voll_gemeldet
        if jetzt - self.letzt >= self.alle or voll:
            self.letzt = jetzt
            self.voll_gemeldet = self.voll_gemeldet or voll
            self.melde(self.zeile(zusatz))

    def fertig(self, zusatz=""):
        if self.n < self.gesamt:
            self.n = self.gesamt
        self.melde("%s%s: fertig, %d%s in %s%s" % (self.ein, self.titel, self.n, " " + self.einheit if self.einheit else "",
                                                 _dauer(time.time() - self.t0), " · " + zusatz if zusatz else ""))


def mit_lebenszeichen(zeilen, prozess=None, melde=None, still=15.0, einruecken="  "):
    """yield the lines of a child process; while it prints nothing for `still` seconds, report that it runs"""
    melde = melde or _print
    q = queue.Queue()

    def lesen():
        try:
            for z in zeilen:
                q.put(z)
        finally:
            q.put(None)
    threading.Thread(target=lesen, daemon=True).start()
    t0 = letzt = time.time()
    while True:
        try:
            z = q.get(timeout=1.0)
        except queue.Empty:
            if time.time() - letzt >= still:
                letzt = time.time()
                melde("%s… läuft noch (%s)" % (einruecken, _dauer(letzt - t0)))
            continue
        if z is None:
            return
        letzt = time.time()
        yield z


class Lebenszeichen:
    """long step inside this process (a build, a check): every `alle` s a line "… <text> läuft noch (1:30 min)"
        with Lebenszeichen("Strecke bauen"): ..."""
    def __init__(self, text, melde=None, alle=15.0, einruecken="  "):
        self.text, self.melde, self.alle, self.ein = text, melde or _print, alle, einruecken
        self.ende = threading.Event()

    def __enter__(self):
        t0 = time.time()

        def lauf():
            while not self.ende.wait(self.alle):
                self.melde("%s… %s läuft noch (%s)" % (self.ein, self.text, _dauer(time.time() - t0)))
        threading.Thread(target=lauf, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.ende.set()
        return False


class Schritte:
    """numbered steps of one job: s = Schritte("Bauanleitung DK Mountain", 4); with s("Strecke bauen"): ...
    prints "Bauanleitung DK Mountain – Schritt 2/4 (25 %): Strecke bauen …" and a sign of life while it runs"""
    def __init__(self, titel, gesamt, melde=None):
        self.titel, self.gesamt, self.melde, self.n = titel, gesamt, melde or _print, 0

    def __call__(self, text):
        self.n += 1
        self.melde("%s – Schritt %d/%d (%d %%): %s …" % (self.titel, self.n, self.gesamt,
                                                        100 * (self.n - 1) // max(1, self.gesamt), text))
        return Lebenszeichen(text, self.melde)
