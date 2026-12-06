"""
Reproducing Levin et al. (2024) algotype clustering and testing the directional-bias hypothesis.

Uses the original cell classes from cell_research/modules/multithread/ and compares:
1. Original paper's chimeric sorting mixes (both true multithreading and discrete-event scheduler).
2. No-sorting directional bias random-walk experiments (hard and slight left bias).
3. Directional-bias controlled sorting experiments (left-only / right-biased / balanced Bubble
   mixed with Insertion, Selection, and each other).
Also measures spatial density profiles P(algotype A at index i) to distinguish left-right drift
from edges-vs-center (active-vs-passive) segregation.
"""

import os
import sys
import time
import random
import threading
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cell_research")
sys.path.insert(0, REPO_DIR)

from modules.multithread.BubbleSortCell import BubbleSortCell
from modules.multithread.InsertionSortCell import InsertionSortCell
from modules.multithread.SelectionSortCell import SelectionSortCell
from modules.multithread.CellGroup import CellGroup, GroupStatus
from modules.multithread.MultiThreadCell import MultiThreadCell, CellStatus
from modules.multithread.StatusProbe import StatusProbe


class BiasedBubbleSortCell(BubbleSortCell):
    """BubbleSortCell with configurable probability of checking right vs left neighbor.
    p_right=0.5 is identical to original BubbleSortCell.
    p_right=0.0 is strictly left-biased (only looks at left neighbor).
    """
    def __init__(self, *args, p_right=0.5, **kwargs):
        super().__init__(*args, **kwargs)
        self.p_right = p_right

    def move(self):
        self.lock.acquire()
        self.with_lock = True
        if self.group.status == GroupStatus.SLEEP and self.status != CellStatus.MOVING:
            self.status = CellStatus.SLEEP
        if self.should_move():
            self.status_probe.record_compare_and_swap()
        check_right = random.random() < self.p_right
        if check_right:
            target_position = (self.current_position[0] + self.cell_vision, self.current_position[1])
        else:
            target_position = (self.current_position[0] - self.cell_vision, self.current_position[1])
        if self.should_move_to(target_position, check_right):
            self.swap(target_position)
        self.lock.release()
        self.with_lock = False


class NoSortBiasedCell(MultiThreadCell):
    """Cell with NO sorting logic — swaps left with probability p_left or right with (1 - p_left)."""
    def __init__(self, *args, p_left=0.5, label=1, **kwargs):
        super().__init__(*args, **kwargs)
        self.p_left = p_left
        self.cell_type = "Bubble"
        self.label = label
        self.cell_vision = 1

    def move(self):
        self.lock.acquire()
        go_left = random.random() < self.p_left
        cur = self.current_position[0]
        target_x = cur - 1 if go_left else cur + 1
        if self.left_boundary[0] <= target_x <= self.right_boundary[0]:
            self.swap((target_x, self.current_position[1]))
        self.lock.release()


def aggregation_value(type_seq):
    """Exact metric from paper (eq. on p. 10) and analysis/cell_type_aggregation_analysis.py."""
    n = len(type_seq)
    matches = sum(1 for i in range(n - 1) if type_seq[i] == type_seq[i + 1])
    return matches / n


def sortedness_pct(val_seq):
    n = len(val_seq)
    ok = 1 + sum(1 for i in range(1, n) if val_seq[i] >= val_seq[i - 1])
    return 100.0 * ok / n


def pos_stats(type_seq, label_a, label_b):
    pos_a = [i for i, t in enumerate(type_seq) if t == label_a]
    pos_b = [i for i, t in enumerate(type_seq) if t == label_b]
    return float(np.mean(pos_a)), float(np.mean(pos_b)), float(np.std(pos_a)), float(np.std(pos_b))


