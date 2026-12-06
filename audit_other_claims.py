"""
Quantitative audit of Claims 1 (Efficiency), 2 (Frozen Cells / Error Tolerance),
and 3 (Delayed Gratification) in Zhang, Goldstein, & Levin (2024).

Produces exact verified numbers and publication-quality audit plots for the webpage.
"""

import os
import sys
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
from modules.multithread.MultiThreadCell import CellStatus
from modules.multithread.StatusProbe import StatusProbe


# ============================================================================
# HELPERS: Traditional sorting baselines (counting EVERY read/comparison + swap)
# ============================================================================

def traditional_bubble(arr, frozen_vals=None):
    a = list(arr)
    n = len(a)
    frozen_vals = set(frozen_vals or [])
    comparisons = 0
    swaps = 0
    history = [list(a)]
    for i in range(n):
        swapped = False
        for j in range(0, n - i - 1):
            comparisons += 1
            if a[j] > a[j + 1]:
                if a[j] in frozen_vals or a[j + 1] in frozen_vals:
                    continue
                a[j], a[j + 1] = a[j + 1], a[j]
                swaps += 1
                swapped = True
                history.append(list(a))
        if not swapped:
            break
    return a, comparisons, swaps, history


def traditional_insertion(arr, frozen_vals=None):
    a = list(arr)
    n = len(a)
    frozen_vals = set(frozen_vals or [])
    comparisons = 0
    swaps = 0
    history = [list(a)]
    for i in range(1, n):
        j = i
        while j > 0:
            comparisons += 1
            if a[j] < a[j - 1]:
                if a[j] in frozen_vals or a[j - 1] in frozen_vals:
                    break
                a[j], a[j - 1] = a[j - 1], a[j]
                swaps += 1
                history.append(list(a))
                j -= 1
            else:
                break
    return a, comparisons, swaps, history


def traditional_selection(arr, frozen_vals=None):
    a = list(arr)
    n = len(a)
    frozen_vals = set(frozen_vals or [])
    comparisons = 0
    swaps = 0
    history = [list(a)]
    for i in range(n - 1):
        min_idx = i
        for j in range(i + 1, n):
            comparisons += 1
            if a[j] < a[min_idx]:
                min_idx = j
        if min_idx != i:
            if a[i] in frozen_vals or a[min_idx] in frozen_vals:
                continue
            a[i], a[min_idx] = a[min_idx], a[i]
            swaps += 1
            history.append(list(a))
    return a, comparisons, swaps, history


# ============================================================================
# INSTRUMENTED CELL-VIEW CLASSES (exact original logic + TRUE read counter
# + optional disabling of the hardcoded CellStatus.FREEZE bypass)
# ============================================================================

