"""Ort des Figuren-Werkzeugs: im Paket tools/figuren/ (ROOT = Projekt, TOOLS = tools/) oder bei uns
work/spielfunktionen/figuren/ (drei Ordner unter dem Projekt). Alle Figuren-Module nehmen ROOT/TOOLS von hier."""
import os, sys
HIER = os.path.dirname(os.path.abspath(__file__))
_oben = os.path.dirname(HIER)
if os.path.basename(_oben).lower() == "tools" and os.path.isfile(os.path.join(_oben, "projconf.py")):
    TOOLS, ROOT = _oben, os.path.dirname(_oben)
else:
    ROOT = os.path.abspath(os.path.join(HIER, "..", "..", ".."))
    TOOLS = os.path.join(ROOT, "tools")
for _d in (HIER, TOOLS):
    if _d not in sys.path:
        sys.path.insert(0, _d)
