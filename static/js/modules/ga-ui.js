/**
 * =========================================================================================
 * واجهة الخوارزمية الجينية (Genetic Algorithm Optimizer UI) - EcoSort Step 3
 * =========================================================================================
 * تتيح للجنة المناقشة اختبار الخوارزمية الجينية مباشرة على خريطة جامعة كفر الشيخ:
 * 1. مسار عربية جمع القمامة (Collector Route TSP - Permutation Encoding + OX + Inversion).
 * 2. توزيع K حاوية ذكية جديدة (Optimal Bin Placement - Binary Encoding).
 * 3. مقارنة حية مع Greedy Nearest-Neighbor و Random Baseline + منحنى التقارب (SVG).
 * 4. رسم مسار الجمع المحسّن مباشرة على CampusGraphCanvas.
 * =========================================================================================
 */

class GAOptimizerUI {
    constructor({ graph, getStartNodeId, onPlotTourOnMap, onRestoreStudentRoute, onToast } = {}) {
        this.graph = graph;
        this.getStartNodeId = getStartNodeId;
        this.onPlotTourOnMap = onPlotTourOnMap;
        this.onRestoreStudentRoute = onRestoreStudentRoute;
        this.onToast = onToast;
        this.lastResult = null;
        this.lastTask = null;
        this.bindEvents();
    }

    isEnglish() {
        return typeof document !== 'undefined' && document.documentElement.lang === 'en';
    }

    bindEvents() {
        if (typeof document === 'undefined') return;

        const runBtn = document.getElementById('btn-run-ga');
        if (runBtn) {
            runBtn.addEventListener('click', () => this.runFromControls());
        }

        const plotBtn = document.getElementById('btn-plot-ga-tour');
        if (plotBtn) {
            plotBtn.addEventListener('click', () => {
                if (this.lastResult && this.lastTask !== 'bin_placement' && typeof this.onPlotTourOnMap === 'function') {
                    this.onPlotTourOnMap(this.lastResult);
                    const restoreBtn = document.getElementById('btn-restore-student-route');
                    if (restoreBtn) restoreBtn.classList.remove('hidden');
                }
            });
        }

        const restoreBtn = document.getElementById('btn-restore-student-route');
        if (restoreBtn) {
            restoreBtn.addEventListener('click', () => {
                restoreBtn.classList.add('hidden');
                if (typeof this.onRestoreStudentRoute === 'function') {
                    this.onRestoreStudentRoute();
                }
            });
        }
    }

    updateLanguage() {
        if (this.lastResult && this.lastTask) {
            this.renderResult(this.lastTask, this.lastResult);
        }
    }

    runFromControls() {
        if (typeof window === 'undefined' || !window.GeneticAlgorithm || !this.graph) return;

        const taskEl = document.getElementById('ga-task-select');
        const selEl = document.getElementById('ga-selection-select');
        const genEl = document.getElementById('ga-generations-select');

        const task = taskEl ? taskEl.value : 'collector_full';
        const selectionMethod = selEl ? selEl.value : 'tournament';
        const generations = genEl ? Number(genEl.value) || 60 : 60;

        let result;
        if (task === 'bin_placement') {
            result = window.GeneticAlgorithm.optimizeBinPlacement(this.graph, 3, {
                populationSize: 40,
                generations,
                mutationRate: 0.25,
                selectionMethod,
                elitismCount: 2
            });
        } else {
            const scope = task === 'collector_all' ? 'all_campus' : 'full_bins';
            const depotId = (typeof this.getStartNodeId === 'function' && this.getStartNodeId()) || 'gate';
            result = window.GeneticAlgorithm.optimizeCollectorRoute(this.graph, {
                depotId,
                scope,
                populationSize: 44,
                generations,
                crossoverRate: 0.85,
                mutationRate: 0.22,
                selectionMethod,
                elitismCount: 2,
                returnToDepot: true
            });
        }

        this.lastTask = task;
        this.lastResult = result;
        this.renderResult(task, result);

        if (typeof this.onToast === 'function') {
            const isEn = this.isEnglish();
            if (task === 'bin_placement') {
                this.onToast(
                    isEn ? 'Binary GA Placement Complete' : 'اكتمل توزيع الحاويات بالخوارزمية الجينية',
                    isEn
                        ? `Avg campus walk reduced by ${result.walkReductionPct}% (${result.bestAvgWalkMeters} m).`
                        : `انخفض متوسط المشي بنسبة ${result.walkReductionPct}% ليصل إلى ${result.bestAvgWalkMeters} متر.`,
                    'success'
                );
            } else {
                this.onToast(
                    isEn ? 'GA Collector Tour Optimized' : 'تم تحسين مسار عربية الجمع بالـ GA',
                    isEn
                        ? `Optimal tour: ${result.bestDistance} m (${result.improvementOverRandomPct}% shorter than random).`
                        : `أقصر جولة: ${result.bestDistance} متر (توفير ${result.improvementOverRandomPct}% مقارنة بالعشوائي).`,
                    'success'
                );
            }
        }
    }

