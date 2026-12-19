const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('path');

const { CampusGraph } = require(path.join(__dirname, '../static/js/data/campus-graph.js'));
const { DijkstraAlgorithm } = require(path.join(__dirname, '../static/js/algorithms/dijkstra.js'));
global.DijkstraAlgorithm = DijkstraAlgorithm;
const { GeneticAlgorithm } = require(path.join(__dirname, '../static/js/algorithms/genetic-algorithm.js'));

test('GA: Order Crossover (OX) produces valid permutation with no duplicates or missing genes', () => {
    const rng = GeneticAlgorithm.createRng(42);
    const parentA = ['ai', 'fci', 'eng', 'sci', 'med', 'pharm', 'cafeteria'];
    const parentB = ['cafeteria', 'med', 'ai', 'pharm', 'sci', 'fci', 'eng'];

    for (let i = 0; i < 50; i++) {
        const child = GeneticAlgorithm.orderCrossover(parentA, parentB, rng);
        assert.equal(child.length, parentA.length);
        assert.equal(new Set(child).size, parentA.length, 'Child must contain unique nodes');
        for (const gene of parentA) {
            assert.ok(child.includes(gene), `Child missing gene ${gene}`);
        }
    }
});

test('GA: Collector Route TSP (Tournament + Elitism) converges monotonically and beats Random & Greedy', () => {
    const graph = new CampusGraph();
    const res = GeneticAlgorithm.optimizeCollectorRoute(graph, {
        depotId: 'gate',
        scope: 'all_campus',
        populationSize: 50,
        generations: 80,
        crossoverRate: 0.85,
        mutationRate: 0.22,
        selectionMethod: 'tournament',
        elitismCount: 2,
        returnToDepot: true,
        seed: 2026
    });

    assert.equal(res.bestOrder.length, 11, 'Should visit all 11 non-depot faculties');
    assert.equal(new Set(res.bestOrder).size, 11, 'Every faculty visited exactly once');
    assert.equal(res.tourStops[0], 'gate');
    assert.equal(res.tourStops[res.tourStops.length - 1], 'gate');
    assert.ok(res.fullCampusPath.length >= res.tourStops.length);

    // Elitism guarantees bestDistance never worsens across generations
    for (let i = 1; i < res.convergenceHistory.length; i++) {
        assert.ok(
            res.convergenceHistory[i].bestDistance <= res.convergenceHistory[i - 1].bestDistance,
            `Elitism violated at gen ${i}`
        );
    }

    assert.ok(res.bestDistance < res.randomAvgDistance, 'GA must beat random tour mean');
    assert.ok(res.bestDistance <= res.greedyDistance, 'GA should match or beat greedy nearest-neighbor');
});

test('GA: Roulette Wheel selection runs cleanly and improves over random tours', () => {
    const graph = new CampusGraph();
    const res = GeneticAlgorithm.optimizeCollectorRoute(graph, {
        depotId: 'gate',
        scope: 'full_bins',
        populationSize: 40,
        generations: 50,
        selectionMethod: 'roulette',
        seed: 777
    });

    assert.ok(res.stops.length >= 3);
    assert.ok(res.bestDistance <= res.randomAvgDistance);
    assert.ok(res.bestFitness > 0);
});

test('GA: Binary Bin Placement preserves exact cardinality K and reduces average campus walking distance', () => {
    const graph = new CampusGraph();
    const k = 3;
    const res = GeneticAlgorithm.optimizeBinPlacement(graph, k, {
        populationSize: 40,
        generations: 50,
        selectionMethod: 'tournament',
        seed: 1234
    });

    assert.equal(res.bestChromosome.length, graph.getAllNodes().length);
    const onesCount = res.bestChromosome.filter(b => b === 1).length;
    assert.equal(onesCount, k, `Binary chromosome must have exactly K=${k} ones`);
    assert.equal(res.selectedNodes.length, k);
    assert.ok(res.bestAvgWalkMeters < res.randomAvgWalkMeters, 'GA placement must reduce walking distance vs random');
});