class AuditedBubble(BubbleSortCell):
    def __init__(self, *args, immovable_frozen=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.true_comparisons = 0
        self.ticks = 0
        self.immovable_frozen = immovable_frozen

    def move(self):
        self.ticks += 1
        # Count the exact neighbor comparisons performed in should_move()
        pos = int(self.current_position[0])
        if pos > self.left_boundary[0]:
            self.true_comparisons += 1
        if pos < self.right_boundary[0]:
            self.true_comparisons += 1
        if self.should_move():
            self.status_probe.record_compare_and_swap()
        check_right = random.random() < 0.5
        target_position = (pos + 1, 1) if check_right else (pos - 1, 1)
        if self.within_boundary(target_position):
            self.true_comparisons += 1
            tgt = self.cells[int(target_position[0])]
            if self.immovable_frozen and tgt.status == CellStatus.FREEZE:
                return
            if self.should_move_to(target_position, check_right):
                self.swap(target_position)


class AuditedInsertion(InsertionSortCell):
    def __init__(self, *args, use_freeze_bypass=True, immovable_frozen=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.true_comparisons = 0
        self.ticks = 0
        self.use_freeze_bypass = use_freeze_bypass
        self.immovable_frozen = immovable_frozen

    def is_enable_to_move(self):
        prev = -1
        for i in range(int(self.left_boundary[0]), int(self.current_position[0])):
            if self.use_freeze_bypass and self.cells[i].status == CellStatus.FREEZE:
                prev = -1
                continue
            self.true_comparisons += 1
            if self.cells[i].value < prev:
                return False
            prev = self.cells[i].value
        return True

    def should_move(self):
        pos = int(self.current_position[0])
        smaller_than_left = False
        if pos > self.left_boundary[0]:
            self.true_comparisons += 1
            nbr = self.cells[pos - 1]
            if self.immovable_frozen:
                smaller_than_left = self.value < nbr.value and nbr.status == CellStatus.ACTIVE
            else:
                smaller_than_left = self.value < nbr.value and nbr.status in (CellStatus.ACTIVE, CellStatus.FREEZE)
        return self.is_enable_to_move() and smaller_than_left

    def move(self):
        self.ticks += 1
        if not self.is_enable_to_move():
            return
        if self.should_move():
            self.status_probe.record_compare_and_swap()
        target_position = (self.current_position[0] - 1, 1)
        if self.within_boundary(target_position):
            self.true_comparisons += 1
            tgt = self.cells[int(target_position[0])]
            if self.immovable_frozen and tgt.status == CellStatus.FREEZE:
                return
            if self.should_move_to(target_position):
                self.swap(target_position)


class AuditedSelection(SelectionSortCell):
    def __init__(self, *args, use_freeze_bypass=True, immovable_frozen=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.true_comparisons = 0
        self.ticks = 0
        self.use_freeze_bypass = use_freeze_bypass
        self.immovable_frozen = immovable_frozen

    def should_move_to(self, target_position):
        if self.within_boundary(target_position) and self.cells[int(target_position[0])].status == CellStatus.FREEZE:
            if self.use_freeze_bypass:
                self.ideal_position = (self.ideal_position[0] + 1, self.ideal_position[1])
                self.true_comparisons += 1
                return False
            else:
                # Without the hardcoded FREEZE bypass, an immovable frozen cell simply rejects swaps
                # and if its value is larger than self.value, Selection gets stuck waiting on ideal_position!
                self.true_comparisons += 1
                if self.value >= self.cells[int(target_position[0])].value:
                    self.ideal_position = (self.ideal_position[0] + 1, self.ideal_position[1])
                return False
        if (
            self.status == CellStatus.ACTIVE
            and self.within_boundary(target_position)
            and self.current_position != self.ideal_position
            and self.cells[int(target_position[0])].status == CellStatus.ACTIVE
        ):
            self.true_comparisons += 1
            if self.value >= self.cells[int(target_position[0])].value:
                self.ideal_position = (self.ideal_position[0] + 1, self.ideal_position[1])
                return False
            return True
        return False

    def move(self):
        self.ticks += 1
        if self.should_move():
            self.status_probe.record_compare_and_swap()
        if self.should_move_to(self.ideal_position):
            cell_at_ideal = self.cells[int(self.ideal_position[0])]
            if cell_at_ideal.status == CellStatus.ACTIVE:
                self.swap(self.ideal_position)


# ============================================================================
# METRICS: Monotonicity error, True global inversions, Buggy vs Fixed DG
# ============================================================================

def monotonicity_error(arr):
    return sum(1 for i in range(1, len(arr)) if arr[i] < arr[i - 1])


def inversion_count(arr):
    inv = 0
    n = len(arr)
    for i in range(n):
        ai = arr[i]
        for j in range(i + 1, n):
            if ai > arr[j]:
                inv += 1
    return inv


def dedup(arr):
    res = []
    for x in arr:
        if not res or res[-1] != x:
            res.append(x)
    return res


def get_discrepency_arr(err_seq):
    arr = dedup(err_seq)
    temp = [arr[i] - arr[i - 1] for i in range(1, len(arr))]
    if not temp:
        return [0]
    res = []
    x = temp[0]
    for i in range(1, len(temp)):
        if temp[i - 1] * temp[i] > 0:
            x += temp[i]
        else:
            res.append(x)
            x = temp[i]
    res.append(x)
    return res


def dg_buggy_vs_fixed(err_seq):
    """Exact replica of analysis/delay_gratification_analysis.py lines 84-115,
    returning (buggy_value, fixed_value, bug_triggered_bool).
    """
    d_arr = get_discrepency_arr(err_seq)
    first_pos = next((i for i, v in enumerate(d_arr) if v > 0), len(d_arr))
    if first_pos >= len(d_arr) - 1:
        return 0.0, 0.0, False
    res = 0.0
    n = 0
    i = first_pos
    bug_triggered = False
    while i < len(d_arr):
        j = i + 1
        if not (j < len(d_arr)) or d_arr[j] > 0:
            # Line 98 of delay_gratification_analysis.py: `return res` (missing / n!)
            bug_triggered = (n > 1)
            buggy_val = res
            fixed_val = (res / n) if n > 0 else 0.0
            return buggy_val, fixed_val, bug_triggered
        change = (-(d_arr[j] + d_arr[i])) / d_arr[i]
        res += change
        n += 1
        i += 2
    val = (res / n) if n > 0 else 0.0
    return val, val, False


# ============================================================================
# RUNNERS
# ============================================================================

def run_cell_sim(algo, arr, frozen_indices=(), immovable_frozen=True, use_freeze_bypass=True, max_ticks=600_000, seed=0):
    random.seed(seed)
    n = len(arr)
    lock = threading.Lock()
    probe = StatusProbe()
    cells = []
    lb, rb = (0, 1), (n - 1, 1)
    cls_map = {"bubble": AuditedBubble, "insertion": AuditedInsertion, "selection": AuditedSelection}
    cls = cls_map[algo]
    for i, v in enumerate(arr):
        kw = dict(disable_visualization=True, swapping_count=[0], export_steps=[], immovable_frozen=immovable_frozen)
        if algo in ("insertion", "selection"):
            kw["use_freeze_bypass"] = use_freeze_bypass
        c = cls(i + 1, v, lock, (i, 1), cells, lb, rb, probe, **kw)
        cells.append(c)
    grp = CellGroup(cells, cells, 0, lb, rb, GroupStatus.ACTIVE, lock, 10**9, 10**9)
    for c in cells:
        c.group = grp
    for idx in frozen_indices:
        cells[idx].set_cell_to_freeze()

    active_cells = [c for c in cells if c.status != CellStatus.FREEZE]
    probe.record_sorting_step([c.value for c in cells])

    def done():
        if len(frozen_indices) == 0:
            return all(cells[i].value >= cells[i - 1].value for i in range(1, n))
        # Check if any active cell can actually swap
        for c in active_cells:
            if algo == "bubble":
                pos = int(c.current_position[0])
                if pos > 0 and (not immovable_frozen or cells[pos - 1].status == CellStatus.ACTIVE) and c.value < cells[pos - 1].value:
                    return False
                if pos < n - 1 and (not immovable_frozen or cells[pos + 1].status == CellStatus.ACTIVE) and c.value > cells[pos + 1].value:
                    return False
            elif algo == "insertion":
                if c.is_enable_to_move():
                    pos = int(c.current_position[0])
                    if pos > 0 and (not immovable_frozen or cells[pos - 1].status == CellStatus.ACTIVE) and c.value < cells[pos - 1].value:
                        return False
            elif algo == "selection":
                if c.within_boundary(c.ideal_position) and c.current_position != c.ideal_position:
                    tgt = cells[int(c.ideal_position[0])]
                    if tgt.status == CellStatus.FREEZE and not use_freeze_bypass and c.value < tgt.value:
                        continue  # permanently blocked
                    return False
        return True

    ticks = 0
    while ticks < max_ticks:
        if ticks % 200 == 0 and done():
            break
        random.choice(active_cells).move()
        ticks += 1

    true_comps = sum(c.true_comparisons for c in active_cells)
    reported_steps = probe.compare_and_swap_count + probe.swap_count
    # Note: in paper's code, StatusProbe.compare_and_swap_count counts every tick where should_move() is True.
    return {
        "final_arr": [c.value for c in cells],
        "final_err": monotonicity_error([c.value for c in cells]),
        "swaps": probe.swap_count,
        "probe_cas": probe.compare_and_swap_count,
        "true_comps": true_comps,
        "true_total": true_comps + probe.swap_count,
        "history": probe.sorting_steps,
    }


def _eff_worker(args):
    seed, n = args
    rng = random.Random(seed)
    arr = list(range(n))
    rng.shuffle(arr)
    out = {}
    for algo, fn in [("bubble", traditional_bubble), ("insertion", traditional_insertion), ("selection", traditional_selection)]:
        _, t_cmp, t_swp, t_hist = fn(arr)
        c_res = run_cell_sim(algo, arr, seed=seed + 10000)
        # Check global inversion monotonicity on history
        c_invs = [inversion_count(s) for s in c_res["history"]]
        c_inv_increases = sum(1 for i in range(1, len(c_invs)) if c_invs[i] > c_invs[i - 1])
        c_errs = [monotonicity_error(s) for s in c_res["history"]]
        c_err_increases = sum(1 for i in range(1, len(c_errs)) if c_errs[i] > c_errs[i - 1])
        out[algo] = {
            "trad_swaps": t_swp,
            "trad_total": t_cmp + t_swp,
            "cell_swaps": c_res["swaps"],
            "cell_probe_cas": c_res["probe_cas"],
            "cell_true_total": c_res["true_total"],
            "cell_true_comps": c_res["true_comps"],
            "inv_increases": c_inv_increases,
            "err_increases": c_err_increases,
        }
    return out


def _frozen_worker(args):
    seed, n, f = args
    rng = random.Random(seed)
    arr = list(range(n))
    rng.shuffle(arr)
    frozen_idx = rng.sample(range(n), f)
    frozen_vals = [arr[i] for i in frozen_idx]

    out = {}
    for algo, fn in [("bubble", traditional_bubble), ("insertion", traditional_insertion), ("selection", traditional_selection)]:
        t_arr, _, _, t_hist = fn(arr, frozen_vals=frozen_vals)
        t_errs = [monotonicity_error(s) for s in t_hist]
        t_dg_bug, t_dg_fix, t_bug_hit = dg_buggy_vs_fixed(t_errs)

        c_bypass = run_cell_sim(algo, arr, frozen_indices=frozen_idx, immovable_frozen=True, use_freeze_bypass=True, seed=seed + 20000)
        c_errs = [monotonicity_error(s) for s in c_bypass["history"]]
        c_dg_bug, c_dg_fix, c_bug_hit = dg_buggy_vs_fixed(c_errs)

        if algo in ("insertion", "selection"):
            c_nobypass = run_cell_sim(algo, arr, frozen_indices=frozen_idx, immovable_frozen=True, use_freeze_bypass=False, seed=seed + 30000)
            nb_err = c_nobypass["final_err"]
        else:
            nb_err = c_bypass["final_err"]

        out[algo] = {
            "trad_err": monotonicity_error(t_arr),
            "cell_bypass_err": c_bypass["final_err"],
            "cell_nobypass_err": nb_err,
            "cell_dg_bug": c_dg_bug,
            "cell_dg_fix": c_dg_fix,
            "cell_bug_hit": c_bug_hit,
            "trad_dg_bug": t_dg_bug,
            "trad_dg_fix": t_dg_fix,
            "trad_bug_hit": t_bug_hit,
        }
    return out


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    os.makedirs(out_dir, exist_ok=True)

    N = 100
    TRIALS = 60

    with ProcessPoolExecutor(max_workers=16) as pool:
        print("=" * 115)
        print(f"AUDIT 1: EFFICIENCY (TRUE READS vs PAPER'S StatusProbe) & INVERSION MONOTONICITY (N={N}, {TRIALS} trials)")
        print("=" * 115)
        eff_res = list(pool.map(_eff_worker, [(1000 + i, N) for i in range(TRIALS)]))
        eff_summary = {}
        for algo in ("bubble", "insertion", "selection"):
            trad_tot = np.mean([r[algo]["trad_total"] for r in eff_res])
            probe_cas = np.mean([r[algo]["cell_probe_cas"] for r in eff_res])
            true_tot = np.mean([r[algo]["cell_true_total"] for r in eff_res])
            cell_swp = np.mean([r[algo]["cell_swaps"] for r in eff_res])
            inv_inc = np.mean([r[algo]["inv_increases"] for r in eff_res])
            err_inc = np.mean([r[algo]["err_increases"] for r in eff_res])
            eff_summary[algo] = (trad_tot, probe_cas, true_tot, cell_swp)
            print(
                f"{algo:10s} | Trad(cmp+swp)={trad_tot:7.0f} | Cell(probe_cas)={probe_cas:7.0f} | "
                f"Cell(TRUE cmp+swp)={true_tot:9.0f} ({true_tot/trad_tot:5.1f}x trad!) | "
                f"Global inv increases={inv_inc:5.1f} vs Local err dips={err_inc:6.1f}"
            )

        print("\n" + "=" * 115)
        print(f"AUDIT 2 & 3: IMMOVABLE FROZEN CELLS (WITH vs WITHOUT HARDCODED FREEZE BYPASS) & DG LINE-98 BUG (N={N}, {TRIALS} trials)")
        print("=" * 115)
        frozen_summary = {}
        dg_summary = {}
        for f in (0, 1, 2, 3):
            f_res = list(pool.map(_frozen_worker, [(5000 + f * 1000 + i, N, f) for i in range(TRIALS)]))
            frozen_summary[f] = {}
            dg_summary[f] = {}
            for algo in ("bubble", "insertion", "selection"):
                t_err = np.mean([r[algo]["trad_err"] for r in f_res])
                b_err = np.mean([r[algo]["cell_bypass_err"] for r in f_res])
                nb_err = np.mean([r[algo]["cell_nobypass_err"] for r in f_res])
                dg_bug = np.mean([r[algo]["cell_dg_bug"] for r in f_res])
                dg_fix = np.mean([r[algo]["cell_dg_fix"] for r in f_res])
                bug_pct = 100.0 * np.mean([r[algo]["cell_bug_hit"] for r in f_res])
                frozen_summary[f][algo] = (t_err, b_err, nb_err)
                dg_summary[f][algo] = (dg_bug, dg_fix, bug_pct)
                print(
                    f"f={f} {algo:9s} | Err: Trad={t_err:5.2f}, Cell(w/ FREEZE code)={b_err:5.2f}, "
                    f"Cell(NO bypass)={nb_err:5.2f} | DG: buggy={dg_bug:6.2f}, fixed={dg_fix:5.2f} (bug hit {bug_pct:4.0f}%)"
                )

    # ---------- PLOT 1: Efficiency Audit ----------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.8))
    algos = ["Bubble", "Insertion", "Selection"]
    x = np.arange(3)
    w = 0.28
    trad_vals = [eff_summary[a.lower()][0] for a in algos]
    probe_vals = [eff_summary[a.lower()][1] for a in algos]
    true_vals = [eff_summary[a.lower()][2] for a in algos]

    # Left: What paper's StatusProbe reports vs Traditional (reproducing paper's misleading impression)
    b1 = ax1.bar(x - w/2, trad_vals, width=w, color="#5b9bd5", label="Traditional (all reads + swaps)")
    b2 = ax1.bar(x + w/2, probe_vals, width=w, color="#f4a6a6", label="Cell-view StatusProbe (uncounted failed reads)")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2, h + 150, f"{h:,.0f}", ha="center", va="bottom", fontsize=8.5)
    ax1.set_xticks(x)
    ax1.set_xticklabels(algos, fontsize=11)
    ax1.set_ylabel("Counted Steps")
    ax1.set_title("Paper's Accounting (Failed Reads Omitted)", fontsize=11.5, fontweight="bold")
    ax1.set_ylim(0, max(trad_vals + probe_vals) * 1.18)
    ax1.legend(fontsize=8.5)
    ax1.grid(axis="y", alpha=0.25)

    # Right: True CPU Reads + Swaps (log scale!)
    b3 = ax2.bar(x - w/2, trad_vals, width=w, color="#5b9bd5", label="Traditional (all reads + swaps)")
    b4 = ax2.bar(x + w/2, true_vals, width=w, color="#c0392b", label="Cell-view TRUE reads + swaps")
    for bars in (b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2, h * 1.18, f"{h:,.0f}", ha="center", va="bottom", fontsize=8.5)
    ax2.set_yscale("log")
    ax2.set_xticks(x)
    ax2.set_xticklabels(algos, fontsize=11)
    ax2.set_ylabel("True Comparisons + Swaps (log scale)")
    ax2.set_title("Honest Accounting (All Array Reads Counted)", fontsize=11.5, fontweight="bold")
    ax2.set_ylim(1000, max(true_vals) * 4)
    ax2.legend(fontsize=8.5)
    ax2.grid(axis="y", alpha=0.25)
    fig.suptitle("Audit 1: Why Cell-View Looked 'More Efficient' — Failed Neighbor Reads Were Never Counted (N=100)", fontsize=12.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig_audit1_efficiency.png"), dpi=160)
    plt.close(fig)

    # ---------- PLOT 2: Frozen Cells With vs Without Hardcoded FREEZE Bypass ----------
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.6), sharey=False)
    for col, f in enumerate((1, 2, 3)):
        ax = axes[col]
        w = 0.25
        tv = [frozen_summary[f][a.lower()][0] for a in algos]
        bv = [frozen_summary[f][a.lower()][1] for a in algos]
        nbv = [frozen_summary[f][a.lower()][2] for a in algos]
        r1 = ax.bar(x - w, tv, width=w, color="#5b9bd5", label="Traditional")
        r2 = ax.bar(x, bv, width=w, color="#2ecc71", label="Cell-view (with hardcoded FREEZE bypass)")
        r3 = ax.bar(x + w, nbv, width=w, color="#e74c3c", label="Cell-view (FREEZE bypass removed)")
        for bars in (r1, r2, r3):
            for bar in bars:
                h = bar.get_height()
                ax.text(bar.get_x() + bar.get_width()/2, h + 0.4, f"{h:.1f}", ha="center", va="bottom", fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels(algos, fontsize=10.5)
        ax.set_title(f"{f} Immovable Frozen Cell{'s' if f > 1 else ''}", fontsize=11.5, fontweight="bold")
        ax.set_ylabel("Final Monotonicity Error (lower = better)" if col == 0 else "")
        ax.set_ylim(0, max(tv + bv + nbv) * 1.22)
        ax.grid(axis="y", alpha=0.25)
        if col == 0:
            ax.legend(fontsize=8, loc="upper left")
    fig.suptitle("Audit 2: Removing the Hardcoded `CellStatus.FREEZE` Bypass Destroys Cell-View Robustness (N=100)", fontsize=12.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig_audit2_frozen_bypass.png"), dpi=160)
    plt.close(fig)

    # ---------- PLOT 3: Delayed Gratification — Nearsighted Metric vs True Global Inversions + Line-98 Bug ----------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 4.8))
    # Left: Single Bubble sort run (0 frozen cells!) showing Adjacent Sortedness dips vs Strict Global Inversions
    rng = random.Random(123)
    sample_arr = list(range(40))
    rng.shuffle(sample_arr)
    sample_run = run_cell_sim("bubble", sample_arr, seed=123)
    hist = sample_run["history"]
    s_pct = [100.0 * (len(s) - monotonicity_error(s)) / len(s) for s in hist]
    inv_pct = [100.0 * (1.0 - inversion_count(s) / (len(s) * (len(s) - 1) / 2)) for s in hist]
    steps_x = np.arange(len(hist))
    ax1.plot(steps_x, s_pct, color="#e74c3c", lw=1.6, label="Paper's local metric: Adjacent Sortedness (%)")
    ax1.plot(steps_x, inv_pct, color="#2980b9", lw=2.5, label="True global progress: 1 − Inversions / max (%)")
    ax1.set_title("0 Frozen Cells: Zero Backtracking in Global Order!", fontsize=11.5, fontweight="bold")
    ax1.set_xlabel("Swap step (Cell-View Bubble Sort, N=40)")
    ax1.set_ylabel("Progress toward sorted (%)")
    ax1.legend(fontsize=8.5, loc="lower right")
    ax1.grid(alpha=0.25)

    # Right: Buggy line-98 DG vs Fixed DG across frozen cell counts (Bubble & Insertion)
    fs = np.array([0, 1, 2, 3])
    ax2.plot(fs, [dg_summary[f]["bubble"][0] for f in fs], "o--", color="#e74c3c", lw=2, label="Bubble — Repo code (line 98 bug: missing /n)")
    ax2.plot(fs, [dg_summary[f]["bubble"][1] for f in fs], "o-", color="#c0392b", lw=2.5, label="Bubble — Fixed average (always /n)")
    ax2.plot(fs, [dg_summary[f]["insertion"][0] for f in fs], "s--", color="#3498db", lw=2, label="Insertion — Repo code (line 98 bug)")
    ax2.plot(fs, [dg_summary[f]["insertion"][1] for f in fs], "s-", color="#1f618d", lw=2.5, label="Insertion — Fixed average (always /n)")
    ax2.set_xticks(fs)
    ax2.set_xticklabels([f"f = {f}" for f in fs])
    ax2.set_ylabel("Delayed Gratification Index")
    ax2.set_title("Impact of Line-98 Averaging Bug vs. Fixed DG Formula", fontsize=11.5, fontweight="bold")
    ax2.legend(fontsize=8, loc="upper left")
    ax2.grid(alpha=0.25)

    fig.suptitle("Audit 3: 'Delayed Gratification' Is a Nearsighted Metric Artifact (Compounded by a Line-98 Bug)", fontsize=12.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "fig_audit3_delayed_gratification.png"), dpi=160)
    plt.close(fig)

    print(f"\nSaved audit plots to {out_dir}")


if __name__ == "__main__":
    main()
