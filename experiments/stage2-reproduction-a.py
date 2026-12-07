"""Reproduction experiment A: indicators over the five algorithms, statistics, PCA + GMM (docs/TODO.md C-4).

Reads the saved fronts of experiments/stage2-nsga2.py (NSGA-II) and
experiments/stage2-algorithms.py (SPEA2, GDE3, OMOPSO, SMPSO); runs no optimiser.

Two scopes:
- R1 (as in the paper): one run per algorithm and iteration size = seed 1.
  PF* = nondominated union of the 5 algorithms x 4 iterations fronts of seed 1.
  This is the scope the paper's Table 4, Figs. 9-14 use.
- R2: seeds 1-10. PF* = nondominated union of all 5 x 10 x 4 fronts.

Indicators (paper Eqs. 2-6, bakery.metrics) per (algorithm, seed, iteration) front:
PDS, MSF, DPF (normalised and raw minutes), RHA. Normalisation for DPF_norm / RHA:
min/max of each objective over all fronts of the scope and instance, RV = (1.1, 1.1) (A6).

Statistics (R2, per instance, iteration and indicator; 10 seeds per algorithm):
- Kruskal-Wallis over the five algorithms.
- Pairwise Wilcoxon rank-sum (Mann-Whitney U, two-sided): runs of different
  algorithms with the same seed are independent, so the unpaired test is used.
- Holm over the 10 pairs of one (instance, iteration, indicator) family.

PCA + GMM (paper p.13): features PDS, MSF, DPF_raw, RHA (the four indicators,
DPF in minutes as in Fig. 11) of every (instance, algorithm, iteration) point,
standardised, PCA to 2 components, Gaussian mixture with 3 components.
Clusters are named A/B/C by mean RHA (A = best). R1: 2 instances x 5 x 4 = 40 points
(the paper had 60 with BK40). R2: 400 points (all seeds) as a robustness check.
Pooling instances lets the instance (DPF in minutes, RHA level) dominate the
clusters, so a per-instance clustering (same procedure within one instance) is
reported as a sensitivity check ("R1-BK15", "R2-BK50", ...).

Usage: uv run python experiments/stage2-reproduction-a.py
Output: results/stage2-reproduction-a/{summary.json, metrics.csv, pf-star.csv, stats.csv, clusters.csv}
"""

from itertools import combinations

import numpy as np
import pandas as pd
from scipy.stats import kruskal, mannwhitneyu
from sklearn.decomposition import PCA
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

from bakery.algorithms import ALGORITHMS
from bakery.io import save_csv, save_json
from bakery.metrics import dpf, msf, normalise, pareto_front, pds, rha
from bakery.paper_ref import PAPER, PAPER_FINDINGS, TABLE4, TABLE4_ITERATIONS
from bakery.paths import results_dir

CONFIG = {
    "inputs": ["results/stage2-nsga2/fronts.csv", "results/stage2-algorithms/fronts.csv",
               "results/stage2-nsga2/metrics.csv (elapsed_s)", "results/stage2-algorithms/snapshots.csv"],
    "algorithms": list(ALGORITHMS),
    "instances": ["BK15", "BK50"],
    "iterations": [50, 100, 200, 300],
    "scopes": {"R1": "seed 1 only; PF* from seed-1 fronts (paper setting)",
               "R2": "seeds 1-10; PF* from all fronts"},
    "normalisation": "min/max of each objective over all fronts of the scope and instance",
    "hv_reference_vector": [1.1, 1.1],
    "stats": {"scope": "R2", "omnibus": "Kruskal-Wallis over 5 algorithms",
              "pairwise": "Wilcoxon rank-sum (Mann-Whitney U), two-sided",
              "correction": "Holm over the 10 pairs of each (instance, iteration, indicator)",
              "indicators": ["RHA", "DPF_norm", "PDS", "MSF", "min_makespan", "min_oidt"]},
    "gmm": {"features": ["PDS", "MSF", "DPF_raw", "RHA"], "scaling": "StandardScaler",
            "pca_components": 2, "components": 3, "covariance_type": "full", "n_init": 20,
            "random_state": 0, "naming": "A/B/C by descending mean RHA",
            "runs": "pooled instances (paper) for R1 and R2; per instance for R1 and R2 (sensitivity)"},
}

