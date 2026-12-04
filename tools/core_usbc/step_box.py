"""Write a rectangular block as an AP214 STEP solid (B-rep), for mechanical-fit models.
python3 step_box.py OUT.step NAME W D H [Z0]   (mm; centred on x/y, bottom at Z0)"""
import sys


def box_step(name, w, d, h, z0=0.0):
    L = []
    n = [0]

    def e(s):
        n[0] += 1
        L.append('#%d=%s;' % (n[0], s))
        return '#%d' % n[0]

    x0, x1, y0, y1, z1 = -w / 2, w / 2, -d / 2, d / 2, z0 + h
    P = {}
    for i, (x, y, z) in enumerate([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                   (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]):
        P[i] = (x, y, z)
    ctx_unit = []
    # geometric context
    lu = e("( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) )")
    au = e("( NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.) )")
    su = e("( NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT() )")
    unc = e("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),%s,'distance_accuracy_value','confusion accuracy')" % lu)
    ctx = e("( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((%s)) GLOBAL_UNIT_ASSIGNED_CONTEXT((%s,%s,%s)) "
            "REPRESENTATION_CONTEXT('Context #1','3D Context with UNIT and UNCERTAINTY') )" % (unc, lu, au, su))
    cp = {i: e("CARTESIAN_POINT('',(%f,%f,%f))" % P[i]) for i in P}
    vp = {i: e("VERTEX_POINT('',%s)" % cp[i]) for i in P}

    def dirn(v):
        return e("DIRECTION('',(%f,%f,%f))" % v)

    edges = {}

    def edge(a, b):
        if (a, b) in edges:
            return edges[(a, b)], True
        if (b, a) in edges:
            return edges[(b, a)], False
        pa, pb = P[a], P[b]
        v = tuple(pb[k] - pa[k] for k in range(3))
        ln = sum(c * c for c in v) ** 0.5
        u = tuple(c / ln for c in v)
        line = e("LINE('',%s,%s)" % (cp[a], e("VECTOR('',%s,1.)" % dirn(u))))
        ec = e("EDGE_CURVE('',%s,%s,%s,.T.)" % (vp[a], vp[b], line))
        edges[(a, b)] = ec
        return ec, True

    faces = [  # vertex loops, counter-clockwise seen from outside; normal
        ((0, 3, 2, 1), (0, 0, -1)), ((4, 5, 6, 7), (0, 0, 1)),
        ((0, 1, 5, 4), (0, -1, 0)), ((1, 2, 6, 5), (1, 0, 0)),
        ((2, 3, 7, 6), (0, 1, 0)), ((3, 0, 4, 7), (-1, 0, 0))]
    fl = []
    for loop, nrm in faces:
        oes = []
        for k in range(4):
            ec, same = edge(loop[k], loop[(k + 1) % 4])
            oes.append(e("ORIENTED_EDGE('',*,*,%s,%s)" % (ec, '.T.' if same else '.F.')))
        el = e("EDGE_LOOP('',(%s))" % ','.join(oes))
        fb = e("FACE_OUTER_BOUND('',%s,.T.)" % el)
        ref = (1, 0, 0) if nrm[0] == 0 else (0, 1, 0)
        ax = e("AXIS2_PLACEMENT_3D('',%s,%s,%s)" % (cp[loop[0]], dirn(nrm), dirn(ref)))
        pl = e("PLANE('',%s)" % ax)
        fl.append(e("ADVANCED_FACE('',(%s),%s,.T.)" % (fb, pl)))
    shell = e("CLOSED_SHELL('',(%s))" % ','.join(fl))
    solid = e("MANIFOLD_SOLID_BREP('%s',%s)" % (name, shell))
    org = e("AXIS2_PLACEMENT_3D('',%s,%s,%s)" % (e("CARTESIAN_POINT('',(0.,0.,0.))"), dirn((0, 0, 1)), dirn((1, 0, 0))))
    app = e("APPLICATION_CONTEXT('automotive design')")
    e("APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,%s)" % app)
    pc = e("PRODUCT_CONTEXT('',%s,'mechanical')" % app)
    prod = e("PRODUCT('%s','%s','',(%s))" % (name, name, pc))
    pdf = e("PRODUCT_DEFINITION_FORMATION('','',%s)" % prod)
    pdc = e("PRODUCT_DEFINITION_CONTEXT('part definition',%s,'design')" % app)
    pd = e("PRODUCT_DEFINITION('design','',%s,%s)" % (pdf, pdc))
    pds = e("PRODUCT_DEFINITION_SHAPE('','',%s)" % pd)
    rep = e("ADVANCED_BREP_SHAPE_REPRESENTATION('',(%s,%s),%s)" % (org, solid, ctx))
    e("SHAPE_DEFINITION_REPRESENTATION(%s,%s)" % (pds, rep))
    hdr = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('%s mechanical-fit block'),'2;1');\n"
           "FILE_NAME('%s.step','',(''),(''),'step_box.py','','');\n"
           "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n") % (name, name)
    return hdr + '\n'.join(L) + '\nENDSEC;\nEND-ISO-10303-21;\n'


if __name__ == '__main__':
    out, name = sys.argv[1], sys.argv[2]
    w, d, h = map(float, sys.argv[3:6])
    z0 = float(sys.argv[6]) if len(sys.argv) > 6 else 0.0
    open(out, 'w').write(box_step(name, w, d, h, z0))
    print('wrote', out)