def make_cell(spec, idx, val, lock, cells, lb, rb, probe, label):
    common = dict(
        disable_visualization=True,
        swapping_count=[0],
        export_steps=[],
        label=label,
    )
    if spec == "Bubble":
        return BubbleSortCell(idx + 1, val, lock, (idx, 1), cells, lb, rb, probe, **common)
    elif spec == "Insertion":
        return InsertionSortCell(idx + 1, val, lock, (idx, 1), cells, lb, rb, probe, **common)
    elif spec == "Selection":
        return SelectionSortCell(idx + 1, val, lock, (idx, 1), cells, lb, rb, probe, **common)
    elif spec == "BubbleLeft":
        return BiasedBubbleSortCell(idx + 1, val, lock, (idx, 1), cells, lb, rb, probe, p_right=0.0, **common)
    elif spec == "BubbleRight":
        return BiasedBubbleSortCell(idx + 1, val, lock, (idx, 1), cells, lb, rb, probe, p_right=1.0, **common)
    elif spec.startswith("BubbleP"):
        p_right = float(spec[len("BubbleP"):])
        return BiasedBubbleSortCell(idx + 1, val, lock, (idx, 1), cells, lb, rb, probe, p_right=p_right, **common)
    else:
        raise ValueError(f"Unknown spec: {spec}")


def is_sorted(cells):
    for i in range(1, len(cells)):
        if cells[i].value < cells[i - 1].value:
            return False
    return True


