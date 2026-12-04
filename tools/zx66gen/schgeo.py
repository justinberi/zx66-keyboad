"""Geometry helpers for KiCad schematics written one-item-per-line (as epru2kicad_sch / gen_choc_sch do)."""
import re, math, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netcmp import sexp_parse

def load(path):
    txt = open(path, encoding='utf-8').read()
    return txt, sexp_parse(txt)

def find(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]

def lib_pins(tree):
    libs = find(tree, 'lib_symbols')[0]
    out = {}
    for sym in find(libs, 'symbol'):
        name = sym[1]
        pins = {}
        for unit in find(sym, 'symbol'):
            for p in find(unit, 'pin'):
                at = find(p, 'at')[0]
                num = find(p, 'number')[0][1]
                pins[num] = (float(at[1]), float(at[2]))
        out[name] = pins
    return out

def instances(tree):
    res = []
    for s in find(tree, 'symbol'):
        lib = find(s, 'lib_id')[0][1]
        at = find(s, 'at')[0]
        ref = [p[2] for p in find(s, 'property') if p[1] == 'Reference'][0]
        mir = find(s, 'mirror')
        res.append(dict(ref=ref, lib=lib, x=float(at[1]), y=float(at[2]), a=float(at[3]) if len(at) > 3 else 0.0,
                        mirror=mir[0][1] if mir else None, node=s))
    return res

def pin_pos(inst, lp):
    px, py = lp
    if inst['mirror'] == 'y':
        px = -px
    if inst['mirror'] == 'x':
        py = -py
    a = math.radians(inst['a'])
    rx = px * math.cos(a) - py * math.sin(a)
    ry = px * math.sin(a) + py * math.cos(a)
    return (round(inst['x'] + rx, 3), round(inst['y'] - ry, 3))
