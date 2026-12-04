"""Root schematic with hierarchical sheet symbols whose pins are tied to global labels of the same name.

Used for the standalone core-bar project (sheet "core") and the integrated halves (sheets "keys" + "core").
The interface nets therefore carry the same global names (ROW0, COL3, VCC_RGB ...) in every project,
which is what lets tools/corebar/place_bar.py copy the routed bar into any board without renaming nets.
"""
import uuid

NS = uuid.UUID('a4f1d7c2-6b8e-4f0a-9c3d-1e2f3a4b5c6d')
INTERFACE = ['ROW%d' % i for i in range(5)] + ['COL%d' % i for i in range(8)] + ['VCC_RGB', 'RGB_OUT', 'VCC33', 'P0.04', 'P0.08']


def uid(*a):
    return str(uuid.uuid5(NS, '|'.join(map(str, a))))


def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def f(v):
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def sheet_uuid(project, name):
    # the same uuid in every project: footprint paths (/<sheet uuid>/<symbol uuid>) of the core bar are then
    # identical in the standalone bar and in every board that uses it, so place_bar.py can copy them unchanged
    return uid('sheet', name)


def root_uuid(project):
    return uid(project, 'root')


def write(path, project, title, sheets, nc=()):
    """sheets: [(name, file, pins, x, y, side)] side='right' puts the pins on the right edge (labels to the right),
    'left' on the left edge.  nc: pin names that get a no-connect flag instead of a label."""
    ru = root_uuid(project)
    out = ['(kicad_sch (version 20250114) (generator "zx66-corebar") (generator_version "10.0")',
           '(uuid %s)' % ru, '(paper "A4")',
           '(title_block (title %s) (company "zx66") (comment 1 "Original design: github.com/zongxin1993/zx66-keybord (MIT)"))',
           '(lib_symbols)']
    out[3] = out[3] % q(title)
    page = 2
    for name, file, pins, x, y, side in sheets:
        w, h = 30.48, 2.54 * (len(pins) + 2)
        su = sheet_uuid(project, name)
        s = ['(sheet (at %s %s) (size %s %s) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)' % (f(x), f(y), f(w), f(h)),
             ' (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000))',
             ' (uuid %s)' % su,
             ' (property "Sheetname" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left bottom)))' % (q(name), f(x), f(y - 0.7)),
             ' (property "Sheetfile" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left top)))' % (q(file), f(x), f(y + h + 0.6))]
        for i, p in enumerate(pins):
            py = y + 2.54 * (i + 1)
            if side == 'right':
                px, a, j, la, lj = x + w, 0, 'right', 0, 'left'
            else:
                px, a, j, la, lj = x, 180, 'left', 180, 'right'
            s.append(' (pin %s passive (at %s %s %d) (uuid %s) (effects (font (size 1.27 1.27)) (justify %s)))'
                     % (q(p), f(px), f(py), a, uid(project, name, 'pin', p), j))
            if p in nc:
                out.append('(no_connect (at %s %s) (uuid %s))' % (f(px), f(py), uid(project, name, 'nc', p)))
            else:
                out.append('(global_label %s (shape passive) (at %s %s %d) (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))'
                           % (q(p), f(px), f(py), la, lj, uid(project, name, 'gl', p)))
        s.append(' (instances (project %s (path "/%s" (page "%d"))))' % (q(project), ru, page))
        s.append(')')
        out.append('\n'.join(s))
        page += 1
    out.append('(sheet_instances (path "/" (page "1")))')
    out.append(')')
    open(path, 'w').write('\n'.join(out) + '\n')
    return ru, {s[0]: sheet_uuid(project, s[0]) for s in sheets}