def _sorting_worker(args):
    specs, n, duplicates, multithreaded, max_ticks, seed = args
    random.seed(seed)
    np.random.seed(seed)

    k = len(specs)
    per_type = n // k
    actual_n = per_type * k
    if duplicates:
        vals = [v for v in range(10) for _ in range(actual_n // 10)]
    else:
        vals = list(range(actual_n))
    random.shuffle(vals)

    type_indices = []
    for idx_t in range(k):
        type_indices.extend([idx_t] * per_type)
    random.shuffle(type_indices)

    lock = threading.Lock()
    probe = StatusProbe()
    cells = []
    lb, rb = (0, 1), (actual_n - 1, 1)
    for i, (v, ti) in enumerate(zip(vals, type_indices)):
        c = make_cell(specs[ti], i, v, lock, cells, lb, rb, probe, label=ti + 1)
        cells.append(c)
    grp = CellGroup(cells, cells, 0, lb, rb, GroupStatus.ACTIVE, lock, 10**9, 10**9)
    for c in cells:
        c.group = grp

    init_vals, init_types = cells[0].take_snapshot()
    probe.record_sorting_step(init_vals)
    probe.record_cell_type(init_types)

    if multithreaded:
        with lock:
            for c in cells:
                c.start()
        t_start = time.time()
        while not is_sorted(cells):
            time.sleep(0.0005)
            if time.time() - t_start > 30:
                break
        with lock:
            for c in cells:
                c.status = CellStatus.INACTIVE
        for c in cells:
            c.join(timeout=2.0)
    else:
        ticks = 0
        while not is_sorted(cells) and ticks < max_ticks:
            random.choice(cells).move()
            ticks += 1

    snaps = probe.cell_types
    m = len(snaps)
    aggs = np.zeros(101)
    sorts = np.zeros(101)
    mean_pos_0 = np.zeros(101) if k == 2 else None
    mean_pos_1 = np.zeros(101) if k == 2 else None
    std_pos_0 = np.zeros(101) if k == 2 else None
    std_pos_1 = np.zeros(101) if k == 2 else None
    # Save type indicator of label 1 across all 101 checkpoints for spatial density
    density_0 = np.zeros((101, actual_n), dtype=np.float32) if k == 2 else None

    for pct in range(101):
        idx = int((m - 1) * pct / 100.0)
        snap = snaps[idx]
        t_seq = [row[1] for row in snap]
        v_seq = [row[2] for row in snap]
        aggs[pct] = aggregation_value(t_seq)
        sorts[pct] = sortedness_pct(v_seq)
        if k == 2:
            ma, mb, sa, sb = pos_stats(t_seq, 1, 2)
            mean_pos_0[pct] = ma
            mean_pos_1[pct] = mb
            std_pos_0[pct] = sa
            std_pos_1[pct] = sb
            density_0[pct] = [1.0 if t == 1 else 0.0 for t in t_seq]

    all_aggs = [aggregation_value([row[1] for row in s]) for s in snaps]
    return {
        "n_swaps": m - 1,
        "sorted": is_sorted(cells),
        "aggs": aggs,
        "sorts": sorts,
        "per_run_max_agg": float(max(all_aggs)),
        "final_agg": float(all_aggs[-1]),
        "mean_pos_0": mean_pos_0,
        "mean_pos_1": mean_pos_1,
        "std_pos_0": std_pos_0,
        "std_pos_1": std_pos_1,
        "density_0": density_0,
    }


def _nosort_worker(args):
    p_left_a, p_left_b, n, n_swaps, seed = args
    random.seed(seed)
    np.random.seed(seed)

    per_type = n // 2
    type_indices = [0] * per_type + [1] * per_type
    random.shuffle(type_indices)

    lock = threading.Lock()
    probe = StatusProbe()
    cells = []
    lb, rb = (0, 1), (n - 1, 1)
    for i, ti in enumerate(type_indices):
        p_l = p_left_a if ti == 0 else p_left_b
        c = NoSortBiasedCell(i + 1, i, lock, (i, 1), cells, lb, rb, probe, p_left=p_l, label=ti + 1,
                             disable_visualization=True, swapping_count=[0], export_steps=[])
        cells.append(c)
    grp = CellGroup(cells, cells, 0, lb, rb, GroupStatus.ACTIVE, lock, 10**9, 10**9)
    for c in cells:
        c.group = grp

    _, init_types = cells[0].take_snapshot()
    probe.record_cell_type(init_types)

    while probe.swap_count < n_swaps:
        random.choice(cells).move()

    snaps = probe.cell_types
    m = len(snaps)
    aggs = np.zeros(101)
    mean_pos_a = np.zeros(101)
    mean_pos_b = np.zeros(101)
    for pct in range(101):
        idx = int((m - 1) * pct / 100.0)
        t_seq = [row[1] for row in snaps[idx]]
        aggs[pct] = aggregation_value(t_seq)
        ma, mb, _, _ = pos_stats(t_seq, 1, 2)
        mean_pos_a[pct] = ma
        mean_pos_b[pct] = mb

    return {"aggs": aggs, "mean_pos_a": mean_pos_a, "mean_pos_b": mean_pos_b}


def run_batch(label, specs, trials=100, n=100, duplicates=False, multithreaded=False, pool=None, seed_base=1000):
    t0 = time.time()
    tasks = [(specs, n, duplicates, multithreaded, 3_000_000, seed_base + i) for i in range(trials)]
    if multithreaded or pool is None:
        results = [_sorting_worker(t) for t in tasks]
    else:
        results = list(pool.map(_sorting_worker, tasks))
    dt = time.time() - t0

    agg_mat = np.array([r["aggs"] for r in results])
    mean_agg = agg_mat.mean(axis=0)
    std_agg = agg_mat.std(axis=0)
    peak_curve_idx = int(np.argmax(mean_agg))
    peak_curve_val = float(mean_agg[peak_curve_idx])
    per_run_max = np.array([r["per_run_max_agg"] for r in results])
    swaps = np.array([r["n_swaps"] for r in results])
    all_sorted = all(r["sorted"] for r in results)

    extra = ""
    pos_diff = None
    std_diff = None
    density_at_peak = None
    if len(specs) == 2:
        p0 = np.array([r["mean_pos_0"] for r in results]).mean(axis=0)
        p1 = np.array([r["mean_pos_1"] for r in results]).mean(axis=0)
        s0 = np.array([r["std_pos_0"] for r in results]).mean(axis=0)
        s1 = np.array([r["std_pos_1"] for r in results]).mean(axis=0)
        pos_diff = p0 - p1
        std_diff = s0 - s1
        dens = np.array([r["density_0"] for r in results]).mean(axis=0)  # (101, N)
        density_at_peak = dens[peak_curve_idx]
        max_shift_idx = int(np.argmax(np.abs(pos_diff)))
        max_std_idx = int(np.argmax(np.abs(std_diff)))
        extra = (
            f" | Δmean={pos_diff[max_shift_idx]:+5.1f}@{max_shift_idx:2d}%"
            f" | Δstd={std_diff[max_std_idx]:+4.1f}@{max_std_idx:2d}%"
        )

    print(
        f"{label:40s} | n={trials:3d} ({dt:4.1f}s) | swaps={swaps.mean():6.1f} | "
        f"peak={peak_curve_val:.3f}@{peak_curve_idx:3d}% | "
        f"run_max={per_run_max.mean():.3f}±{per_run_max.std():.3f} | "
        f"end={mean_agg[-1]:.3f}{extra} | ok={all_sorted}"
    )
    return {
        "label": label,
        "specs": specs,
        "mean_agg": mean_agg,
        "std_agg": std_agg,
        "mean_sort": np.array([r["sorts"] for r in results]).mean(axis=0),
        "per_run_max_mean": float(per_run_max.mean()),
        "per_run_max_std": float(per_run_max.std()),
        "peak_curve_val": peak_curve_val,
        "peak_curve_idx": peak_curve_idx,
        "swaps_mean": float(swaps.mean()),
        "pos_diff": pos_diff,
        "std_diff": std_diff,
        "density_at_peak": density_at_peak,
    }


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    os.makedirs(out_dir, exist_ok=True)

    with ProcessPoolExecutor(max_workers=16) as pool:
        print("=" * 130)
        print("PART 1: REPRODUCING PAPER'S ALGOTYPE CLUSTERING (N=100 cells, 100 trials, discrete-event scheduler)")
        print("=" * 130)
        repro = {}
        repro["BS"] = run_batch("Bubble + Selection (unique)", ["Bubble", "Selection"], pool=pool, seed_base=1000)
        repro["BI"] = run_batch("Bubble + Insertion (unique)", ["Bubble", "Insertion"], pool=pool, seed_base=2000)
        repro["SI"] = run_batch("Selection + Insertion (unique)", ["Selection", "Insertion"], pool=pool, seed_base=3000)
        repro["BSI"] = run_batch("Bubble + Selection + Insertion", ["Bubble", "Selection", "Insertion"], n=99, pool=pool, seed_base=4000)
        repro["BB_ctrl"] = run_batch("Control: Bubble + Bubble", ["Bubble", "Bubble"], pool=pool, seed_base=5000)
        repro["II_ctrl"] = run_batch("Control: Insertion + Insertion", ["Insertion", "Insertion"], pool=pool, seed_base=6000)
        repro["SS_ctrl"] = run_batch("Control: Selection + Selection", ["Selection", "Selection"], pool=pool, seed_base=7000)

        print("\n--- With duplicate values (10 values x 10 copies, paper p. 14) ---")
        repro["BS_dup"] = run_batch("Bubble + Selection (dup)", ["Bubble", "Selection"], duplicates=True, pool=pool, seed_base=8000)
        repro["BI_dup"] = run_batch("Bubble + Insertion (dup)", ["Bubble", "Insertion"], duplicates=True, pool=pool, seed_base=9000)
        repro["SI_dup"] = run_batch("Selection + Insertion (dup)", ["Selection", "Insertion"], duplicates=True, pool=pool, seed_base=10000)

        print("\n" + "=" * 130)
        print("PART 2: USER EXPERIMENT A — NO SORTING, PURE DIRECTIONAL BIAS (N=100, 2500 swaps, 100 trials)")
        print("=" * 130)
        nosort_configs = [
            ("A: pL=1.0 vs B: pL=0.5 (hard left)", 1.0, 0.5),
            ("A: pL=0.7 vs B: pL=0.5 (mod left)", 0.7, 0.5),
            ("A: pL=0.6 vs B: pL=0.5 (mild left)", 0.6, 0.5),
            ("A: pL=0.55 vs B: pL=0.5 (slight left)", 0.55, 0.5),
            ("A: pL=0.5 vs B: pL=0.5 (control)", 0.5, 0.5),
        ]
        nosort_res = {}
        for idx_c, (name, pa, pb) in enumerate(nosort_configs):
            t0 = time.time()
            tasks = [(pa, pb, 100, 2500, 20000 + idx_c * 200 + i) for i in range(100)]
            trials_out = list(pool.map(_nosort_worker, tasks))
            dt = time.time() - t0
            agg_m = np.array([r["aggs"] for r in trials_out]).mean(axis=0)
            agg_s = np.array([r["aggs"] for r in trials_out]).std(axis=0)
            pos_a = np.array([r["mean_pos_a"] for r in trials_out]).mean(axis=0)
            pos_b = np.array([r["mean_pos_b"] for r in trials_out]).mean(axis=0)
            nosort_res[name] = (agg_m, agg_s, pos_a, pos_b)
            print(
                f"{name:40s} | ({dt:4.1f}s) | agg: {agg_m[0]:.3f} -> {agg_m[-1]:.3f}±{agg_s[-1]:.3f} | "
                f"end mean_pos: A={pos_a[-1]:5.1f}, B={pos_b[-1]:5.1f} (Δ={pos_a[-1]-pos_b[-1]:+5.1f})"
            )

        print("\n" + "=" * 130)
        print("PART 3: USER EXPERIMENT B — LEFT-BIASED BUBBLE & DIRECTIONAL CONTROLS WITH SORTING (100 trials)")
        print("=" * 130)
        bias_res = {}
        bias_res["BL_I"] = run_batch("BubbleLeft(pR=0) + Insertion (uniq)", ["BubbleLeft", "Insertion"], pool=pool, seed_base=30000)
        bias_res["BL_I_dup"] = run_batch("BubbleLeft(pR=0) + Insertion (dup)", ["BubbleLeft", "Insertion"], duplicates=True, pool=pool, seed_base=31000)
        bias_res["BR9_I"] = run_batch("BubbleRight(pR=0.9) + Insertion", ["BubbleP0.9", "Insertion"], pool=pool, seed_base=32000)
        bias_res["BL_B"] = run_batch("BubbleLeft(pR=0) + Bubble(pR=0.5)", ["BubbleLeft", "Bubble"], pool=pool, seed_base=33000)
        bias_res["BL_B_dup"] = run_batch("BubbleLeft + Bubble (dup)", ["BubbleLeft", "Bubble"], duplicates=True, pool=pool, seed_base=34000)
        bias_res["BL1_BR9"] = run_batch("Bubble(pR=0.1) + Bubble(pR=0.9)", ["BubbleP0.1", "BubbleP0.9"], pool=pool, seed_base=35000)
        bias_res["BL1_BR9_dup"] = run_batch("Bubble(pR=0.1) + Bubble(pR=0.9) (dup)", ["BubbleP0.1", "BubbleP0.9"], duplicates=True, pool=pool, seed_base=36000)
        bias_res["BL_S"] = run_batch("BubbleLeft(pR=0) + Selection", ["BubbleLeft", "Selection"], pool=pool, seed_base=37000)
        bias_res["BR9_S"] = run_batch("BubbleRight(pR=0.9) + Selection", ["BubbleP0.9", "Selection"], pool=pool, seed_base=38000)
        bias_res["BL_BL_ctrl"] = run_batch("Control: BubbleLeft + BubbleLeft", ["BubbleLeft", "BubbleLeft"], pool=pool, seed_base=39000)

    print("\n" + "=" * 130)
    print("PART 1B: VALIDATION WITH TRUE OS MULTITHREADING (exact original cell_research threads, 5 trials each)")
    print("=" * 130)
    mt_res = {}
    mt_res["BS"] = run_batch("MT: Bubble + Selection", ["Bubble", "Selection"], trials=5, multithreaded=True, seed_base=50000)
    mt_res["BI"] = run_batch("MT: Bubble + Insertion", ["Bubble", "Insertion"], trials=5, multithreaded=True, seed_base=51000)
    mt_res["BL_I"] = run_batch("MT: BubbleLeft + Insertion", ["BubbleLeft", "Insertion"], trials=5, multithreaded=True, seed_base=52000)

    # ---------- PLOTS ----------
    x = np.arange(101)
    slots = np.arange(100)

    # Figure 1: Reproduction of paper's Fig 8A + spatial density profile at peak aggregation!
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5))
    pairs = [("BS", "Bubble + Selection"), ("BI", "Bubble + Insertion"), ("SI", "Selection + Insertion")]
    for col, (key, title) in enumerate(pairs):
        r = repro[key]
        ax = axes[0, col]
        ax.plot(x, r["mean_agg"], color="tab:red", lw=2.5, label="Chimeric mix (n=100)")
        ax.fill_between(x, r["mean_agg"] - r["std_agg"], r["mean_agg"] + r["std_agg"], color="tab:red", alpha=0.15)
        ax.plot(x, repro["BB_ctrl"]["mean_agg"], color="gray", ls="--", lw=1.5, label="Control (same algotype)")
        if key in mt_res:
            ax.plot(x, mt_res[key]["mean_agg"], color="black", ls=":", lw=1.8, label="True OS threads (n=5)")
        ax.set_title(title, fontsize=12, fontweight="bold")
        ax.set_xlabel("Sorting progress (%)")
        ax.set_ylabel("Aggregation Value" if col == 0 else "")
        ax.set_ylim(0.4, 0.78)
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8, loc="upper right")

        ax2 = axes[1, col]
        ax2.axhline(0.5, color="gray", ls="--", lw=1)
        ax2.plot(slots, r["density_at_peak"], color="tab:purple", lw=2.2, label=f"P({r['specs'][0]} at slot i)")
        ax2.fill_between(slots, 0.5, r["density_at_peak"], color="tab:purple", alpha=0.2)
        ax2.set_xlabel("Array position (0 = left, 99 = right)")
        ax2.set_ylabel("Fraction of Type A" if col == 0 else "")
        ax2.set_title(f"Spatial density at peak ({r['peak_curve_idx']}%)", fontsize=10.5)
        ax2.set_ylim(0.0, 1.0)
        ax2.grid(alpha=0.25)
        ax2.legend(fontsize=8.5, loc="upper right")
    fig.suptitle("Reproducing Levin et al. (2024): Aggregation Curves & Where Each Algotype Actually Clusters", fontsize=13.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig1_repro_and_spatial_density.png"), dpi=160)
    plt.close(fig)

    # Figure 2: User Experiment A — No sorting, pure directional bias
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.8))
    colors = ["tab:red", "tab:orange", "tab:green", "tab:blue", "gray"]
    for (name, (agg_m, agg_s, pos_a, pos_b)), c in zip(nosort_res.items(), colors):
        steps = x * 25
        ax1.plot(steps, agg_m, lw=2.2, color=c, label=name)
        ax1.fill_between(steps, agg_m - agg_s, agg_m + agg_s, color=c, alpha=0.1)
        ax2.plot(steps, pos_a - pos_b, lw=2.2, color=c, label=name)
    ax1.set_title("No Sorting: Aggregation Value vs. Swaps", fontsize=11.5, fontweight="bold")
    ax1.set_xlabel("Swaps")
    ax1.set_ylabel("Aggregation Value")
    ax1.set_ylim(0.45, 1.02)
    ax1.grid(alpha=0.25)
    ax1.legend(fontsize=8.5, loc="lower right")

    ax2.axhline(0, color="black", ls=":", lw=1)
    ax2.set_title("No Sorting: Mean Position Difference (A − B)", fontsize=11.5, fontweight="bold")
    ax2.set_xlabel("Swaps")
    ax2.set_ylabel("Mean pos(A) − Mean pos(B)\n(−50 = full segregation: A left, B right)")
    ax2.set_ylim(-52, 5)
    ax2.grid(alpha=0.25)
    ax2.legend(fontsize=8.5, loc="lower left")
    fig.suptitle("Experiment A: Pure Directional Bias Without Any Sorting Rules (N=100, 100 trials)", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig2_nosort_bias.png"), dpi=160)
    plt.close(fig)

    # Figure 3: User Experiment B — Directional Bias WITH Sorting (Aggregation + Spatial Density at Peak)
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))

    # Top-left: Bubble variants + Insertion (Aggregation)
    ax = axes[0, 0]
    for key, label, col, ls in [
        ("BI", "Bubble(pR=0.5, balanced) + Insertion [orig]", "tab:red", "-"),
        ("BL_I", "Bubble(pR=0.0, left-only) + Insertion", "tab:blue", "-"),
        ("BR9_I", "Bubble(pR=0.9, right-biased) + Insertion", "tab:orange", "-"),
        ("BB_ctrl", "Control: Bubble + Bubble", "gray", "--"),
    ]:
        r = repro[key] if key in repro else bias_res[key]
        ax.plot(x, r["mean_agg"], lw=2.3, color=col, ls=ls, label=label)
        ax.fill_between(x, r["mean_agg"] - r["std_agg"], r["mean_agg"] + r["std_agg"], color=col, alpha=0.1)
    ax.set_title("Bubble Variants + Insertion: Aggregation", fontsize=11.5, fontweight="bold")
    ax.set_xlabel("Sorting progress (%)")
    ax.set_ylabel("Aggregation Value")
    ax.set_ylim(0.45, 0.85)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8.5)

    # Bottom-left: Spatial density at peak for Bubble variants + Insertion
    ax = axes[1, 0]
    ax.axhline(0.5, color="gray", ls="--", lw=1)
    for key, label, col in [
        ("BI", "P(Bubble balanced) at peak", "tab:red"),
        ("BL_I", "P(Bubble left-only) at peak", "tab:blue"),
        ("BR9_I", "P(Bubble right-biased) at peak", "tab:orange"),
    ]:
        r = repro[key] if key in repro else bias_res[key]
        ax.plot(slots, r["density_at_peak"], lw=2.2, color=col, label=f"{label} ({r['peak_curve_idx']}%)")
    ax.set_title("Spatial Density Along Array at Peak Aggregation", fontsize=11.5, fontweight="bold")
    ax.set_xlabel("Array position (0 = left, 99 = right)")
    ax.set_ylabel("Fraction of Bubble cells at slot i")
    ax.set_ylim(0.0, 1.0)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8.5)

    # Top-right: Pure Bubble directional bias WITH sorting (same algorithm!)
    ax = axes[0, 1]
    for key, label, col, ls in [
        ("BL1_BR9", "Bubble(pR=0.1) + Bubble(pR=0.9)", "tab:purple", "-"),
        ("BL_B", "Bubble(pR=0.0) + Bubble(pR=0.5)", "tab:green", "-"),
        ("BL_S", "Bubble(pR=0.0) + Selection", "tab:cyan", "-"),
        ("BR9_S", "Bubble(pR=0.9) + Selection", "tab:brown", "-"),
        ("BL_BL_ctrl", "Control: Bubble(pR=0.0) + Bubble(pR=0.0)", "gray", "--"),
    ]:
        r = bias_res[key]
        ax.plot(x, r["mean_agg"], lw=2.3, color=col, ls=ls, label=label)
        ax.fill_between(x, r["mean_agg"] - r["std_agg"], r["mean_agg"] + r["std_agg"], color=col, alpha=0.1)
    ax.set_title("Pure Directional Bias Inside Sorting: Aggregation", fontsize=11.5, fontweight="bold")
    ax.set_xlabel("Sorting progress (%)")
    ax.set_ylim(0.45, 0.85)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8.5)

    # Bottom-right: Spatial density at peak for pure Bubble directional bias & Selection
    ax = axes[1, 1]
    ax.axhline(0.5, color="gray", ls="--", lw=1)
    for key, label, col in [
        ("BL1_BR9", "P(Bubble pR=0.1) vs pR=0.9", "tab:purple"),
        ("BL_B", "P(Bubble pR=0.0) vs pR=0.5", "tab:green"),
        ("BL_S", "P(Bubble pR=0.0) vs Selection", "tab:cyan"),
        ("BR9_S", "P(Bubble pR=0.9) vs Selection", "tab:brown"),
    ]:
        r = bias_res[key]
        ax.plot(slots, r["density_at_peak"], lw=2.2, color=col, label=f"{label} ({r['peak_curve_idx']}%)")
    ax.set_title("Spatial Density Along Array at Peak Aggregation", fontsize=11.5, fontweight="bold")
    ax.set_xlabel("Array position (0 = left, 99 = right)")
    ax.set_ylabel("Fraction of Type A cells at slot i")
    ax.set_ylim(0.0, 1.0)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8.5)

    fig.suptitle("Experiment B: Testing Directional Bias Inside Sorting (N=100, 100 trials)", fontsize=13.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig3_sorting_directional_bias.png"), dpi=160)
    plt.close(fig)

    print(f"\nSaved plots to {out_dir}")


if __name__ == "__main__":
    main()
