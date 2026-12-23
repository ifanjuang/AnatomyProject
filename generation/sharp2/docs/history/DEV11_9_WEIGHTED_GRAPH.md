# Dev11.9
- Deterministic edge ordering, optional bounded scalar weights, held-out median gain heuristic.
- Connected trees and two-view graphs produce diagnostic candidates; independent validation is mandatory, no automatic promotion.
- Unweighted quality gates remain active. Full covariance weighting is deferred until tangent conventions and units are verified.
- Reprojection rejects duplicate-only and collinear pixel sets. Synthetic test uses spatially distributed points at varying depths.
- SciPy >=1.15 declared; embedded LichtFeld installation not tested.
- CPU suite: 234 passed, 2 skipped. No GPU validation.