    renderConvergenceSvg(history, isEn, isPlacement) {
        if (!history || history.length < 2) return '';

        const width = 440;
        const height = 140;
        const padL = 44;
        const padR = 14;
        const padT = 14;
        const padB = 26;
        const plotW = width - padL - padR;
        const plotH = height - padT - padB;

        const allVals = [];
        history.forEach(h => {
            allVals.push(h.bestDistance, h.avgDistance);
        });
        const minV = Math.min(...allVals);
        const maxV = Math.max(...allVals);
        const span = Math.max(1, maxV - minV);
        const yMin = Math.max(0, minV - span * 0.1);
        const yMax = maxV + span * 0.1;
        const ySpan = Math.max(1, yMax - yMin);
        const maxGen = history[history.length - 1].generation || 1;

        const toX = (gen) => padL + (gen / maxGen) * plotW;
        const toY = (val) => padT + plotH - ((val - yMin) / ySpan) * plotH;

        const bestPoints = history.map(h => `${toX(h.generation).toFixed(1)},${toY(h.bestDistance).toFixed(1)}`).join(' ');
        const avgPoints = history.map(h => `${toX(h.generation).toFixed(1)},${toY(h.avgDistance).toFixed(1)}`).join(' ');

        const unit = isEn ? 'm' : 'م';
        const xLabel = isEn ? `Generations (0 → ${maxGen})` : `الأجيال (0 → ${maxGen})`;
        const yTopLbl = `${Math.round(yMax)}${unit}`;
        const yBotLbl = `${Math.round(yMin)}${unit}`;
        const legendBest = isEn ? (isPlacement ? 'Best Avg Walk' : 'Best Tour') : (isPlacement ? 'أفضل متوسط مشي' : 'أفضل جولة');
        const legendAvg = isEn ? 'Pop. Mean' : 'متوسط الجيل';

        return `
            <svg class="ga-convergence-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="${isEn ? 'Genetic Algorithm Convergence Curve' : 'منحنى تقارب الخوارزمية الجينية'}">
                <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + plotH}" stroke="currentColor" stroke-opacity="0.2" />
                <line x1="${padL}" y1="${padT + plotH}" x2="${padL + plotW}" y2="${padT + plotH}" stroke="currentColor" stroke-opacity="0.2" />
                <line x1="${padL}" y1="${padT}" x2="${padL + plotW}" y2="${padT}" stroke="currentColor" stroke-opacity="0.08" stroke-dasharray="3 3" />
                <polyline fill="none" stroke="#94a3b8" stroke-width="1.6" stroke-dasharray="4 3" points="${avgPoints}" />
                <polyline fill="none" stroke="#059669" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" points="${bestPoints}" />
                <text x="${padL - 5}" y="${padT + 8}" text-anchor="end" font-size="9" fill="currentColor" opacity="0.65">${yTopLbl}</text>
                <text x="${padL - 5}" y="${padT + plotH}" text-anchor="end" font-size="9" fill="currentColor" opacity="0.65">${yBotLbl}</text>
                <text x="${padL + plotW / 2}" y="${height - 5}" text-anchor="middle" font-size="9" fill="currentColor" opacity="0.7">${xLabel}</text>
                <circle cx="${padL + 10}" cy="${padT + 6}" r="3" fill="#059669" />
                <text x="${padL + 17}" y="${padT + 9}" font-size="9" fill="currentColor" opacity="0.85">${legendBest}</text>
                <circle cx="${padL + 105}" cy="${padT + 6}" r="3" fill="#94a3b8" />
                <text x="${padL + 112}" y="${padT + 9}" font-size="9" fill="currentColor" opacity="0.75">${legendAvg}</text>
            </svg>
        `;
    }

