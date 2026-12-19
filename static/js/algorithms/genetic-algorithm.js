/**
 * =========================================================================================
 * الخوارزمية الجينية لتحسين مسارات الجمع وتوزيع الحاويات (Genetic Algorithm - GA)
 * =========================================================================================
 * تغطي بالكامل فصول الخوارزميات الجينية (Chapters 4–7):
 * 1. تمثيل الكروموسوم (Population Representation):
 *    - Permutation Encoding لمسار عربية جمع القمامة (Collector Routing / TSP).
 *    - Binary Encoding (بطول 12 وعدد ثابت K من الآحاد) لتوزيع K حاوية جديدة بالجامعة.
 * 2. دالة الملاءمة (Fitness Function):
 *    - F(tour) = 1000 / (totalDistance + 1) مع خيار أولوية للحاويات الممتلئة.
 *    - F(bins) = 1000 / (weightedAvgWalkDistance + 1).
 * 3. الانتخاب (Selection): Tournament Selection (k=3) و Roulette Wheel Selection.
 * 4. التزاوج (Crossover): Order Crossover (OX) للكروموسومات التبديلية + Cardinality-Preserving Uniform.
 * 5. الطفرة (Mutation): Inversion / Swap Mutation + النخبوية (Elitism).
 * =========================================================================================
 */

var _DijkstraRef = (typeof DijkstraAlgorithm !== 'undefined')
    ? DijkstraAlgorithm
    : ((typeof window !== 'undefined' && window.DijkstraAlgorithm) ? window.DijkstraAlgorithm : null);

if (!_DijkstraRef && typeof require === 'function') {
    try {
        const mod = require('./dijkstra.js');
        _DijkstraRef = mod.DijkstraAlgorithm || mod;
    } catch (_) {}
}

class GeneticAlgorithm {
    /**
     * مولد أرقام عشوائية قابل للتكرار (Mulberry32 PRNG) لأغراض التجارب والاختبارات الأكاديمية
     */
    static createRng(seed) {
        if (seed === undefined || seed === null) {
            return () => Math.random();
        }
        let s = (Number(seed) >>> 0) || 1;
        return () => {
            s |= 0;
            s = (s + 0x6D2B79F5) | 0;
            let t = Math.imul(s ^ (s >>> 15), 1 | s);
            t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
            return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
        };
    }

    /**
     * بناء مصفوفة أقصر المسافات والمسارات الفعلية بين جميع أزواج العقد عبر ديكسترا (All-Pairs SSSP)
     */
    static buildAllPairsMatrix(graph) {
        const nodes = graph.getAllNodes();
        const distMatrix = new Map();
        const pathMatrix = new Map();

        for (const src of nodes) {
            const dMap = new Map();
            const pMap = new Map();
            const allDist = _DijkstraRef
                ? _DijkstraRef.calculateAllDistances(graph, src.id)
                : new Map();

            for (const dst of nodes) {
                if (src.id === dst.id) {
                    dMap.set(dst.id, 0);
                    pMap.set(dst.id, [src.id]);
                } else {
                    const res = _DijkstraRef
                        ? _DijkstraRef.findShortestPath(graph, src.id, [dst.id])
                        : { totalDistance: Infinity, path: [] };
                    const dist = res && res.totalDistance !== undefined
                        ? res.totalDistance
                        : (allDist.get(dst.id) ?? Infinity);
                    dMap.set(dst.id, dist);
                    pMap.set(dst.id, (res && res.path && res.path.length > 0) ? res.path : [src.id, dst.id]);
                }
            }
            distMatrix.set(src.id, dMap);
            pathMatrix.set(src.id, pMap);
        }

        return { distMatrix, pathMatrix };
    }

