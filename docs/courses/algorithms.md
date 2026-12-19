# EcoSort — Algorithms Course Module & Defense Guide
**Kafrelsheikh University — Faculty of Artificial Intelligence**  
**Course:** Design & Analysis of Algorithms (Chapters 1–7)  

---

## 1. Complete Syllabus-to-Code Mapping

EcoSort integrates **every core paradigm** from Chapters 1 through 7 directly into the live Kafrelsheikh University campus graph ($|V|=12$ faculties, weighted pedestrian corridors derived via Haversine distance):

| Syllabus Chapter | Algorithm / Concept | Implementation in EcoSort | Complexity |
| :--- | :--- | :--- | :---: |
| **Ch. 1 — Understanding Algorithms** | Asymptotic complexity, Min-Heap priority queue | `static/js/algorithms/priority-queue.js` (`BinaryMinHeap`) | `O(log V)` push/pop |
| **Ch. 2 — Searching & Sorting** | Shortest-path graph search (Dijkstra & A* with admissible Haversine heuristic) | `dijkstra.js`, `a-star.js` | `O((V + E) log V)` |
| **Ch. 3 — Divide & Conquer** | Stable Merge Sort ranking all available campus bins by walking distance | `static/js/algorithms/merge-sort.js` | Guaranteed `O(n log n)` |
| **Ch. 4 — Genetic Algorithms Intro** | Metaheuristic evolutionary loop for NP-hard campus optimization | `static/js/algorithms/genetic-algorithm.js` | `O(G · P · N)` |
| **Ch. 5 — Population & Fitness** | **Two Encodings:** Permutation Chromosome (Collector TSP) & Binary Chromosome (Optimal $K$-Bin Placement) | `optimizeCollectorRoute`, `optimizeBinPlacement` | — |
| **Ch. 6 — Selection & Crossover** | **Tournament Selection ($k=3$)** vs **Roulette Wheel**, **Order Crossover (OX)**, Uniform+Repair, Inversion/Swap Mutation, Elitism | `tournamentSelect`, `rouletteWheelSelect`, `orderCrossover`, `mutatePermutation` | — |
| **Ch. 7 — Practical GA Examples** | Live Campus Collector Tour plotted on Canvas + Optimal Smart Station Placement + 30-seed statistical study | `static/js/modules/ga-ui.js`, `scripts/ga_benchmark.py` | ~5.5 ms/run |

---

## 2. Two Practical Genetic Algorithm Problems Solved

### Problem A — Smart Campus Waste Collector Routing (Permutation TSP)
- **Scenario:** When recycling bins fill up across faculties, the campus collection cart must leave the depot (Main Gate or selected node), empty every target faculty exactly once, and return with minimum total pedestrian/cart distance.
- **All-Pairs Distances:** Precomputed via `DijkstraAlgorithm.findShortestPath` over the real weighted campus graph.
- **Chromosome Representation (Ch. 5):** Permutation of target faculty IDs, e.g. `['sci', 'agri', 'pharmacy', ..., 'eng']`.
- **Fitness Function (Ch. 5):**
  $$F(\pi) = \frac{1000}{D_{\text{tour}}(\pi) + 1}$$
- **Operators (Ch. 6):**
  - **Selection:** User-switchable between **Tournament Selection ($k=3$)** and **Roulette Wheel Selection**.
  - **Crossover ($p_c = 0.85$):** **Order Crossover (OX)** — copies a random slice from Parent A and fills remaining positions in Parent B's order, guaranteeing zero duplicate or missing faculties.
  - **Mutation ($p_m = 0.22$):** 70% **Inversion Mutation** (2-opt sub-tour reversal) + 30% **Swap Mutation** to escape local optima.
  - **Elitism ($e = 2$):** Copies top 2 chromosomes unchanged into the next generation, guaranteeing monotonically non-increasing best distance.

### Problem B — Optimal Placement of $K$ New Smart Stations (Binary Chromosome)
- **Scenario:** University administration has budget for $K \in \{1..5\}$ new smart sorting stations across the 12 faculties. Which $K$ faculties minimize demand-weighted average student walking distance?
- **Chromosome Representation (Ch. 5):** Fixed-cardinality binary vector $x \in \{0,1\}^{12}$ with $\sum x_i = K$.
- **Fitness Function:** Inverse of demand-weighted mean shortest walking distance from every faculty to its nearest installed station.
- **Operators (Ch. 6):** Tournament Selection + Uniform Crossover with Cardinality Repair + Swap-Bit Mutation (swaps a `1` and `0` to preserve exact budget $K$).

---

## 3. Empirical 30-Seed Statistical Benchmarks

