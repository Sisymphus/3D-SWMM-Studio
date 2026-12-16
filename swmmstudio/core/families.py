"""Family ala Revit: TYPE bersama (parameter diedit sekali) + INSTANCE yang cuma menunjuk nama type.
 Road    = potongan ROW (road.xs / TEMPLATES); instance = road.row_runs (kelas per jalan)
 Channel = parameter penampang saluran (core.section.Section); instance = road.sections[link]
 Raise   = aturan tinggi bibir dinding / peninggian (mode, lebihan, nilai_abs); instance = road.top_rules[link]
Type disimpan di road.families, penunjuk instance di road.fam_of ({link: {"Channel": nama, "Raise": nama}})."""
from __future__ import annotations
from dataclasses import asdict
CATS = ("Road", "Channel", "Raise")
_SKIP = ("top_up", "top_dn")
RAISE_KEYS = ("mode", "extra", "value")             # mode: road | ground | abs


def _defaults():
    from .section import Section
    pre, cast = asdict(Section()), asdict(Section(kind="cast", t_wall=0.20, t_top=0.0, t_base=0.20))
    for d in (pre, cast):
        for k in _SKIP: d.pop(k, None)
    return {"Channel": {"Precast U": pre, "Cor di tempat": cast},
            "Raise": {"Top = jalan + 15 cm": dict(mode="road", extra=0.15, value=0.0), "Top = jalan + 30 cm": dict(mode="road", extra=0.30, value=0.0),
                      "Top = tanah + 15 cm": dict(mode="ground", extra=0.15, value=0.0)}}


def seed(road):
    for c, d in _defaults().items():
        for n, p in d.items(): road.families.setdefault(c, {}).setdefault(n, p)


def names(road, cat):
    if cat == "Road":
        from .row_sections import TEMPLATES
        return list(dict.fromkeys(list(TEMPLATES) + list(road.xs)))
    seed(road); return list(road.families.get(cat, {}))


def get(road, cat, name):
    if cat == "Road":
        from . import xs as XSM
        return XSM.XS.from_dict(road.xs[name]).to_dict() if name in road.xs else XSM.from_template(name).to_dict()
    seed(road); return dict(road.families[cat][name])


def put(road, cat, name, params):
    if cat == "Road": road.xs[name] = dict(params)
    else: seed(road); road.families.setdefault(cat, {})[name] = dict(params)


def users(road, cat, name):
    """Instance yang memakai type ini: nama jalan (Road) atau nama link (Channel / Raise)."""
    if cat == "Road": return [r.name for r in road.roads.values() if any(x[2] == name for x in r.row_runs)]
    return [l for l, d in road.fam_of.items() if d.get(cat) == name]


def delete(road, cat, name):
    if users(road, cat, name): raise ValueError(f"{name} masih dipakai {len(users(road, cat, name))} instance")
    (road.xs if cat == "Road" else road.families.get(cat, {})).pop(name, None)


def assign(road, cat, name, targets):
    """Pasang type ke instance. Channel: salin parameter ke road.sections[link]. Raise: simpan penunjuk; tinggi dihitung UI lewat quantities.fit_top.
    Road: targets = nama jalan, seluruh jalan jadi satu kelas."""
    p = get(road, cat, name)
    for t in targets:
        if cat == "Road":
            r = road.roads[t]; L = _length(r.centerline); r.row_runs = [[0.0, L, name]]
        else:
            road.fam_of.setdefault(t, {})[cat] = name
            if cat == "Channel": road.sections[t] = {**road.sections.get(t, {}), **p}
    return len(targets)


def _length(cl): return sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(cl, cl[1:]))
