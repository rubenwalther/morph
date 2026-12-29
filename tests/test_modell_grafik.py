"""Was die 3D-Modelle von der Grafikkarte verlangen (web/modell.js), mitgeschrieben in node mit einer Attrappe. Am 23.12. riss das erste Modell unter Windows die ganze Bühne
mit (Zugriffsfehler im Grafikteil von Chromium): Ein Attribut des Shaders hatte keinen Puffer. Hier unter Linux stört das niemanden, darum wird es gezählt."""
import hashlib
import json
import shutil
import subprocess

import pytest

from morph.graphics import motion
from morph.overlay.stage import WEB
from morph.overlay.board import prepare_shape

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
V8 = {"body": "44a812f42cfddb8d", "caps": "01ca387a4b268b5e", "light": "774be8b6d0486d3f"}  # aus v8-privat gerechnet
WELLE = {"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 2, "text": "Welle", "lauf": "dreht"}
FAN = {"art": "schaufeln", "punkte": [[-40, 0, 0], [-34, 0, 0]], "r": 3, "r2": 30, "anzahl": 12, "text": "Fan", "lauf": "dreht"}
GLAS = {"art": "zylinder", "punkte": [[-30, 0, 0], [30, 0, 0]], "r": 33, "text": "Gehäuse", "glas": True}
ROHR = {"art": "rohr", "punkte": [[-10, 0, 0], [0, 6, 0], [10, 0, 0]], "r": 1, "text": "Rohr", "lauf": "fliesst"}
PFEIL = {"art": "pfeil", "punkte": [[-8, -3, 0], [-8, -1, 0]], "r": 0.2, "mal": 4, "schritt": [5, 0, 0], "text": "Wind", "lauf": "fliesst"}

ATTRAPPE = """
const fs = require('fs'), rufe = [], fehler = []; let nr = 0;
const clamp = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b)), drawings = { children: [] }, BOARD_FORMS = {}, reducedMotion = false; class MutationObserver { observe() {} }
function drawArea() {
  const vaos = new Map(), puffer = new Map(); let vao = null, ab = null, prog = null;
  const gut = {
    createProgram: () => ({ nr: ++nr, orte: {}, texte: [] }), createShader: art => ({ art }), shaderSource: (s, t) => { s.text = t; }, attachShader: (p, s) => p.texte.push(s.text), getShaderParameter: () => true, isContextLost: () => false, getExtension: () => ({}),
    bindAttribLocation: (p, i, n) => { p.orte[n] = i; }, getUniformLocation: (p, n) => p.texte.some(t => new RegExp('uniform[^;]*\\\\b' + n + '\\\\b').test(t)) ? { n } : null, useProgram: p => { prog = p; },
    createVertexArray: () => { const v = { nr: ++nr, an: new Map() }; return v; }, bindVertexArray: v => { vao = v; }, createBuffer: () => ({ nr: ++nr, lang: 0 }), bindBuffer: (art, b) => { if (art === 'ARRAY_BUFFER') ab = b; else vao.ecken = b; },
    bufferData: (art, d) => { const b = art === 'ARRAY_BUFFER' ? ab : vao.ecken; b.lang = d.length; if (art !== 'ARRAY_BUFFER') b.hoechste = d.reduce((a, x) => Math.max(a, x), 0); if ([...d].some(x => !Number.isFinite(x))) fehler.push('keine Zahl im Puffer'); },
    enableVertexAttribArray: i => { vao.an.set(i, vao.an.get(i) || {}); }, vertexAttribPointer: (i, n) => { vao.an.set(i, { b: ab, n }); }, readPixels: (x, y, b, h, f, t, d) => d.fill(1), clearBufferfv: () => {},
  };
  const pruefe = (name, hoechste) => {
    const wie = {}; for (const m of prog.texte[0].matchAll(/\\bin (?:vec\\d|float) ([\\w, ]+);/g)) for (const n of m[1].split(',')) wie[n.trim()] = prog.orte[n.trim()];
    for (const [n, i] of Object.entries(wie)) { const a = vao.an.get(i); if (!a || !a.b) fehler.push(n + ' ohne Puffer'); else if (a.b.lang < (hoechste + 1) * a.n) fehler.push(n + ' zu kurz'); }
  };
  return new Proxy({}, { get: (o, k) => k === 'then' ? undefined : typeof k !== 'string' ? undefined : /^[A-Z]/.test(k) ? k : (...a) => {
    rufe.push(k); if (k === 'drawElements') pruefe(k, vao.ecken.hoechste); if (k === 'drawArrays') pruefe(k, 2); return gut[k] ? gut[k](...a) : k.startsWith('create') ? { nr: ++nr } : undefined; } });
}
const gl0 = drawArea(), document = { createElement: () => ({ getContext: () => gl0, addEventListener() {} }), documentElement: { dataset: { tafel: process.argv[1] || 'dunkel' } } };
"""


def lauf(f, dreid="", js="", grund="dunkel"):
    quelle = (WEB / "modell.js").read_text(encoding="utf-8").replace("{{DREID}}", dreid)
    code = ATTRAPPE + quelle + """
    const f = %s, aus = {}; if (f) { const M = getRenderer(), o = new Model(f); o.lineWidth = 1; o.findLabelPoints(M); if (f.lauf) { o.setMotion(f.lauf.plan); o.markOpacity = 1; const p = o.motions ? Object.fromEntries(o.motions.filter(x => x).map(x => [x.zug, .7])) : {}; o.setPhase(p); }
      aus.laeuft = !!o.motions; o.draw(M, 400, 300, .3); }
    aus.fehler = [...new Set(fehler)]; aus.rufe = rufe; aus.shader = MODEL_SHADERS; %s console.log(JSON.stringify(aus));""" % (json.dumps(f), js)
    e = subprocess.run(["node", "-", grund], input=code, capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert e.returncode == 0, e.stderr[-900:]
    return json.loads(e.stdout)


def modell(*teile, **mehr):
    f = prepare_shape({"form": "modell", "text": "Test", "teile": [dict(t) for t in teile], **mehr})
    f["lauf"] = motion.run_order(f["teile"])
    return f


@pytest.mark.parametrize("dreid", ["", "schlicht"])
@pytest.mark.parametrize("teile, mehr", [([WELLE, FAN, GLAS], {}), ([WELLE, FAN], {"schnitt": "halb"}), ([ROHR, PFEIL, WELLE], {}), ([ROHR, PFEIL], {"schnitt": "viertel"})])
def test_kein_attribut_bleibt_je_ohne_puffer(teile, mehr, dreid):
    aus = lauf(modell(*teile, **mehr), dreid)
    assert aus["fehler"] == [] and aus["rufe"].count("drawElements") >= 2 * len(teile)
    assert aus["laeuft"] is not (dreid == "schlicht" and bool(mehr))  # aufgeschnitten läuft es in der sicheren Fassung nicht: Der Schnitt drehte sich sonst mit


def test_schlicht_verlangt_genau_was_v8_verlangte():
    """Diese drei Shader liefen auf dem PC, auf dem die neuen abstürzten."""
    kennung = {k: hashlib.sha256("|".join(v).encode()).hexdigest()[:16] for k, v in lauf(None, "schlicht")["shader"].items()}
    assert kennung == V8
    rufe = lauf(modell(WELLE, FAN, GLAS), "schlicht")["rufe"]
    voll = lauf(modell(WELLE, FAN, GLAS))["rufe"]
    assert rufe.count("enableVertexAttribArray") == 2 * 3 + 1 and voll.count("enableVertexAttribArray") == 3 * 3 + 1  # je Teil Ort und Richtung, dazu die Fläche; voll auch die Weglänge


def test_schlicht_auf_hellem_grund_hat_eine_eigene_fassung():
    aus = lauf(modell(WELLE, FAN), "schlicht", "aus.hell = lightShader(false, true)[1]; aus.dunkel = lightShader(false, false)[1];", "hell")
    assert aus["fehler"] == [] and "farbe * .22 + .765" in aus["hell"] and "uHell" not in aus["hell"] + aus["dunkel"] and "auf hellem Grund" not in aus["dunkel"]


def test_ohne_grafikkarte_wird_keine_verlangt():
    assert lauf(None, "aus", "aus.maler = getRenderer();")["maler"] is None