# indicator -> True if larger is better
BETTER_HIGH = {"RHA": True, "DPF_norm": False, "DPF_raw": False, "PDS": False, "MSF": True,
               "min_makespan": False, "min_oidt": False}


def load_fronts() -> pd.DataFrame:
    a = pd.read_csv(results_dir("stage2-nsga2") / "fronts.csv")
    a.insert(1, "algorithm", "NSGA-II")
    b = pd.read_csv(results_dir("stage2-algorithms") / "fronts.csv")
    f = pd.concat([a, b], ignore_index=True)
    assert f.checker_valid.all()
    return f


def load_times() -> pd.DataFrame:
    a = pd.read_csv(results_dir("stage2-nsga2") / "metrics.csv")[["instance", "seed", "iteration", "elapsed_s"]]
    a.insert(1, "algorithm", "NSGA-II")
    b = pd.read_csv(results_dir("stage2-algorithms") / "snapshots.csv")[
        ["instance", "algorithm", "seed", "iteration", "elapsed_s"]]
    return pd.concat([a, b], ignore_index=True)


def indicators(sub: pd.DataFrame, scope: str) -> tuple[pd.DataFrame, dict]:
    """Indicators of every (algorithm, seed, iteration) front of one instance and scope."""
    pf_star = pareto_front(zip(sub.makespan, sub.oidt))
    lo = [float(sub.makespan.min()), float(sub.oidt.min())]
    hi = [float(sub.makespan.max()), float(sub.oidt.max())]
    star_n = normalise(pf_star, lo, hi)
    ref = CONFIG["hv_reference_vector"]
    rows = []
    for (algo, seed, it), g in sub.groupby(["algorithm", "seed", "iteration"]):
        pf = pareto_front(zip(g.makespan, g.oidt))
        rows.append({"scope": scope, "algorithm": algo, "seed": seed, "iteration": it,
                     "front_size": len(pf), "min_makespan": pf[0][0], "min_oidt": pf[-1][1],
                     "n_in_pf_star": len(set(pf) & set(pf_star)),
                     "PDS": pds(pf, pf_star), "MSF": msf(pf, pf_star),
                     "DPF_norm": dpf(normalise(pf, lo, hi), star_n), "DPF_raw": dpf(pf, pf_star),
                     "RHA": rha(normalise(pf, lo, hi), star_n, ref)})
    # who found each PF* point (any seed / iteration of the scope)
    found = {p: sorted({a for a, m, o in zip(sub.algorithm, sub.makespan, sub.oidt) if (m, o) == p})
             for p in pf_star}
    info = {"pf_star": pf_star, "pf_star_size": len(pf_star),
            "E1": pf_star[0], "E2": pf_star[-1],
            "E1_to_E2": [pf_star[-1][0] - pf_star[0][0], pf_star[-1][1] - pf_star[0][1]],
            "normalisation_lower": lo, "normalisation_upper": hi,
            "pf_star_found_by": [{"point": p, "algorithms": found[p]} for p in pf_star],
            "pf_star_points_per_algorithm": {a: sum(a in v for v in found.values()) for a in ALGORITHMS}}
    return pd.DataFrame(rows), info


def holm(pvals: list[float]) -> list[float]:
    order = np.argsort(pvals)
    m, adj, running = len(pvals), [0.0] * len(pvals), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        adj[i] = running
    return adj


