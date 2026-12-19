#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EcoSort - Genetic Algorithm Statistical Benchmark & Visualization Generator
=========================================================================
Executes the authoritative `static/js/algorithms/genetic-algorithm.js` engine
over 30 independent random seeds on the Kafrelsheikh University campus graph
(single source of truth, zero implementation drift) and generates:
  - docs/metrics/ga_benchmark.json
  - docs/metrics/ga_convergence_chart.png  (Tournament vs Roulette vs Greedy & Random)
  - docs/metrics/ga_placement_chart.png    (Binary GA Optimal Placement for K=1..5)
"""
import json
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "docs" / "metrics"


NODE_RUNNER = r"""
const path = require('path');
const root = process.argv[1];
const trials = Number(process.argv[2] || 30);
const generations = Number(process.argv[3] || 80);

const { CampusGraph } = require(path.join(root, 'static/js/data/campus-graph.js'));
const { DijkstraAlgorithm } = require(path.join(root, 'static/js/algorithms/dijkstra.js'));
global.DijkstraAlgorithm = DijkstraAlgorithm;
const { GeneticAlgorithm } = require(path.join(root, 'static/js/algorithms/genetic-algorithm.js'));

const graph = new CampusGraph();

function runTspExperiment(selectionMethod) {
    const bestDistances = [];
    const execTimes = [];
    const curves = [];
    let greedyDist = 0;
    let randomSum = 0;
    let bestOverall = null;

    for (let t = 0; t < trials; t++) {
        const res = GeneticAlgorithm.optimizeCollectorRoute(graph, {
            depotId: 'gate',
            scope: 'all_campus',
            populationSize: 50,
            generations,
            crossoverRate: 0.85,
            mutationRate: 0.22,
            selectionMethod,
            elitismCount: 2,
            returnToDepot: true,
            seed: 1000 + t * 37
        });
        bestDistances.push(res.bestDistance);
        execTimes.push(res.executionTimeMs);
        curves.push(res.convergenceHistory.map(h => h.bestDistance));
        greedyDist = res.greedyDistance;
        randomSum += res.randomAvgDistance;
        if (!bestOverall || res.bestDistance < bestOverall.bestDistance) {
            bestOverall = res;
        }
    }

    return {
        selectionMethod,
        trials,
        generations,
        bestDistances,
        greedyDistance: greedyDist,
        randomAvgDistance: Number((randomSum / trials).toFixed(1)),
        meanExecMs: Number((execTimes.reduce((a, b) => a + b, 0) / trials).toFixed(2)),
        curves,
        bestTourStops: bestOverall.tourStops,
        bestTourDistance: bestOverall.bestDistance
    };
}

const tspTournament = runTspExperiment('tournament');
const tspRoulette = runTspExperiment('roulette');

const placementSweep = [];
for (let k = 1; k <= 5; k++) {
    let bestWalks = [];
    let randWalks = [];
    let bestNodes = [];
    let bestChrom = [];
    let minWalk = Infinity;

    for (let t = 0; t < trials; t++) {
        const res = GeneticAlgorithm.optimizeBinPlacement(graph, k, {
            populationSize: 40,
            generations: 50,
            mutationRate: 0.25,
            selectionMethod: 'tournament',
            elitismCount: 2,
            seed: 5000 + k * 100 + t * 19
        });
        bestWalks.push(res.bestAvgWalkMeters);
        randWalks.push(res.randomAvgWalkMeters);
        if (res.bestAvgWalkMeters < minWalk) {
            minWalk = res.bestAvgWalkMeters;
            bestNodes = res.selectedNodes.map(n => n.nameEn);
            bestChrom = res.bestChromosome;
        }
    }

    placementSweep.push({
        k,
        gaMeanWalk: Number((bestWalks.reduce((a, b) => a + b, 0) / trials).toFixed(1)),
        gaBestWalk: Number(minWalk.toFixed(1)),
        randomMeanWalk: Number((randWalks.reduce((a, b) => a + b, 0) / trials).toFixed(1)),
        bestNodes,
        bestChromosome: bestChrom
    });
}