    /**
     * تقييم مسافة جولة كاملة (Depot -> stop1 -> stop2 -> ... -> stopK -> Depot)
     */
    static evaluateTourDistance(depotId, permutation, distMatrix, returnToDepot = true) {
        if (!permutation || permutation.length === 0) return 0;
        let total = 0;
        let curr = depotId;

        for (let i = 0; i < permutation.length; i++) {
            const next = permutation[i];
            const d = distMatrix.get(curr)?.get(next);
            total += (d === undefined || d === Infinity) ? 10000 : d;
            curr = next;
        }

        if (returnToDepot) {
            const back = distMatrix.get(curr)?.get(depotId);
            total += (back === undefined || back === Infinity) ? 10000 : back;
        }
        return Math.round(total);
    }

    /**
     * فك جولة المحطات إلى المسار الفعلي خطوة بخطوة عبر ممرات الحرم للرسم على الكانفاس
     */
    static expandTourToCampusPath(depotId, permutation, pathMatrix, returnToDepot = true) {
        if (!permutation || permutation.length === 0) return [depotId];
        const stops = returnToDepot ? [depotId, ...permutation, depotId] : [depotId, ...permutation];
        const fullPath = [depotId];

        for (let i = 0; i < stops.length - 1; i++) {
            const segment = pathMatrix.get(stops[i])?.get(stops[i + 1]) || [stops[i], stops[i + 1]];
            for (let j = 1; j < segment.length; j++) {
                fullPath.push(segment[j]);
            }
        }
        return fullPath;
    }

    /**
     * خط الأساس الجشع (Greedy Nearest-Neighbor) للمقارنة العلمية مع الخوارزمية الجينية
     */
    static greedyNearestNeighborTour(depotId, targetIds, distMatrix, returnToDepot = true) {
        const remaining = new Set(targetIds);
        const order = [];
        let curr = depotId;

        while (remaining.size > 0) {
            let bestNext = null;
            let bestDist = Infinity;
            for (const cand of remaining) {
                const d = distMatrix.get(curr)?.get(cand) ?? Infinity;
                if (d < bestDist) {
                    bestDist = d;
                    bestNext = cand;
                }
            }
            if (bestNext === null) break;
            order.push(bestNext);
            remaining.delete(bestNext);
            curr = bestNext;
        }

        const totalDistance = GeneticAlgorithm.evaluateTourDistance(depotId, order, distMatrix, returnToDepot);
        return { order, totalDistance };
    }

    /**
     * خلط عشوائي (Fisher-Yates Shuffle)
     */
    static shuffle(array, rng) {
        const arr = array.slice();
        for (let i = arr.length - 1; i > 0; i--) {
            const j = Math.floor(rng() * (i + 1));
            const tmp = arr[i];
            arr[i] = arr[j];
            arr[j] = tmp;
        }
        return arr;
    }

    /**
     * الانتخاب بالبطولة (Tournament Selection - Chapter 6)
     */
    static tournamentSelect(scoredPop, rng, tournamentSize = 3) {
        let best = null;
        const n = scoredPop.length;
        const k = Math.min(tournamentSize, n);
        for (let i = 0; i < k; i++) {
            const candidate = scoredPop[Math.floor(rng() * n)];
            if (!best || candidate.fitness > best.fitness) {
                best = candidate;
            }
        }
        return best.chromosome;
    }

    /**
     * الانتخاب بعجلة الروليت (Roulette Wheel / Fitness-Proportionate Selection - Chapter 6)
     */
    static rouletteWheelSelect(scoredPop, rng) {
        let totalFitness = 0;
        for (let i = 0; i < scoredPop.length; i++) {
            totalFitness += scoredPop[i].fitness;
        }
        if (totalFitness <= 0) {
            return scoredPop[Math.floor(rng() * scoredPop.length)].chromosome;
        }
        let pick = rng() * totalFitness;
        for (let i = 0; i < scoredPop.length; i++) {
            pick -= scoredPop[i].fitness;
            if (pick <= 0) {
                return scoredPop[i].chromosome;
            }
        }
        return scoredPop[scoredPop.length - 1].chromosome;
    }