def statistics(m: pd.DataFrame, inst: str) -> list[dict]:
    rows = []
    for it in CONFIG["iterations"]:
        g = m[m.iteration == it]
        for ind in CONFIG["stats"]["indicators"]:
            samples = {a: g[g.algorithm == a].sort_values("seed")[ind].to_numpy() for a in ALGORITHMS}
            allv = np.concatenate(list(samples.values()))
            kw_p = 1.0 if np.all(allv == allv[0]) else float(kruskal(*samples.values()).pvalue)
            pairs = list(combinations(ALGORITHMS, 2))
            raw = []
            for a, b in pairs:
                x, y = samples[a], samples[b]
                raw.append(1.0 if np.array_equal(np.sort(x), np.sort(y)) and np.all(x == x[0])
                           else float(mannwhitneyu(x, y, alternative="two-sided").pvalue))
            adj = holm(raw)
            sign = 1 if BETTER_HIGH[ind] else -1
            for (a, b), p, q in zip(pairs, raw, adj):
                diff = sign * (np.median(samples[a]) - np.median(samples[b]))
                rows.append({"instance": inst, "iteration": it, "indicator": ind,
                             "kruskal_p": kw_p, "a": a, "b": b,
                             "median_a": float(np.median(samples[a])), "median_b": float(np.median(samples[b])),
                             "better": a if diff > 0 else (b if diff < 0 else "tie"),
                             "p_raw": p, "p_holm": q})
    return rows


def gmm_clusters(points: pd.DataFrame, scope: str) -> tuple[pd.DataFrame, dict]:
    cfg = CONFIG["gmm"]
    X = StandardScaler().fit_transform(points[cfg["features"]].to_numpy())
    pca = PCA(n_components=cfg["pca_components"])
    Z = pca.fit_transform(X)
    gmm = GaussianMixture(n_components=cfg["components"], covariance_type=cfg["covariance_type"],
                          n_init=cfg["n_init"], random_state=cfg["random_state"]).fit(Z)
    raw = gmm.predict(Z)
    out = points.copy()
    out["scope"], out["PC1"], out["PC2"], out["gmm_raw"] = scope, Z[:, 0], Z[:, 1], raw
    rank = out.groupby("gmm_raw").RHA.mean().sort_values(ascending=False).index
    names = dict(zip(rank, "ABC"))
    out["cluster"] = out.gmm_raw.map(names)
    info = {"explained_variance_ratio": pca.explained_variance_ratio_.tolist(),
            "loadings": {f"PC{i + 1}": dict(zip(cfg["features"], pca.components_[i].tolist()))
                         for i in range(cfg["pca_components"])},
            "cluster_means": out.groupby("cluster")[cfg["features"]].mean().to_dict("index"),
            "counts_total": out.cluster.value_counts().sort_index().to_dict(),
            "counts_by_algorithm": pd.crosstab(out.algorithm, out.cluster).to_dict("index"),
            "counts_by_instance": pd.crosstab(out.instance, out.cluster).to_dict("index"),
            "counts_by_instance_algorithm": {
                inst: pd.crosstab(g.algorithm, g.cluster).to_dict("index") for inst, g in out.groupby("instance")}}
    return out.drop(columns="gmm_raw"), info


def table4_compare(m: pd.DataFrame, inst: str) -> list[dict]:
    """R1 PDS / MSF next to the paper's Table 4."""
    rows = []
    r1 = m[m.scope == "R1"]
    for algo in ALGORITHMS:
        for i, it in enumerate(TABLE4_ITERATIONS):
            row = r1[(r1.algorithm == algo) & (r1.iteration == it)].iloc[0]
            rows.append({"instance": inst, "algorithm": algo, "iteration": it,
                         "PDS": float(row.PDS), "PDS_paper": TABLE4[inst][algo]["PDS"][i],
                         "MSF": float(row.MSF), "MSF_paper": TABLE4[inst][algo]["MSF"][i]})
    return rows