    renderResult(task, res) {
        if (typeof document === 'undefined' || !res) return;
        const isEn = this.isEnglish();
        const unit = isEn ? 'm' : 'م';

        const resultsBox = document.getElementById('ga-results-container');
        const kpisBox = document.getElementById('ga-kpis-grid');
        const chartBox = document.getElementById('ga-convergence-chart');
        const chromBox = document.getElementById('ga-chromosome-display');
        const plotBtn = document.getElementById('btn-plot-ga-tour');

        if (resultsBox) resultsBox.classList.remove('hidden');

        if (plotBtn) {
            if (task === 'bin_placement') {
                plotBtn.classList.add('hidden');
            } else {
                plotBtn.classList.remove('hidden');
            }
        }

        // 1. KPIs Grid
        if (kpisBox) {
            kpisBox.innerHTML = '';
            const cards = task === 'bin_placement'
                ? [
                    { lbl: isEn ? 'GA Best Avg Walk' : 'أفضل متوسط مشي (GA)', val: `${res.bestAvgWalkMeters} ${unit}`, hi: true },
                    { lbl: isEn ? 'Random Placement' : 'التوزيع العشوائي', val: `${res.randomAvgWalkMeters} ${unit}` },
                    { lbl: isEn ? 'Walk Reduction' : 'توفير مسافة المشي', val: `${res.walkReductionPct}%`, hi: true },
                    { lbl: isEn ? 'Execution Time' : 'زمن التنفيذ', val: `${res.executionTimeMs} ms` }
                ]
                : [
                    { lbl: isEn ? 'GA Optimal Tour' : 'جولة GA المثلى', val: `${res.bestDistance} ${unit}`, hi: true },
                    { lbl: isEn ? 'Greedy Baseline' : 'الخوارزمية الجشعة', val: `${res.greedyDistance} ${unit}` },
                    { lbl: isEn ? 'Random Mean Tour' : 'متوسط العشوائي', val: `${res.randomAvgDistance} ${unit}` },
                    { lbl: isEn ? 'Saved vs Random' : 'توفير عن العشوائي', val: `${res.improvementOverRandomPct}%`, hi: true },
                    { lbl: isEn ? 'Execution Time' : 'زمن التنفيذ', val: `${res.executionTimeMs} ms` }
                ];

            cards.forEach(c => {
                const el = document.createElement('div');
                el.className = `ga-kpi-chip ${c.hi ? 'ga-kpi-highlight' : ''}`;
                const l = document.createElement('span');
                l.className = 'ga-kpi-lbl';
                l.textContent = c.lbl;
                const v = document.createElement('strong');
                v.className = 'ga-kpi-val';
                v.dir = 'ltr';
                v.textContent = c.val;
                el.appendChild(l);
                el.appendChild(v);
                kpisBox.appendChild(el);
            });
        }

        // 2. Convergence Curve SVG
        if (chartBox) {
            chartBox.innerHTML = this.renderConvergenceSvg(
                res.convergenceHistory,
                isEn,
                task === 'bin_placement'
            );
        }

        // 3. Optimal Chromosome / Sequence Display
        if (chromBox) {
            chromBox.innerHTML = '';
            const header = document.createElement('div');
            header.className = 'ga-chrom-title';

            if (task === 'bin_placement') {
                header.textContent = isEn
                    ? `Optimal Binary Chromosome (K=${res.kNewBins} New Smart Stations):`
                    : `أفضل كروموسوم ثنائي (توزيع ${res.kNewBins} محطات حاويات ذكية جديدة):`;
                chromBox.appendChild(header);

                const bitLine = document.createElement('code');
                bitLine.className = 'ga-bitstring';
                bitLine.dir = 'ltr';
                bitLine.textContent = `[${(res.bestChromosome || []).join(' ')}]`;
                chromBox.appendChild(bitLine);

                const pills = document.createElement('div');
                pills.className = 'ga-stops-list';
                (res.selectedNodes || []).forEach(node => {
                    const chip = document.createElement('span');
                    chip.className = 'ga-stop-chip';
                    chip.textContent = isEn ? node.nameEn : node.name;
                    pills.appendChild(chip);
                });
                chromBox.appendChild(pills);
            } else {
                header.textContent = isEn
                    ? `Optimal Collector Visit Sequence (${res.stops.length} stops, return to depot):`
                    : `أفضل ترتيب لزيارة الكليات وتفريغ الحاويات (${res.stops.length} محطات والعودة للبداية):`;
                chromBox.appendChild(header);

                const pills = document.createElement('div');
                pills.className = 'ga-stops-list';
                const stops = res.tourStops || [];
                const arrow = isEn ? '→' : '←';

                stops.forEach((id, idx) => {
                    const node = this.graph.getNode(id);
                    const chip = document.createElement('span');
                    chip.className = `ga-stop-chip ${idx === 0 || idx === stops.length - 1 ? 'ga-stop-depot' : ''}`;
                    chip.textContent = node ? (isEn ? (node.nameEn || node.name) : node.name) : id;
                    pills.appendChild(chip);

                    if (idx < stops.length - 1) {
                        const sep = document.createElement('span');
                        sep.className = 'ga-stop-arrow';
                        sep.setAttribute('aria-hidden', 'true');
                        sep.textContent = arrow;
                        pills.appendChild(sep);
                    }
                });
                chromBox.appendChild(pills);
            }
        }
    }
}

if (typeof window !== 'undefined') {
    window.GAOptimizerUI = GAOptimizerUI;
}
