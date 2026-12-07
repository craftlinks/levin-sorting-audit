# Sorting Out the Hype: A Code-Level Audit of Zhang, Goldstein, & Levin (2024/2025)

**Live article:** https://www.craftlinks.art/levin-sorting-audit/

A line-by-line code audit and controlled experimental investigation of:

> Zhang, T., Goldstein, A., & Levin, M. (2025). *Classical sorting algorithms as a model of morphogenesis: Self-sorting arrays reveal unexpected competencies in a minimal model of basal intelligence.* **Adaptive Behavior**, 33(1), 25–54 (published online August 2024). [DOI: 10.1177/10597123241269740](https://journals.sagepub.com/doi/10.1177/10597123241269740) | Preprint: [arXiv:2401.05375](https://arxiv.org/abs/2401.05375)  
> Original code: https://github.com/Zhangtaining/cell_research

*(Every core claim, figure, and code discrepancy below survived peer review unchanged from the arXiv preprint into the published Adaptive Behavior article.)*

## Key Findings

1. **No parallel execution (and pseudocode mismatch):** Every cell thread immediately acquires one global `threading.Lock()` on line 1 of `move()` (a paragraph added on p. 41 of the published paper even concedes the threads simply form a lock-serialized random sorting network). Insertion sort reads the entire left prefix (global vision), and Selection sort teleports across arbitrary distances. Furthermore, the published p. 30 lock-randomization description (`random < 0.5` before acquiring the lock) and right-only Bubble pseudocode contradict the actual GitHub repository.
2. **Uncounted reads (Efficiency):** `StatusProbe` only increments when `should_move()` returns `True`, omitting every failed comparison. Counting true array reads shows cell-view sorting performs **4.9×** (Bubble) to **2,256×** (Insertion) *more* reads + swaps than traditional sorting.
3. **Hardcoded `CellStatus.FREEZE` bypasses:** Despite the published paper still claiming *"no explicit steps for what to do in case of a disobeying cell"* (p. 41), both `SelectionSortCell.py` (l. 35) and `InsertionSortCell.py` (l. 74) explicitly check `status == CellStatus.FREEZE` and skip over frozen cells (omitted from the published p. 30 pseudocode). Removing those bypasses increases error 10×–15×. In addition, the published p. 31 swap pseudocode explicitly confirms that Fig. 5(b) compares passive (movable) cell-view against stuck (immovable) traditional baselines; under a fair movable-frozen rule, traditional sorting ties Bubble and beats cell-view Insertion and Selection.
4. **Delayed Gratification is a metric artifact:** Across 100% of swaps, Bubble, Insertion, and Selection make **0.0** backward steps in true global order (inversions). Apparent dips come from a nearsighted adjacent-pair metric—and in 1D Bubble sort, an immovable frozen tile is an impassable wall nothing ever "goes around."
5. **Algotype clustering demystified:** The transient aggregation bulge (~0.50 → 0.60–0.65) is genuinely reproducible, but driven by two straightforward mechanisms: **global left-teleportation** in Selection mixes, and **active-vs-passive mobility separation** in Bubble + Insertion. Restricting Bubble to left-only (`pR = 0.0`) eliminates **>60%** of the excess clustering in Bubble + Insertion.

## Reproducing All Experiments

```bash
# 1. Clone this repository
git clone https://github.com/craftlinks/levin-sorting-audit.git
cd levin-sorting-audit

# 2. Clone the authors' original repository alongside the audit scripts
git clone https://github.com/Zhangtaining/cell_research.git

# 3. Create a Python environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 4. Run the chimeric clustering & directional-bias experiments
python run_experiments.py

# 5. Run the efficiency, frozen-cell bypass, and global-inversion audits
python audit_other_claims.py
```

Plots are written to `results/`. Published copies and the static website live in `docs/`.