if __name__ == "__main__":
    out = results_dir("stage2-reproduction-a")
    fronts = load_fronts()
    times = load_times()

    metric_tables, stats_rows, t4_rows, per_inst = [], [], [], {}
    for inst in CONFIG["instances"]:
        f = fronts[fronts.instance == inst]
        m1, info1 = indicators(f[f.seed == 1], "R1")
        m2, info2 = indicators(f, "R2")
        m = pd.concat([m1, m2], ignore_index=True)
        m.insert(0, "instance", inst)
        m = m.merge(times, on=["instance", "algorithm", "seed", "iteration"], how="left")
        metric_tables.append(m)
        stats_rows += statistics(m2.assign(instance=inst), inst)
        t4_rows += table4_compare(m, inst)

        fin = m2[m2.iteration == 300]
        per_inst[inst] = {
            "R1": info1, "R2": info2,
            "R2_by_algorithm_iteration": {
                a: {int(it): {c: {"mean": float(g[c].mean()), "median": float(g[c].median()),
                                  "std": float(g[c].std())}
                              for c in ("RHA", "DPF_norm", "DPF_raw", "PDS", "MSF", "front_size",
                                        "min_makespan", "min_oidt")}
                    for it, g in ga.groupby("iteration")}
                for a, ga in m2.groupby("algorithm")},
            "R2_rha300_rank": fin.groupby("algorithm").RHA.median().sort_values(ascending=False).index.tolist(),
            "R1_rha300_rank": m1[m1.iteration == 300].set_index("algorithm").RHA
                                .sort_values(ascending=False).index.tolist(),
            "paper": PAPER[inst],
        }
        print(f"{inst}: R1 PF* {info1['pf_star']} by {info1['pf_star_points_per_algorithm']}", flush=True)
        print(f"{inst}: R2 PF* {info2['pf_star']} by {info2['pf_star_points_per_algorithm']}", flush=True)
        print(f"{inst}: RHA@300 rank R1 {per_inst[inst]['R1_rha300_rank']} R2 {per_inst[inst]['R2_rha300_rank']}",
              flush=True)

    metrics = pd.concat(metric_tables, ignore_index=True)
    stats = pd.DataFrame(stats_rows)

    clusters, gmm_info = [], {}
    for scope in ("R1", "R2"):
        pts = metrics[metrics.scope == scope].reset_index(drop=True)
        runs = [(scope, pts)] + [(f"{scope}-{inst}", g.reset_index(drop=True))
                                 for inst, g in pts.groupby("instance")]
        for label, g in runs:
            c, info = gmm_clusters(g, scope)
            clusters.append(c.assign(gmm_run=label))
            gmm_info[label] = info
            print(f"GMM {label}: {info['counts_total']} by algorithm {info['counts_by_algorithm']}", flush=True)
    clusters = pd.concat(clusters, ignore_index=True)

    kw300 = stats[stats.iteration == 300].drop_duplicates(["instance", "indicator"])[
        ["instance", "indicator", "kruskal_p"]]
    sig300 = stats[(stats.iteration == 300) & (stats.p_holm < 0.05)][
        ["instance", "indicator", "a", "b", "better", "p_holm"]]
    print("Kruskal-Wallis @300:\n", kw300.to_string(index=False), flush=True)
    print("Holm-significant pairs @300:\n", sig300.to_string(index=False), flush=True)

    pf_rows = [{"instance": inst, "scope": scope, "makespan": p[0], "oidt": p[1],
                "algorithms": " ".join(d["algorithms"])}
               for inst, v in per_inst.items() for scope in ("R1", "R2")
               for p, d in zip(v[scope]["pf_star"], v[scope]["pf_star_found_by"])]

    save_csv(out / "metrics.csv", metrics)
    save_csv(out / "stats.csv", stats)
    save_csv(out / "clusters.csv", clusters)
    save_csv(out / "pf-star.csv", pd.DataFrame(pf_rows))
    save_csv(out / "table4.csv", pd.DataFrame(t4_rows))
    save_json(out / "summary.json", {"config": CONFIG, "instances": per_inst, "gmm": gmm_info,
                                     "kruskal_300": kw300.to_dict("records"),
                                     "holm_significant_300": sig300.to_dict("records"),
                                     "paper_findings": PAPER_FINDINGS})
    print(f"saved -> {out}")
