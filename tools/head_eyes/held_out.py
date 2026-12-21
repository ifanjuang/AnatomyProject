"""Choix de la force d'une correction de forme en cachant une photo à la fois.

Une correction apprise sur les autres photos doit améliorer la photo cachée ; sinon la forme est gardée.
"""

import numpy as np


def choose_strength(views, fit, error, strengths=(0.4, 0.7, 1.0), gain=0.05):
    """`fit(vues)` rend une correction (ou None) ; `error(vue, correction, force)` un écart (ou None).

    Rend la force retenue (0 si rien ne tient) et le détail par photo cachée.
    """
    views = list(views)
    details = {}
    if len(views) < 2:
        return 0.0, details
    for index, view in enumerate(views):
        correction = fit(views[:index] + views[index + 1:])
        before = error(view, None, 0.0)
        if correction is None or before is None:
            continue
        details[index] = {0.0: before}
        for strength in strengths:
            value = error(view, correction, strength)
            details[index][strength] = before if value is None else value
    if not details:
        return 0.0, details
    change = {s: float(np.mean([d[s] - d[0.0] for d in details.values()])) for s in strengths}
    best = min(change, key=change.get)
    return (best if change[best] < -gain else 0.0), details