    /**
     * التزاوج المرتب (Order Crossover - OX) للكروموسومات التبديلية (يمنع التكرار وفقدان العقد)
     */
    static orderCrossover(parentA, parentB, rng) {
        const len = parentA.length;
        if (len <= 2) return parentA.slice();

        let start = Math.floor(rng() * len);
        let end = Math.floor(rng() * len);
        if (start > end) {
            const tmp = start;
            start = end;
            end = tmp;
        }

        const child = new Array(len).fill(null);
        const used = new Set();

        for (let i = start; i <= end; i++) {
            child[i] = parentA[i];
            used.add(parentA[i]);
        }

        let writeIdx = (end + 1) % len;
        for (let i = 0; i < len; i++) {
            const gene = parentB[(end + 1 + i) % len];
            if (!used.has(gene)) {
                child[writeIdx] = gene;
                used.add(gene);
                writeIdx = (writeIdx + 1) % len;
            }
        }

        return child;
    }

    /**
     * الطفرة (Inversion Mutation مع Swap Fallback) لكسر الحلول المحلية (Local Optima)
     */
    static mutatePermutation(chromosome, mutationRate, rng) {
        const arr = chromosome.slice();
        const len = arr.length;
        if (len < 2 || rng() >= mutationRate) return arr;

        let i = Math.floor(rng() * len);
        let j = Math.floor(rng() * len);
        while (j === i) {
            j = Math.floor(rng() * len);
        }
        if (i > j) {
            const tmp = i;
            i = j;
            j = tmp;
        }

        // 70% Inversion (2-opt segment reversal), 30% Swap
        if (rng() < 0.7 && (j - i) >= 1) {
            while (i < j) {
                const tmp = arr[i];
                arr[i] = arr[j];
                arr[j] = tmp;
                i++;
                j--;
            }
        } else {
            const tmp = arr[i];
            arr[i] = arr[j];
            arr[j] = tmp;
        }
        return arr;
    }

    /**
     * استخراج العقد التي تحتاج لتفريغ (الحاويات الممتلئة حالياً أو كل الكليات)
     */
    static getCollectionStops(graph, depotId = 'gate', scope = 'full_bins') {
        const allNodes = graph.getAllNodes().filter(n => n.id !== depotId);
        if (scope === 'all_campus') {
            return allNodes.map(n => n.id);
        }

        // عقد تحتوي على حاوية ممتلئة (available === false) أو نسبة امتلاء >= 75%
        const urgent = allNodes
            .filter(n => (n.bins || []).some(b => !b.available || (b.capacity || 0) >= 75))
            .map(n => n.id);

        // إذا كانت كل الحاويات متاحة، نختار أعلى 6 كليات امتلاءً لعرض المسار التوضيحي
        if (urgent.length >= 3) {
            return urgent;
        }

        return allNodes
            .slice()
            .sort((a, b) => {
                const maxA = Math.max(...(a.bins || []).map(x => x.capacity || 0), 0);
                const maxB = Math.max(...(b.bins || []).map(x => x.capacity || 0), 0);
                return maxB - maxA;
            })
            .slice(0, Math.min(6, allNodes.length))
            .map(n => n.id);
    }