Generated directly from the authoritative `genetic-algorithm.js` engine via `python scripts/ga_benchmark.py` (`docs/metrics/ga_benchmark.json`):

### A. 12-Faculty Campus Collector TSP (30 Independent Seeds, 80 Generations, Pop=50)

![GA Convergence Curve Across 30 Seeds](../metrics/ga_convergence_chart.png)

| Method | Mean Distance (m) | Std Dev (m) | Best Tour Found (m) | Savings vs Random | Savings vs Greedy | Avg Runtime |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Random Tour Baseline** | 6,271.8 m | — | — | — | — | — |
| **Greedy Nearest-Neighbor** | 4,061.0 m | 0.0 m | 4,061 m | -35.3% | 0.0% | < 1 ms |
| **GA — Roulette Wheel** | 3,507.0 m | ±182.7 m | **3,234 m** | -44.1% | -13.6% | 6.02 ms |
| **GA — Tournament ($k=3$)** | **3,295.7 m** | **±66.6 m** | **3,234 m** | **-47.5%** | **-18.8%** | **5.46 ms** |

**Optimal 3,234 m Campus Loop Found:**  
`Main Gate → Science → Agriculture → Pharmacy → Medicine → Administration → Central Cafeteria → Central Library → Sports Complex → FCI → AI → Engineering → Main Gate`

### B. Optimal New Station Placement (Binary GA vs Random, 30 Seeds)

![Binary GA Bin Placement Chart](../metrics/ga_placement_chart.png)

| Stations ($K$) | Random Mean Walk | **Binary GA Mean Walk** | Best Walk | Reduction | Recommended Faculties (Best) |
| :---: | :---: | :---: | :---: | :---: | :--- |
| **$K = 1$** | 476.5 m | **348.7 m** | 348.7 m | **-26.8%** | Central Cafeteria & Services |
| **$K = 2$** | 326.5 m | **254.3 m** | 254.2 m | **-22.1%** | Engineering, Pharmacy |
| **$K = 3$** | 250.1 m | **192.8 m** | 191.3 m | **-22.9%** | FCI, Science, Central Cafeteria |
| **$K = 4$** | 198.5 m | **158.1 m** | 157.5 m | **-20.4%** | FCI, Science, Central Cafeteria, Medicine |
| **$K = 5$** | 159.9 m | **126.1 m** | 125.5 m | **-21.1%** | Main Gate, FCI, Science, Central Cafeteria, Medicine |

---

## 4. Key Defense Q&A for Algorithms Viva

1. **Why does Tournament Selection outperform Roulette Wheel here (`3295.7 ± 66.6 m` vs `3507.0 ± 182.7 m`)?**  
   Because inverse-distance fitness values $1000/(D+1)$ become numerically close in later generations, causing Roulette Wheel selection pressure to weaken (probabilities flatten). Tournament Selection ($k=3$) is rank-invariant and maintains steady selection pressure, yielding **2.7× lower variance**.
2. **Why use Order Crossover (OX) instead of Single-Point Crossover for the Collector Route?**  
   Standard single-point crossover on permutations produces invalid routes with duplicate faculties and skipped faculties. OX preserves relative gene order from both parents while guaranteeing every faculty appears exactly once.
3. **Why does GA beat Greedy Nearest-Neighbor by 18.8% (`3,295 m` vs `4,061 m`)?**  
   Greedy makes myopic local choices that strand isolated faculties at the end of the tour, forcing an expensive cross-campus backtrack. GA evolves global loop structure via OX + Inversion (2-opt) mutation.
4. **How does EcoSort combine Classical Graph Algorithms with Metaheuristics?**  
   Single-student queries (polynomial problem) use exact **Dijkstra / A\*** with a Binary Min-Heap and **Merge Sort** ($O(n \log n)$). Multi-stop campus collection and facility placement (NP-hard combinatorial problems) use our **Genetic Algorithm** on top of Dijkstra's all-pairs distance matrix.

---

## 5. How to Demo Live & Reproduce

```bash
# 1. Start the app and open http://localhost:5000
python app.py

# 2. Go to Step 3 (Route & Map) -> expand "خيارات خوارزميات التوجيه المتقدمة"
# 3. Scroll to "مُحسّن الخوارزمية الجينية (Genetic Algorithm Optimizer)"
#    - Pick Task (Full Bins TSP / 12-Faculty TSP / Binary K=3 Bin Placement)
#    - Compare Tournament vs Roulette Wheel -> click "تشغيل الخوارزمية الجينية"
#    - Click "عرض مسار الجمع على الخريطة" to animate the GA tour on the Campus Canvas!

# 4. Run automated unit tests & 30-seed benchmark:
node --test tests/test_genetic_algorithm.test.js
python scripts/ga_benchmark.py
```
