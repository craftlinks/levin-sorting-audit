/* Interactive tutorial simulations for auditing Zhang, Goldstein, & Levin (2024) */

(function () {
  "use strict";

  function shuffle(arr) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  function monotonicityError(vals) {
    let e = 0;
    for (let i = 1; i < vals.length; i++) if (vals[i] < vals[i - 1]) e++;
    return e;
  }

  function sortednessPct(vals) {
    return (100 * (vals.length - monotonicityError(vals))) / vals.length;
  }

  function inversionCount(vals) {
    let inv = 0;
    for (let i = 0; i < vals.length; i++) {
      for (let j = i + 1; j < vals.length; j++) {
        if (vals[i] > vals[j]) inv++;
      }
    }
    return inv;
  }

  function aggregationValue(types) {
    let matches = 0;
    for (let i = 0; i < types.length - 1; i++) {
      if (types[i] === types[i + 1]) matches++;
    }
    return matches / types.length;
  }

  function setupHiDPI(canvas, cssHeight) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = canvas.clientWidth || 760;
    const h = cssHeight;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.height = h + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  // ==========================================================================
  // DEMO 1: THE SINGLE TALKING STICK (Faux-Parallelism & Non-Local Vision)
  // ==========================================================================
  function initDemo1() {
    const canvas = document.getElementById("demo1-canvas");
    const statusEl = document.getElementById("demo1-status");
    const algoSel = document.getElementById("demo1-algo");
    const btnStep = document.getElementById("demo1-step");
    const btnPlay = document.getElementById("demo1-play");
    const btnReset = document.getElementById("demo1-reset");
    if (!canvas) return;

    const N = 16;
    let cells = [];
    let activeIdx = -1;
    let readIndices = [];
    let swapPair = null;
    let timer = null;
    let msg = "Click Step Once or Play to watch a single thread acquire self.lock while 15 other threads sit blocked.";

    function reset() {
      stop();
      const vals = shuffle(Array.from({ length: N }, (_, i) => i + 1));
      cells = vals.map((v, i) => ({ val: v, ideal: 0, id: i + 1 }));
      activeIdx = -1;
      readIndices = [];
      swapPair = null;
      msg = "Ready: 16 threads spawned, all racing for one global self.lock. Click Step Once to execute a single locked turn.";
      draw();
    }

    function stop() {
      if (timer) { clearInterval(timer); timer = null; }
      btnPlay.textContent = "Play";
    }

    function step() {
      const algo = algoSel.value;
      const idx = Math.floor(Math.random() * N);
      activeIdx = idx;
      readIndices = [];
      swapPair = null;

      if (algo === "bubble") {
        const goRight = Math.random() < 0.5;
        const tgt = goRight ? idx + 1 : idx - 1;
        if (tgt >= 0 && tgt < N) {
          readIndices = [tgt];
          const shouldSwap = goRight
            ? cells[idx].val > cells[tgt].val
            : cells[idx].val < cells[tgt].val;
          if (shouldSwap) {
            [cells[idx], cells[tgt]] = [cells[tgt], cells[idx]];
            swapPair = [idx, tgt];
            msg = `Thread #${cells[tgt].id} (val ${cells[tgt].val}) acquired self.lock, checked 1 neighbor (slot ${tgt}), and SWAPPED. 15 other threads waited blocked.`;
          } else {
            msg = `Thread #${cells[idx].id} (val ${cells[idx].val}) acquired self.lock, read 1 neighbor (slot ${tgt}), no swap needed. 15 other threads waited blocked.`;
          }
        } else {
          msg = `Thread #${cells[idx].id} acquired self.lock at the edge and checked out-of-bounds. 15 threads waited blocked.`;
        }
      } else if (algo === "insertion") {
        // Scan prefix 0..idx-1 (exact is_enable_to_move logic)
        let enabled = true;
        let prev = -1;
        for (let k = 0; k < idx; k++) {
          readIndices.push(k);
          if (cells[k].val < prev) {
            enabled = false;
            break;
          }
          prev = cells[k].val;
        }
        if (!enabled) {
          msg = `Thread #${cells[idx].id} (slot ${idx}, val ${cells[idx].val}) acquired self.lock and scanned ${readIndices.length} cells to its left—prefix unsorted, so it gave up (0 counted in paper!).`;
        } else if (idx > 0 && cells[idx].val < cells[idx - 1].val) {
          [cells[idx], cells[idx - 1]] = [cells[idx - 1], cells[idx]];
          swapPair = [idx, idx - 1];
          msg = `Thread #${cells[idx - 1].id} (val ${cells[idx - 1].val}) scanned ALL ${idx} cells to its left (global prefix vision!), saw they were sorted, and SWAPPED left.`;
        } else {
          msg = `Thread #${cells[idx].id} (slot ${idx}) scanned ${idx} cells to its left; already in order relative to slot ${Math.max(0, idx - 1)}.`;
        }
      } else if (algo === "selection") {
        const c = cells[idx];
        const tgt = c.ideal;
        if (tgt >= 0 && tgt < N && tgt !== idx) {
          readIndices = [tgt];
          if (c.val < cells[tgt].val) {
            [cells[idx], cells[tgt]] = [cells[tgt], cells[idx]];
            swapPair = [idx, tgt];
            msg = `Thread #${c.id} (val ${c.val}) acquired self.lock, read slot ${tgt} across the array (distance ${Math.abs(idx - tgt)}), and TELEPORTED directly into ideal_position=${tgt}!`;
          } else {
            c.ideal = Math.min(N - 1, c.ideal + 1);
            msg = `Thread #${c.id} (val ${c.val}) read slot ${tgt} (val ${cells[tgt].val} ≤ ${c.val}), so it shifted its ideal_position to ${c.ideal}.`;
          }
        } else {
          msg = `Thread #${c.id} (val ${c.val}) acquired self.lock; already at its ideal_position=${c.ideal}.`;
        }
      }

      if (monotonicityError(cells.map((c) => c.val)) === 0) {
        stop();
        msg += " — Array is now completely sorted!";
      }
      draw();
    }

    function draw() {
      const { ctx, w, h } = setupHiDPI(canvas, 215);
      ctx.clearRect(0, 0, w, h);

      // Top lock status bar
      ctx.fillStyle = "#f2efe8";
      ctx.fillRect(12, 10, w - 24, 34);
      ctx.strokeStyle = "#dcd6c8";
      ctx.strokeRect(12, 10, w - 24, 34);
      ctx.font = "bold 12px -apple-system, sans-serif";
      ctx.fillStyle = "#1f7a4c";
      ctx.fillText(activeIdx >= 0 ? `● 1 thread RUNNING (holding self.lock)` : `○ Waiting to start`, 24, 31);
      ctx.fillStyle = "#b83227";
      ctx.fillText(activeIdx >= 0 ? `■ 15 threads BLOCKED (waiting on mutex)` : `16 OS threads idle`, w * 0.48, 31);

      // Draw 16 tiles
      const padX = 18;
      const gap = 5;
      const tileW = (w - padX * 2 - gap * (N - 1)) / N;
      const tileY = 108;
      const tileH = 54;

      // Draw vision arcs / beam above tiles
      if (activeIdx >= 0 && readIndices.length > 0) {
        const ax = padX + activeIdx * (tileW + gap) + tileW / 2;
        ctx.save();
        for (const rIdx of readIndices) {
          const rx = padX + rIdx * (tileW + gap) + tileW / 2;
          const dist = Math.abs(ax - rx);
          const arcH = Math.min(48, 16 + dist * 0.08);
          ctx.beginPath();
          ctx.moveTo(ax, tileY - 2);
          ctx.quadraticCurveTo((ax + rx) / 2, tileY - arcH, rx, tileY - 2);
          ctx.strokeStyle = swapPair ? "#1f7a4c" : "#d98200";
          ctx.lineWidth = readIndices.length > 2 ? 1.5 : 2.5;
          ctx.stroke();
        }
        ctx.restore();
      }

      for (let i = 0; i < N; i++) {
        const x = padX + i * (tileW + gap);
        const isActive = i === activeIdx;
        const isRead = readIndices.includes(i);
        const isSwapped = swapPair && (swapPair[0] === i || swapPair[1] === i);

        let bg = "#ffffff";
        let border = "#cfc8b8";
        if (isSwapped) { bg = "#ddf4e7"; border = "#1f7a4c"; }
        else if (isActive) { bg = "#e3f0fb"; border = "#1d5b8c"; }
        else if (isRead) { bg = "#fef3d6"; border = "#d98200"; }

        ctx.fillStyle = bg;
        ctx.fillRect(x, tileY, tileW, tileH);
        ctx.strokeStyle = border;
        ctx.lineWidth = isActive || isSwapped ? 2.5 : 1.2;
        ctx.strokeRect(x, tileY, tileW, tileH);

        // Value
        ctx.fillStyle = "#1d2228";
        ctx.font = "bold 15px ui-monospace, monospace";
        ctx.textAlign = "center";
        ctx.fillText(String(cells[i].val), x + tileW / 2, tileY + 32);

        // Slot index below
        ctx.fillStyle = "#6c757d";
        ctx.font = "10px -apple-system, sans-serif";
        ctx.fillText(String(i), x + tileW / 2, tileY + tileH + 15);

        // Lock badge
        if (isActive) {
          ctx.fillStyle = "#1d5b8c";
          ctx.font = "bold 9px -apple-system, sans-serif";
          ctx.fillText("LOCK", x + tileW / 2, tileY + tileH + 29);
        }
      }
      ctx.textAlign = "left";

      // Legend bottom
      ctx.font = "11px -apple-system, sans-serif";
      ctx.fillStyle = "#525b66";
      ctx.fillText("Blue = active locked cell   |   Amber = cells read during this turn   |   Green = swapped pair", 18, h - 8);
      statusEl.textContent = msg;
    }

    btnStep.addEventListener("click", step);
    btnPlay.addEventListener("click", () => {
      if (timer) { stop(); }
      else {
        btnPlay.textContent = "Pause";
        timer = setInterval(step, 320);
      }
    });
    btnReset.addEventListener("click", reset);
    algoSel.addEventListener("change", reset);
    window.addEventListener("resize", draw);
    reset();
  }

  // ==========================================================================
  // DEMO 2: THE BROKEN ODOMETER (Uncounted Reads in Efficiency)
  // ==========================================================================
  function initDemo2() {
    const canvas = document.getElementById("demo2-canvas");
    const algoSel = document.getElementById("demo2-algo");
    const btnPlay = document.getElementById("demo2-play");
    const btnReset = document.getElementById("demo2-reset");
    const mProbe = document.getElementById("demo2-probe");
    const mTrue = document.getElementById("demo2-true");
    const mTrad = document.getElementById("demo2-trad");
    const statusEl = document.getElementById("demo2-status");
    if (!canvas) return;

    const N = 28;
    let cells = [];
    let probeCount = 0;
    let trueCount = 0;
    let tradCount = 0;
    let swaps = 0;
    let timer = null;

    function computeTraditional(vals, algo) {
      const a = vals.slice();
      let cmp = 0, swp = 0;
      if (algo === "bubble") {
        for (let i = 0; i < a.length; i++) {
          let did = false;
          for (let j = 0; j < a.length - i - 1; j++) {
            cmp++;
            if (a[j] > a[j + 1]) { [a[j], a[j + 1]] = [a[j + 1], a[j]]; swp++; did = true; }
          }
          if (!did) break;
        }
      } else if (algo === "insertion") {
        for (let i = 1; i < a.length; i++) {
          let j = i;
          while (j > 0) {
            cmp++;
            if (a[j] < a[j - 1]) { [a[j], a[j - 1]] = [a[j - 1], a[j]]; swp++; j--; }
            else break;
          }
        }
      } else {
        for (let i = 0; i < a.length - 1; i++) {
          let m = i;
          for (let j = i + 1; j < a.length; j++) { cmp++; if (a[j] < a[m]) m = j; }
          if (m !== i) { [a[i], a[m]] = [a[m], a[i]]; swp++; }
        }
      }
      return cmp + swp;
    }

    function stop() {
      if (timer) { clearInterval(timer); timer = null; }
      btnPlay.textContent = "Run Comparison";
    }

    function reset() {
      stop();
      const vals = shuffle(Array.from({ length: N }, (_, i) => i + 1));
      cells = vals.map((v) => ({ val: v, ideal: 0 }));
      probeCount = 0;
      trueCount = 0;
      swaps = 0;
      tradCount = computeTraditional(vals, algoSel.value);
      updateUI();
      statusEl.textContent = `Fresh shuffled array of ${N} tiles. Traditional ${algoSel.value} sort solves this exact array in ${tradCount.toLocaleString()} reads+swaps. Click Run Comparison!`;
    }

    function tickBatch() {
      const algo = algoSel.value;
      const ticksPerFrame = algo === "insertion" ? 180 : 35;
      for (let t = 0; t < ticksPerFrame; t++) {
        if (monotonicityError(cells.map((c) => c.val)) === 0) {
          stop();
          const ratio = (trueCount / tradCount).toFixed(1);
          statusEl.textContent = `Sorted in ${swaps} swaps! Paper's StatusProbe counted only ${probeCount.toLocaleString()} (looks better than traditional's ${tradCount.toLocaleString()}!), but the CPU actually executed ${trueCount.toLocaleString()} reads+swaps (${ratio}× traditional).`;
          break;
        }
        const i = Math.floor(Math.random() * N);
        if (algo === "bubble") {
          let need = false;
          if (i > 0) { trueCount++; if (cells[i].val < cells[i - 1].val) need = true; }
          if (i < N - 1) { trueCount++; if (cells[i].val > cells[i + 1].val) need = true; }
          if (need) probeCount++;
          const goR = Math.random() < 0.5;
          const j = goR ? i + 1 : i - 1;
          if (j >= 0 && j < N) {
            trueCount++;
            if ((goR && cells[i].val > cells[j].val) || (!goR && cells[i].val < cells[j].val)) {
              [cells[i], cells[j]] = [cells[j], cells[i]];
              swaps++; trueCount++;
            }
          }
        } else if (algo === "insertion") {
          let enabled = true, prev = -1;
          for (let k = 0; k < i; k++) {
            trueCount++;
            if (cells[k].val < prev) { enabled = false; break; }
            prev = cells[k].val;
          }
          if (!enabled) continue;
          if (i > 0) {
            trueCount++;
            if (cells[i].val < cells[i - 1].val) {
              probeCount++;
              [cells[i], cells[i - 1]] = [cells[i - 1], cells[i]];
              swaps++; trueCount++;
            }
          }
        } else {
          const c = cells[i];
          if (c.ideal !== i && c.ideal < N) {
            probeCount++;
            trueCount++;
            if (c.val < cells[c.ideal].val) {
              [cells[i], cells[c.ideal]] = [cells[c.ideal], cells[i]];
              swaps++; trueCount++;
            } else {
              c.ideal++;
            }
          }
        }
      }
      updateUI();
    }

    function updateUI() {
      mProbe.textContent = probeCount.toLocaleString();
      mTrue.textContent = trueCount.toLocaleString();
      mTrad.textContent = tradCount.toLocaleString();

      const { ctx, w, h } = setupHiDPI(canvas, 175);
      ctx.clearRect(0, 0, w, h);

      const items = [
        { label: "Traditional (all reads + swaps)", val: tradCount, color: "#1d5b8c" },
        { label: "Paper's StatusProbe (omits reads)", val: probeCount, color: "#e5989b" },
        { label: "Cell-view TRUE reads + swaps", val: trueCount, color: "#b83227" },
      ];
      const maxVal = Math.max(tradCount, probeCount, trueCount, 100);
      const leftX = Math.min(250, Math.max(185, w * 0.34));
      const maxBarW = w - leftX - 95;

      items.forEach((it, idx) => {
        const y = 24 + idx * 48;
        ctx.fillStyle = "#1d2228";
        ctx.font = "600 12px -apple-system, sans-serif";
        ctx.textAlign = "right";
        ctx.fillText(it.label, leftX - 12, y + 20);

        const bw = Math.max(2, (it.val / maxVal) * maxBarW);
        ctx.fillStyle = it.color;
        ctx.fillRect(leftX, y + 4, bw, 26);

        ctx.fillStyle = "#1d2228";
        ctx.font = "bold 12px ui-monospace, monospace";
        ctx.textAlign = "left";
        ctx.fillText(it.val.toLocaleString(), leftX + bw + 8, y + 21);
      });
    }

    btnPlay.addEventListener("click", () => {
      if (timer) stop();
      else {
        if (monotonicityError(cells.map((c) => c.val)) === 0) reset();
        btnPlay.textContent = "Pause";
        timer = setInterval(tickBatch, 30);
      }
    });
    btnReset.addEventListener("click", reset);
    algoSel.addEventListener("change", reset);
    window.addEventListener("resize", updateUI);
    reset();
  }

  // ==========================================================================
  // DEMO 3: THE NEARSIGHTED RULER (Delayed Gratification & Frozen Wall)
  // ==========================================================================
  function initDemo3() {
    const canvasArr = document.getElementById("demo3-arr");
    const canvasChart = document.getElementById("demo3-chart");
    const btnExample = document.getElementById("demo3-ex");
    const btnRandom = document.getElementById("demo3-rand");
    const btnFrozen = document.getElementById("demo3-frozen");
    const btnStep = document.getElementById("demo3-step");
    const btnPlay = document.getElementById("demo3-play");
    const mLocalDips = document.getElementById("demo3-dips");
    const mGlobalDips = document.getElementById("demo3-global-dips");
    const mInv = document.getElementById("demo3-inv");
    const statusEl = document.getElementById("demo3-status");
    if (!canvasArr || !canvasChart) return;

    let vals = [];
    let frozenVal = null;
    let histSortedness = [];
    let histGlobal = [];
    let localDips = 0;
    let globalDips = 0;
    let lastSwap = null;
    let timer = null;

    function stop() {
      if (timer) { clearInterval(timer); timer = null; }
      btnPlay.textContent = "Play";
    }

    function loadArray(arr, fVal = null, note = "") {
      stop();
      vals = arr.slice();
      frozenVal = fVal;
      lastSwap = null;
      localDips = 0;
      globalDips = 0;
      const maxInv = (vals.length * (vals.length - 1)) / 2;
      histSortedness = [sortednessPct(vals)];
      histGlobal = [100 * (1 - inversionCount(vals) / maxInv)];
      statusEl.textContent = note;
      render();
    }

    function step() {
      // Find all valid adjacent bubble swaps (respecting immovable frozenVal)
      const candidates = [];
      for (let i = 0; i < vals.length - 1; i++) {
        if (vals[i] > vals[i + 1]) {
          if (vals[i] === frozenVal || vals[i + 1] === frozenVal) continue;
          candidates.push(i);
        }
      }
      if (candidates.length === 0) {
        stop();
        if (frozenVal !== null) {
          statusEl.textContent = `Stuck at the frozen wall! Both rooms sorted independently, but NO tile ever "went around" the immovable frozen tile (value ${frozenVal}) on a 1D line.`;
        } else {
          statusEl.textContent = `Fully sorted! Notice: ${localDips} apparent "Delayed Gratification" dips in the nearsighted local metric — vs. EXACTLY 0 backward steps in true global order.`;
        }
        render();
        return;
      }

      const prevS = histSortedness[histSortedness.length - 1];
      const prevG = histGlobal[histGlobal.length - 1];
      const i = candidates[Math.floor(Math.random() * candidates.length)];
      [vals[i], vals[i + 1]] = [vals[i + 1], vals[i]];
      lastSwap = [i, i + 1];

      const maxInv = (vals.length * (vals.length - 1)) / 2;
      const curS = sortednessPct(vals);
      const curG = 100 * (1 - inversionCount(vals) / maxInv);
      histSortedness.push(curS);
      histGlobal.push(curG);

      if (curS < prevS - 1e-9) {
        localDips++;
        statusEl.textContent = `Swapped ${vals[i + 1]} & ${vals[i]}: Local Sortedness DIPPED (${prevS.toFixed(0)}% → ${curS.toFixed(0)}%, counted as "Delayed Gratification"!), even though True Global Progress went strictly UP (${prevG.toFixed(1)}% → ${curG.toFixed(1)}%)!`;
      } else {
        statusEl.textContent = `Swapped ${vals[i + 1]} & ${vals[i]}: Local Sortedness ${prevS.toFixed(0)}% → ${curS.toFixed(0)}%; Global Progress ${prevG.toFixed(1)}% → ${curG.toFixed(1)}%.`;
      }
      if (curG < prevG - 1e-9) globalDips++;
      render();
    }

    function render() {
      mLocalDips.textContent = String(localDips);
      mGlobalDips.textContent = String(globalDips);
      mInv.textContent = String(inversionCount(vals));

      // Draw array
      const { ctx, w, h } = setupHiDPI(canvasArr, 86);
      ctx.clearRect(0, 0, w, h);
      const n = vals.length;
      const pad = 16;
      const gap = 4;
      const tw = (w - pad * 2 - gap * (n - 1)) / n;
      for (let i = 0; i < n; i++) {
        const x = pad + i * (tw + gap);
        const isFrozen = vals[i] === frozenVal;
        const isSwap = lastSwap && (lastSwap[0] === i || lastSwap[1] === i);
        const isBadPair = i > 0 && vals[i] < vals[i - 1];

        ctx.fillStyle = isFrozen ? "#3d4652" : isSwap ? "#fef3d6" : "#ffffff";
        ctx.fillRect(x, 18, tw, 44);
        ctx.strokeStyle = isFrozen ? "#1d2228" : isBadPair ? "#b83227" : "#cfc8b8";
        ctx.lineWidth = isBadPair || isSwap || isFrozen ? 2.2 : 1.2;
        ctx.strokeRect(x, 18, tw, 44);

        ctx.fillStyle = isFrozen ? "#ffffff" : "#1d2228";
        ctx.font = `bold ${n > 10 ? 12 : 15}px ui-monospace, monospace`;
        ctx.textAlign = "center";
        ctx.fillText(String(vals[i]), x + tw / 2, 45);

        if (isFrozen) {
          ctx.fillStyle = "#b83227";
          ctx.font = "bold 9px -apple-system, sans-serif";
          ctx.fillText("WALL", x + tw / 2, 76);
        }
      }
      ctx.textAlign = "left";

      // Draw dual line chart
      const { ctx: c2, w: w2, h: h2 } = setupHiDPI(canvasChart, 185);
      c2.clearRect(0, 0, w2, h2);
      const pL = 44, pR = 16, pT = 22, pB = 26;
      const pw = w2 - pL - pR;
      const ph = h2 - pT - pB;

      // Grid
      c2.strokeStyle = "#ebe6dc";
      c2.lineWidth = 1;
      for (const yv of [25, 50, 75, 100]) {
        const y = pT + ph * (1 - yv / 100);
        c2.beginPath(); c2.moveTo(pL, y); c2.lineTo(w2 - pR, y); c2.stroke();
        c2.fillStyle = "#7a828c";
        c2.font = "10px -apple-system, sans-serif";
        c2.fillText(yv + "%", 8, y + 3);
      }

      const steps = Math.max(histSortedness.length - 1, 1);
      function plotLine(series, color, lw) {
        c2.beginPath();
        series.forEach((v, idx) => {
          const x = pL + (idx / steps) * pw;
          const y = pT + ph * (1 - v / 100);
          if (idx === 0) c2.moveTo(x, y); else c2.lineTo(x, y);
        });
        c2.strokeStyle = color;
        c2.lineWidth = lw;
        c2.stroke();
      }
      plotLine(histSortedness, "#b83227", 2);
      plotLine(histGlobal, "#1d5b8c", 2.8);

      // Legend
      c2.font = "bold 11px -apple-system, sans-serif";
      c2.fillStyle = "#b83227";
      c2.fillText("— Paper's Adjacent Sortedness (jagged dips)", pL + 6, 14);
      c2.fillStyle = "#1d5b8c";
      c2.fillText("— True Global Order (strictly monotonic)", pL + 285, 14);
    }

    btnExample.addEventListener("click", () =>
      loadArray([1, 4, 5, 2, 3], null, "Textbook 5-tile trap: [1, 4, 5, 2, 3] has only 1 adjacent drop (5→2, Sortedness 80%). Click Step Once to see the first swap drop Sortedness to 60% while Global Order climbs!")
    );
    btnRandom.addEventListener("click", () =>
      loadArray(shuffle(Array.from({ length: 18 }, (_, i) => i + 1)), null, "18-tile shuffled Bubble sort (0 frozen cells). Click Play and watch dozens of red 'Delayed Gratification' dips while the blue global curve climbs in a perfect straight line.")
    );
    btnFrozen.addEventListener("click", () => {
      const a = shuffle(Array.from({ length: 18 }, (_, i) => i + 1));
      const fVal = a[9];
      loadArray(a, fVal, `18-tile Bubble sort with 1 immovable Frozen WALL (value ${fVal} at slot 9). Watch: the wall splits the array into two rooms — nothing can ever 'go around' it.`);
    });
    btnStep.addEventListener("click", step);
    btnPlay.addEventListener("click", () => {
      if (timer) stop();
      else { btnPlay.textContent = "Pause"; timer = setInterval(step, 90); }
    });
    window.addEventListener("resize", render);
    loadArray([1, 4, 5, 2, 3], null, "Textbook 5-tile trap: [1, 4, 5, 2, 3] has 1 adjacent drop (5→2, Sortedness 80%). Click Step Once: swapping 5 and 2 drops Sortedness to 60% while True Global Order strictly improves!");
  }

  // ==========================================================================
  // DEMO 4: ALGOTYPE CLUSTERING SANDBOX (100-Cell Interactive Lab)
  // ==========================================================================
  function initDemo4() {
    const canvasBars = document.getElementById("demo4-bars");
    const canvasAgg = document.getElementById("demo4-agg");
    const canvasDens = document.getElementById("demo4-dens");
    const presetBtns = document.querySelectorAll("[data-d4-preset]");
    const chkDup = document.getElementById("demo4-dup");
    const btnPlay = document.getElementById("demo4-play");
    const btnReset = document.getElementById("demo4-reset");
    const speedSel = document.getElementById("demo4-speed");
    const mAgg = document.getElementById("demo4-m-agg");
    const mPeak = document.getElementById("demo4-m-peak");
    const mShift = document.getElementById("demo4-m-shift");
    const statusEl = document.getElementById("demo4-status");
    if (!canvasBars) return;

    const N = 100;
    const PRESETS = {
      bs: { name: "Bubble + Selection (Original)", a: "Bubble", b: "Selection", colA: "#d95f43", colB: "#2b6cb0", note: "Watch Blue (Selection) rapidly teleport into the LEFT third of the array while Coral (Bubble) is pushed right." },
      bi: { name: "Bubble + Insertion (Original)", a: "Bubble", b: "Insertion", colA: "#d95f43", colB: "#2b6cb0", note: "Watch the Spatial Density bar stay near 50/50 across the middle! Yet Coral (Bubble) zips left & right past immobile Blue (Insertion), forming local clumps." },
      bli: { name: "Bubble (Left-Only) + Insertion", a: "BubbleLeft", b: "Insertion", colA: "#d95f43", colB: "#2b6cb0", note: "Now Bubble can ONLY look left—just like Insertion. Watch the clustering bulge collapse by more than half!" },
      nosort: { name: "No Sorting: Left-Only A vs Balanced B", a: "NoSortL1", b: "NoSortL05", colA: "#d95f43", colB: "#2b6cb0", note: "ZERO sorting logic! Coral only moves left; Blue moves left/right 50/50. Watch pure directional bias segregate Coral left and Blue right." },
      blbr: { name: "Bubble(pR=0.1) + Bubble(pR=0.9)", a: "BubbleP01", b: "BubbleP09", colA: "#d95f43", colB: "#2b6cb0", note: "Same sorting algorithm, opposite directional biases: Coral drifts slightly left, yet sorting order suppresses Aggregation below 0.50!" },
      ctrl: { name: "Control: Bubble + Bubble", a: "Bubble", b: "Bubble", colA: "#d95f43", colB: "#2b6cb0", note: "Negative control: both colors run identical Bubble sort. Aggregation stays near random chance (~0.50)." },
    };

    let presetKey = "bs";
    let cells = [];
    let aggHist = [];
    let swaps = 0;
    let peakAgg = 0;
    let animId = null;

    function stop() {
      if (animId) { cancelAnimationFrame(animId); animId = null; }
      btnPlay.textContent = "Play";
    }

    function reset() {
      stop();
      const p = PRESETS[presetKey];
      const dup = chkDup.checked && presetKey !== "nosort";
      const vals = dup
        ? shuffle(Array.from({ length: N }, (_, i) => Math.floor(i / 10) * 10 + 5))
        : shuffle(Array.from({ length: N }, (_, i) => i + 1));
      const types = shuffle(Array.from({ length: N }, (_, i) => (i < N / 2 ? 0 : 1)));
      cells = vals.map((v, i) => ({
        val: v,
        type: types[i],
        algo: types[i] === 0 ? p.a : p.b,
        ideal: 0,
      }));
      swaps = 0;
      const a0 = aggregationValue(cells.map((c) => c.type));
      aggHist = [a0];
      peakAgg = a0;
      statusEl.textContent = p.note;
      render();
    }

    function isPrefixSorted(idx) {
      let prev = -1;
      for (let k = 0; k < idx; k++) {
        if (cells[k].val < prev) return false;
        prev = cells[k].val;
      }
      return true;
    }

    function stepOneTick() {
      const i = Math.floor(Math.random() * N);
      const c = cells[i];
      const algo = c.algo;
      let swapped = false;

      if (algo === "Bubble" || algo === "BubbleLeft" || algo === "BubbleP01" || algo === "BubbleP09") {
        const pR = algo === "Bubble" ? 0.5 : algo === "BubbleLeft" ? 0.0 : algo === "BubbleP01" ? 0.1 : 0.9;
        const goR = Math.random() < pR;
        const j = goR ? i + 1 : i - 1;
        if (j >= 0 && j < N) {
          if ((goR && c.val > cells[j].val) || (!goR && c.val < cells[j].val)) {
            [cells[i], cells[j]] = [cells[j], cells[i]];
            swapped = true;
          }
        }
      } else if (algo === "Insertion") {
        if (i > 0 && isPrefixSorted(i) && c.val < cells[i - 1].val) {
          [cells[i], cells[i - 1]] = [cells[i - 1], cells[i]];
          swapped = true;
        }
      } else if (algo === "Selection") {
        if (c.ideal !== i && c.ideal < N) {
          if (c.val < cells[c.ideal].val) {
            [cells[i], cells[c.ideal]] = [cells[c.ideal], cells[i]];
            swapped = true;
          } else {
            c.ideal++;
          }
        }
      } else if (algo === "NoSortL1" || algo === "NoSortL05") {
        const goL = algo === "NoSortL1" ? true : Math.random() < 0.5;
        const j = goL ? i - 1 : i + 1;
        if (j >= 0 && j < N) {
          [cells[i], cells[j]] = [cells[j], cells[i]];
          swapped = true;
        }
      }

      if (swapped) {
        swaps++;
        if (swaps % 4 === 0) {
          const a = aggregationValue(cells.map((x) => x.type));
          aggHist.push(a);
          if (a > peakAgg) peakAgg = a;
        }
      }
      return swapped;
    }

    function frame() {
      const speed = Number(speedSel.value);
      const isNoSort = presetKey === "nosort";
      const ticksPerFrame = speed * (presetKey === "bi" || presetKey === "bli" ? 180 : 35);
      let done = false;

      for (let t = 0; t < ticksPerFrame; t++) {
        if (!isNoSort && monotonicityError(cells.map((c) => c.val)) === 0) { done = true; break; }
        if (isNoSort && swaps >= 3500) { done = true; break; }
        stepOneTick();
      }
      render();
      if (done) {
        stop();
        const finalA = aggregationValue(cells.map((x) => x.type));
        statusEl.textContent = `${PRESETS[presetKey].name} finished in ${swaps.toLocaleString()} swaps! Peak Aggregation: ${peakAgg.toFixed(3)}, Final: ${finalA.toFixed(3)}.`;
      } else {
        animId = requestAnimationFrame(frame);
      }
    }

    function render() {
      const p = PRESETS[presetKey];
      const types = cells.map((c) => c.type);
      const curAgg = aggregationValue(types);
      let sumA = 0, cntA = 0, sumB = 0, cntB = 0;
      types.forEach((t, i) => { if (t === 0) { sumA += i; cntA++; } else { sumB += i; cntB++; } });
      const shift = sumA / cntA - sumB / cntB;

      mAgg.textContent = curAgg.toFixed(3);
      mPeak.textContent = peakAgg.toFixed(3);
      mShift.textContent = (shift >= 0 ? "+" : "") + shift.toFixed(1);

      // 1. Main 100-tile bar chart (height = value, color = algotype)
      const { ctx, w, h } = setupHiDPI(canvasBars, 150);
      ctx.clearRect(0, 0, w, h);
      const pad = 10;
      const bw = (w - pad * 2) / N;
      for (let i = 0; i < N; i++) {
        const barH = presetKey === "nosort" ? (h - 38) : Math.max(4, (cells[i].val / 100) * (h - 34));
        ctx.fillStyle = cells[i].type === 0 ? p.colA : p.colB;
        ctx.fillRect(pad + i * bw, h - 22 - barH, Math.max(1.5, bw - 0.8), barH);
      }
      ctx.font = "bold 11px -apple-system, sans-serif";
      ctx.fillStyle = p.colA;
      ctx.fillText(`■ Type A: ${p.a}`, 12, 14);
      ctx.fillStyle = p.colB;
      ctx.fillText(`■ Type B: ${p.b}`, 185, 14);
      ctx.fillStyle = "#525b66";
      ctx.fillText(`Swaps: ${swaps.toLocaleString()}   |   Sortedness: ${sortednessPct(cells.map((c) => c.val)).toFixed(0)}%`, w - 235, 14);
      ctx.font = "10px -apple-system, sans-serif";
      ctx.fillStyle = "#7a828c";
      ctx.fillText("← Left (index 0)", 12, h - 6);
      ctx.textAlign = "right";
      ctx.fillText("Right (index 99) →", w - 12, h - 6);
      ctx.textAlign = "left";

      // 2. Live Aggregation curve
      const { ctx: ca, w: wa, h: ha } = setupHiDPI(canvasAgg, 135);
      ca.clearRect(0, 0, wa, ha);
      const pL = 36, pR = 10, pT = 20, pB = 18;
      const pw = wa - pL - pR, ph = ha - pT - pB;
      // 0.50 dashed line
      const y50 = pT + ph * (1 - (0.5 - 0.35) / 0.65);
      ca.setLineDash([4, 4]);
      ca.strokeStyle = "#9aa3ad";
      ca.beginPath(); ca.moveTo(pL, y50); ca.lineTo(wa - pR, y50); ca.stroke();
      ca.setLineDash([]);
      ca.fillStyle = "#7a828c";
      ca.font = "10px -apple-system, sans-serif";
      ca.fillText("0.50", 6, y50 + 3);
      ca.fillText("1.00", 6, pT + 4);
      ca.fillText("0.35", 6, ha - pB + 3);
      ca.font = "bold 11px -apple-system, sans-serif";
      ca.fillStyle = "#1d2228";
      ca.fillText("Aggregation Value Over Time", pL, 13);

      const denom = Math.max(aggHist.length - 1, 1);
      ca.beginPath();
      aggHist.forEach((v, idx) => {
        const x = pL + (idx / denom) * pw;
        const y = pT + ph * (1 - Math.max(0, Math.min(1, (v - 0.35) / 0.65)));
        if (idx === 0) ca.moveTo(x, y); else ca.lineTo(x, y);
      });
      ca.strokeStyle = "#b83227";
      ca.lineWidth = 2.2;
      ca.stroke();

      // 3. Spatial Density across 10 bins (slots 0-9, 10-19, ..., 90-99)
      const { ctx: cd, w: wd, h: hd } = setupHiDPI(canvasDens, 135);
      cd.clearRect(0, 0, wd, hd);
      const dpL = 34, dpR = 10, dpT = 20, dpB = 22;
      const dpw = wd - dpL - dpR, dph = hd - dpT - dpB;
      const binW = dpw / 10;
      for (let b = 0; b < 10; b++) {
        let cnt0 = 0;
        for (let k = b * 10; k < (b + 1) * 10; k++) if (cells[k].type === 0) cnt0++;
        const frac = cnt0 / 10;
        const bh = frac * dph;
        cd.fillStyle = p.colB;
        cd.fillRect(dpL + b * binW + 2, dpT, binW - 4, dph);
        cd.fillStyle = p.colA;
        cd.fillRect(dpL + b * binW + 2, dpT + (dph - bh), binW - 4, bh);
        cd.fillStyle = "#6c757d";
        cd.font = "9px -apple-system, sans-serif";
        cd.textAlign = "center";
        cd.fillText(`${b * 10}`, dpL + (b + 0.5) * binW, hd - 6);
      }
      cd.textAlign = "left";
      // 50% line
      cd.setLineDash([4, 4]);
      cd.strokeStyle = "#ffffff";
      cd.lineWidth = 1.4;
      cd.beginPath(); cd.moveTo(dpL, dpT + dph / 2); cd.lineTo(wd - dpR, dpT + dph / 2); cd.stroke();
      cd.setLineDash([]);
      cd.fillStyle = "#1d2228";
      cd.font = "bold 11px -apple-system, sans-serif";
      cd.fillText("Spatial Composition (10 Bins: Left → Right)", dpL, 13);
      cd.font = "10px -apple-system, sans-serif";
      cd.fillStyle = "#7a828c";
      cd.fillText("50%", 6, dpT + dph / 2 + 3);
    }

    presetBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        presetKey = btn.getAttribute("data-d4-preset");
        presetBtns.forEach((b) => b.classList.toggle("active-preset", b === btn));
        reset();
      });
    });
    chkDup.addEventListener("change", reset);
    btnPlay.addEventListener("click", () => {
      if (animId) stop();
      else {
        if (presetKey !== "nosort" && monotonicityError(cells.map((c) => c.val)) === 0) reset();
        if (presetKey === "nosort" && swaps >= 3500) reset();
        btnPlay.textContent = "Pause";
        animId = requestAnimationFrame(frame);
      }
    });
    btnReset.addEventListener("click", reset);
    window.addEventListener("resize", render);
    reset();
  }

  // Highlight active TOC item on scroll
  function initTocHighlight() {
    const links = Array.from(document.querySelectorAll(".toc a"));
    const sections = links.map((a) => document.querySelector(a.getAttribute("href"))).filter(Boolean);
    if (!sections.length) return;
    function onScroll() {
      const y = window.scrollY + 110;
      let cur = sections[0];
      for (const s of sections) { if (s.offsetTop <= y) cur = s; }
      links.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#" + cur.id));
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  function initLightbox() {
    const lb = document.createElement("div");
    lb.className = "lightbox";
    const img = document.createElement("img");
    lb.appendChild(img);
    document.body.appendChild(lb);

    document.querySelectorAll(".fig-card img").forEach((el) => {
      el.title = "Click to enlarge";
      el.addEventListener("click", () => {
        img.src = el.src;
        img.alt = el.alt;
        lb.classList.add("open");
      });
    });
    lb.addEventListener("click", () => lb.classList.remove("open"));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") lb.classList.remove("open");
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (!document.getElementById("demo1-canvas")?.closest("[hidden]")) initDemo1();
    if (!document.getElementById("demo2-canvas")?.closest("[hidden]")) initDemo2();
    if (!document.getElementById("demo3-arr")?.closest("[hidden]")) initDemo3();
    if (!document.getElementById("demo4-bars")?.closest("[hidden]")) initDemo4();
    initTocHighlight();
    initLightbox();
  });
})();
