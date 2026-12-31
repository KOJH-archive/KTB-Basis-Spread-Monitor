# Bundled KTB calculations

Adapted from [KOJH-archive/ktb_rtd_monitor-Extended-](https://github.com/KOJH-archive/ktb_rtd_monitor-Extended-/tree/2490ca2da2401ee7d4178bff3136bd0596185f28) at commit 2490ca2da2401ee7d4178bff3136bd0596185f28 under the [Apache License 2.0](LICENSE). These files retain their upstream license.

The Lab uses a local package and relative imports. Unused collectors, GUI, contract data, reference file loading and unrelated strategies were omitted.

| Upstream module | Included code |
|---|---|
| basis_engine.py | Units, time and number validation, schedule and price functions through forward_dirty |
| single_bond_hedge.py | bpv and its basis point convention |
| curve_lab/models.py | Curve, PCA, spread and hedge calculations |
| curve_lab/advanced.py | kalman_beta |
| curve_lab/execution.py | fill_price |
| curve_lab/keyrisk.py | cash_krd |

No sibling checkout, submodule, dynamic path injection or separate repository download is used.