    /**
     * المسألة الأولى: تحسين مسار عربية جمع القمامة بالخوارزمية الجينية (Collector Route TSP GA)
     */
    static optimizeCollectorRoute(graph, options = {}) {
        const startTime = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
        const {
            depotId = 'gate',
            scope = 'full_bins', // 'full_bins' | 'all_campus'
            targetNodeIds = null,
            populationSize = 40,
            generations = 60,
            crossoverRate = 0.85,
            mutationRate = 0.2,
            selectionMethod = 'tournament', // 'tournament' | 'roulette'
            elitismCount = 2,
            returnToDepot = true,
            seed = null
        } = options;

        const rng = GeneticAlgorithm.createRng(seed);
        const { distMatrix, pathMatrix } = GeneticAlgorithm.buildAllPairsMatrix(graph);

        const stops = Array.isArray(targetNodeIds) && targetNodeIds.length > 0
            ? targetNodeIds.filter(id => id !== depotId)
            : GeneticAlgorithm.getCollectionStops(graph, depotId, scope);

        if (stops.length === 0) {
            return {
                algorithm: 'Genetic Algorithm (Collector TSP)',
                depotId,
                stops: [],
                bestOrder: [],
                fullCampusPath: [depotId],
                bestDistance: 0,
                greedyDistance: 0,
                randomAvgDistance: 0,
                improvementOverRandomPct: 0,
                improvementOverGreedyPct: 0,
                convergenceHistory: [],
                executionTimeMs: 0,
                config: { populationSize, generations, crossoverRate, mutationRate, selectionMethod, elitismCount, scope }
            };
        }

        // 1. خطوط الأساس (Greedy Nearest Neighbor & Random Baseline)
        const greedy = GeneticAlgorithm.greedyNearestNeighborTour(depotId, stops, distMatrix, returnToDepot);

        // 2. تهيئة الجيل الأول (Initial Random Population)
        let population = [];
        for (let i = 0; i < populationSize; i++) {
            population.push(GeneticAlgorithm.shuffle(stops, rng));
        }

        const scorePopulation = (pop) => {
            return pop.map(chrom => {
                const distance = GeneticAlgorithm.evaluateTourDistance(depotId, chrom, distMatrix, returnToDepot);
                const fitness = 1000.0 / (distance + 1.0);
                return { chromosome: chrom, distance, fitness };
            }).sort((a, b) => a.distance - b.distance);
        };

        let scored = scorePopulation(population);
        const randomAvgDistance = Math.round(
            scored.reduce((acc, item) => acc + item.distance, 0) / scored.length
        );

        const convergenceHistory = [];
        let globalBest = scored[0];

        // 3. دورة التطور عبر الأجيال (Selection -> OX Crossover -> Mutation -> Elitism)
        for (let gen = 0; gen < generations; gen++) {
            const avgDist = Math.round(
                scored.reduce((acc, item) => acc + item.distance, 0) / scored.length
            );
            if (scored[0].distance < globalBest.distance) {
                globalBest = scored[0];
            }
            convergenceHistory.push({
                generation: gen,
                bestDistance: globalBest.distance,
                avgDistance: avgDist,
                bestFitness: Number(globalBest.fitness.toFixed(4))
            });

            const nextPop = [];
            // النخبوية: نقل أفضل الكروموسومات مباشرة للجيل التالي
            const elites = Math.min(elitismCount, scored.length);
            for (let e = 0; e < elites; e++) {
                nextPop.push(scored[e].chromosome.slice());
            }

            while (nextPop.length < populationSize) {
                const parentA = selectionMethod === 'roulette'
                    ? GeneticAlgorithm.rouletteWheelSelect(scored, rng)
                    : GeneticAlgorithm.tournamentSelect(scored, rng, 3);
                const parentB = selectionMethod === 'roulette'
                    ? GeneticAlgorithm.rouletteWheelSelect(scored, rng)
                    : GeneticAlgorithm.tournamentSelect(scored, rng, 3);

                let child = (rng() < crossoverRate)
                    ? GeneticAlgorithm.orderCrossover(parentA, parentB, rng)
                    : parentA.slice();

                child = GeneticAlgorithm.mutatePermutation(child, mutationRate, rng);
                nextPop.push(child);
            }

            population = nextPop;
            scored = scorePopulation(population);
        }

        if (scored[0].distance < globalBest.distance) {
            globalBest = scored[0];
        }
        convergenceHistory.push({
            generation: generations,
            bestDistance: globalBest.distance,
            avgDistance: Math.round(scored.reduce((acc, item) => acc + item.distance, 0) / scored.length),
            bestFitness: Number(globalBest.fitness.toFixed(4))
        });

        const fullCampusPath = GeneticAlgorithm.expandTourToCampusPath(
            depotId,
            globalBest.chromosome,
            pathMatrix,
            returnToDepot
        );

        const endTime = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
        const improvementOverRandomPct = randomAvgDistance > 0
            ? Number((((randomAvgDistance - globalBest.distance) / randomAvgDistance) * 100).toFixed(1))
            : 0;
        const improvementOverGreedyPct = greedy.totalDistance > 0
            ? Number((((greedy.totalDistance - globalBest.distance) / greedy.totalDistance) * 100).toFixed(1))
            : 0;

        return {
            algorithm: 'Genetic Algorithm (Collector TSP)',
            depotId,
            stops,
            bestOrder: globalBest.chromosome,
            tourStops: returnToDepot ? [depotId, ...globalBest.chromosome, depotId] : [depotId, ...globalBest.chromosome],
            fullCampusPath,
            bestDistance: globalBest.distance,
            bestFitness: Number(globalBest.fitness.toFixed(4)),
            greedyOrder: greedy.order,
            greedyDistance: greedy.totalDistance,
            randomAvgDistance,
            improvementOverRandomPct,
            improvementOverGreedyPct,
            convergenceHistory,
            executionTimeMs: Number((endTime - startTime).toFixed(2)),
            config: {
                populationSize,
                generations,
                crossoverRate,
                mutationRate,
                selectionMethod,
                elitismCount,
                scope
            }
        };
    }