console.log(JSON.stringify({ tspTournament, tspRoulette, placementSweep }));
"""


def plot_convergence(data: dict, out_path: Path) -> None:
    t_curves = np.array(data["tspTournament"]["curves"], dtype=float)
    r_curves = np.array(data["tspRoulette"]["curves"], dtype=float)
    gens = np.arange(t_curves.shape[1])

    t_mean, t_std = t_curves.mean(axis=0), t_curves.std(axis=0)
    r_mean, r_std = r_curves.mean(axis=0), r_curves.std(axis=0)
    greedy = data["tspTournament"]["greedyDistance"]
    rand_mean = data["tspTournament"]["randomAvgDistance"]

    fig, ax = plt.subplots(figsize=(10.5, 5.5))
    ax.plot(gens, t_mean, color="#059669", linewidth=2.5, label=f"GA Tournament (k=3) — Mean {t_mean[-1]:.0f} m")
    ax.fill_between(gens, t_mean - t_std, t_mean + t_std, color="#059669", alpha=0.15)

    ax.plot(gens, r_mean, color="#2563eb", linewidth=2.2, label=f"GA Roulette Wheel — Mean {r_mean[-1]:.0f} m")
    ax.fill_between(gens, r_mean - r_std, r_mean + r_std, color="#2563eb", alpha=0.12)

    ax.axhline(greedy, color="#d97706", linestyle="--", linewidth=1.8, label=f"Greedy Nearest-Neighbor ({greedy} m)")
    ax.axhline(rand_mean, color="#dc2626", linestyle=":", linewidth=1.8, label=f"Random Tour Mean ({rand_mean:.0f} m)")

    ax.set_title("EcoSort Campus Collector TSP (12 Faculties): GA Convergence Across 30 Seeds", fontsize=12.5, fontweight="bold")
    ax.set_xlabel("Generation", fontsize=11, fontweight="bold")
    ax.set_ylabel("Total Collector Tour Distance (meters)", fontsize=11, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=9.5)

    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close()


def plot_placement(data: dict, out_path: Path) -> None:
    sweep = data["placementSweep"]
    ks = [s["k"] for s in sweep]
    ga_vals = [s["gaMeanWalk"] for s in sweep]
    rand_vals = [s["randomMeanWalk"] for s in sweep]

    x = np.arange(len(ks))
    width = 0.34

    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    b1 = ax.bar(x - width / 2, rand_vals, width, label="Random Placement", color="#94a3b8")
    b2 = ax.bar(x + width / 2, ga_vals, width, label="Binary GA Optimal Placement", color="#059669")

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 4, f"{h:.0f}m", ha="center", va="bottom", fontsize=9, fontweight="bold")

    ax.set_title("Optimal Campus Recycling Station Placement (Binary Chromosome GA, 30 Seeds)", fontsize=12, fontweight="bold")
    ax.set_xlabel("Number of New Smart Stations Installed (K)", fontsize=11, fontweight="bold")
    ax.set_ylabel("Demand-Weighted Avg Student Walk (meters)", fontsize=11, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([f"K = {k}" for k in ks], fontsize=10, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(fontsize=10)

    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close()


def main() -> None:
    proc = subprocess.run(
        ["node", "-e", NODE_RUNNER, str(ROOT_DIR), "30", "80"],
        capture_output=True,
        text=True,
        check=True,
    )
    raw = json.loads(proc.stdout)

    t_arr = np.array(raw["tspTournament"]["bestDistances"], dtype=float)
    r_arr = np.array(raw["tspRoulette"]["bestDistances"], dtype=float)

    summary = {
        "trials": 30,
        "generations": 80,
        "tsp_12_faculties": {
            "random_mean_m": raw["tspTournament"]["randomAvgDistance"],
            "greedy_nn_m": raw["tspTournament"]["greedyDistance"],
            "ga_tournament": {
                "mean_m": round(float(t_arr.mean()), 1),
                "std_m": round(float(t_arr.std()), 1),
                "best_m": int(t_arr.min()),
                "mean_exec_ms": raw["tspTournament"]["meanExecMs"],
                "best_tour": raw["tspTournament"]["bestTourStops"],
            },
            "ga_roulette": {
                "mean_m": round(float(r_arr.mean()), 1),
                "std_m": round(float(r_arr.std()), 1),
                "best_m": int(r_arr.min()),
                "mean_exec_ms": raw["tspRoulette"]["meanExecMs"],
                "best_tour": raw["tspRoulette"]["bestTourStops"],
            },
        },
        "binary_bin_placement": raw["placementSweep"],
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUT_DIR / "ga_benchmark.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[Saved] {json_path}")

    conv_path = OUT_DIR / "ga_convergence_chart.png"
    plot_convergence(raw, conv_path)
    print(f"[Saved] {conv_path}")

    place_path = OUT_DIR / "ga_placement_chart.png"
    plot_placement(raw, place_path)
    print(f"[Saved] {place_path}")

    print(json.dumps(summary["tsp_12_faculties"], indent=2))
    for row in summary["binary_bin_placement"]:
        print(f"  Placement K={row['k']}: Random={row['randomMeanWalk']}m -> GA={row['gaMeanWalk']}m (Best={row['gaBestWalk']}m) {row['bestNodes']}")


if __name__ == "__main__":
    main()
