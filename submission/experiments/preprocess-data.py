"""Preprocess raw BK15 and BK50 Excel files into data/processed/."""

from bakery.preprocess import PIPELINES, save

for name, pipeline in PIPELINES.items():
    tables = pipeline()
    json_path, xlsx_path = save(name, tables)
    m, e, ops = tables["machines"], tables["employees"], tables["operations"]
    n_oven = int((m["machine_type"] == "OVEN").sum())
    print(f"[{name}] machines={len(m)} (ovens {n_oven}), employees={len(e)}, "
          f"operations={len(ops)}, groups={ops['g'].nunique()} -> {json_path.name}, {xlsx_path.name}")