    /**
     * المسألة الثانية: توزيع K حاوية ذكية جديدة بتمثيل Binary Chromosome (Chapter 5 Practical GA)
     * يقلل متوسط مسافة المشي الموزونة بكثافة الطلاب عبر جميع كليات الجامعة الـ 12.
     */
    static optimizeBinPlacement(graph, kNewBins = 3, options = {}) {
        const startTime = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
        const {
            populationSize = 36,
            generations = 45,
            mutationRate = 0.25,
            selectionMethod = 'tournament',
            elitismCount = 2,
            seed = null
        } = options;

        const rng = GeneticAlgorithm.createRng(seed);
        const nodes = graph.getAllNodes();
        const n = nodes.length;
        const k = Math.max(1, Math.min(kNewBins, n));
        const { distMatrix } = GeneticAlgorithm.buildAllPairsMatrix(graph);

        // أوزان كثافة الطلاب التقديرية حسب فئة المبنى (خدمي/بوابة > تقني > طبي)
        const demandWeights = nodes.map(node => {
            if (node.category === 'service' || node.id === 'gate') return 1.5;
            if (node.category === 'tech') return 1.25;
            return 1.0;
        });
        const totalDemand = demandWeights.reduce((a, b) => a + b, 0);

        const createRandomBinary = () => {
            const bits = new Array(n).fill(0);
            const idx = GeneticAlgorithm.shuffle(Array.from({ length: n }, (_, i) => i), rng);
            for (let i = 0; i < k; i++) bits[idx[i]] = 1;
            return bits;
        };

        const repairBinaryK = (bits) => {
            const arr = bits.slice();
            const ones = [];
            const zeros = [];
            for (let i = 0; i < arr.length; i++) {
                if (arr[i] === 1) ones.push(i);
                else zeros.push(i);
            }
            while (ones.length > k) {
                const pos = Math.floor(rng() * ones.length);
                const drop = ones.splice(pos, 1)[0];
                arr[drop] = 0;
                zeros.push(drop);
            }
            while (ones.length < k && zeros.length > 0) {
                const pos = Math.floor(rng() * zeros.length);
                const add = zeros.splice(pos, 1)[0];
                arr[add] = 1;
                ones.push(add);
            }
            return arr;
        };

        const evaluatePlacement = (bits) => {
            const selectedIds = [];
            for (let i = 0; i < n; i++) {
                if (bits[i] === 1) selectedIds.push(nodes[i].id);
            }
            let weightedSum = 0;
            for (let i = 0; i < n; i++) {
                let minD = Infinity;
                for (let j = 0; j < selectedIds.length; j++) {
                    const d = distMatrix.get(nodes[i].id)?.get(selectedIds[j]) ?? Infinity;
                    if (d < minD) minD = d;
                }
                weightedSum += demandWeights[i] * (minD === Infinity ? 1000 : minD);
            }
            const avgWalk = weightedSum / totalDemand;
            return {
                chromosome: bits,
                avgWalkMeters: Number(avgWalk.toFixed(1)),
                fitness: 1000.0 / (avgWalk + 1.0)
            };
        };

        let pop = Array.from({ length: populationSize }, createRandomBinary);
        let scored = pop.map(evaluatePlacement).sort((a, b) => a.avgWalkMeters - b.avgWalkMeters);
        const randomAvgWalkMeters = Number(
            (scored.reduce((acc, s) => acc + s.avgWalkMeters, 0) / scored.length).toFixed(1)
        );

        let globalBest = scored[0];
        const convergenceHistory = [];

        for (let gen = 0; gen < generations; gen++) {
            const avgWalk = Number((scored.reduce((acc, s) => acc + s.avgWalkMeters, 0) / scored.length).toFixed(1));
            if (scored[0].avgWalkMeters < globalBest.avgWalkMeters) {
                globalBest = scored[0];
            }
            convergenceHistory.push({
                generation: gen,
                bestDistance: globalBest.avgWalkMeters,
                avgDistance: avgWalk,
                bestFitness: Number(globalBest.fitness.toFixed(4))
            });

            const nextPop = [];
            const elites = Math.min(elitismCount, scored.length);
            for (let e = 0; e < elites; e++) nextPop.push(scored[e].chromosome.slice());

            while (nextPop.length < populationSize) {
                const pA = selectionMethod === 'roulette'
                    ? GeneticAlgorithm.rouletteWheelSelect(scored, rng)
                    : GeneticAlgorithm.tournamentSelect(scored, rng, 3);
                const pB = selectionMethod === 'roulette'
                    ? GeneticAlgorithm.rouletteWheelSelect(scored, rng)
                    : GeneticAlgorithm.tournamentSelect(scored, rng, 3);

                // Uniform Crossover + Repair to exact K ones
                let child = pA.map((bit, i) => (rng() < 0.5 ? bit : pB[i]));
                child = repairBinaryK(child);

                // Swap-Bit Mutation (swaps one '1' with one '0')
                if (rng() < mutationRate && k < n) {
                    const ones = [];
                    const zeros = [];
                    for (let i = 0; i < n; i++) {
                        if (child[i] === 1) ones.push(i);
                        else zeros.push(i);
                    }
                    if (ones.length > 0 && zeros.length > 0) {
                        const i1 = ones[Math.floor(rng() * ones.length)];
                        const i0 = zeros[Math.floor(rng() * zeros.length)];
                        child[i1] = 0;
                        child[i0] = 1;
                    }
                }
                nextPop.push(child);
            }

            pop = nextPop;
            scored = pop.map(evaluatePlacement).sort((a, b) => a.avgWalkMeters - b.avgWalkMeters);
        }

        if (scored[0].avgWalkMeters < globalBest.avgWalkMeters) {
            globalBest = scored[0];
        }
        convergenceHistory.push({
            generation: generations,
            bestDistance: globalBest.avgWalkMeters,
            avgDistance: Number((scored.reduce((acc, s) => acc + s.avgWalkMeters, 0) / scored.length).toFixed(1)),
            bestFitness: Number(globalBest.fitness.toFixed(4))
        });

        const selectedNodes = nodes
            .filter((_, i) => globalBest.chromosome[i] === 1)
            .map(node => ({ id: node.id, name: node.name, nameEn: node.nameEn || node.name }));

        const endTime = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
        const walkReductionPct = randomAvgWalkMeters > 0
            ? Number((((randomAvgWalkMeters - globalBest.avgWalkMeters) / randomAvgWalkMeters) * 100).toFixed(1))
            : 0;

        return {
            algorithm: 'Genetic Algorithm (Binary Bin Placement)',
            kNewBins: k,
            bestChromosome: globalBest.chromosome,
            selectedNodes,
            bestAvgWalkMeters: globalBest.avgWalkMeters,
            randomAvgWalkMeters,
            walkReductionPct,
            convergenceHistory,
            executionTimeMs: Number((endTime - startTime).toFixed(2)),
            config: { populationSize, generations, mutationRate, selectionMethod, elitismCount }
        };
    }
}

if (typeof window !== 'undefined') {
    window.GeneticAlgorithm = GeneticAlgorithm;
}
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { GeneticAlgorithm };
}
