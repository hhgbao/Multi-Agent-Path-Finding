# Experimental Protocol · Step 9

## Research questions and hypotheses

- **RQ1.** How do C9A-net and D-rule trade off qualified fleet completion and service time as fleet size, charger count, initial energy and communication change? We expect centralized scheduling to perform well with reliable telemetry and expect the outage penalty to differ between architectures. The direction and location of any crossover are empirical.
- **RQ2.** How much does learned station selection contribute within the decentralized system? Compare D-rule, BC and DAgger on the common development validation suite. Use the validation-selected D-DAgger round 1 checkpoint as D-learn in the main matrix. Test the optional energy/progress supervisor as a single ablation on validation.
- **Central reference.** Report C9A-ideal as a reference with direct state and no simulated network. Analyze network impairment using C9A-net. The systems have different coordination mechanisms and the architecture contrast is a whole-system comparison.

## Run design

The factorial pilot varies 16 and 50 robots, 4 and 8 single-port stations, two initial energy levels, two development layouts, N0 and N5 and three methods. This yields 96 primary runs. Supplementary development fixtures compare 12/3 and 24/6 at nominal energy on one layout and run C9A-ideal on two nominal N0 cases. Compare BC and hybrid on the 15 common validation fixtures. Pilot results guide feasibility and reporting. The Step 6 test remains closed.

A matched key is geometry hash plus case ID, physical release list, policy-independent network profile and network seed. Starts, release schedule and batteries are nested for a fixed board and energy class. Station positions are nested by capacity count. Tight batteries are designed using distances to the first three candidate ports so battery is held constant across station-count variants. Before simulation, every robot must be able to afford at least one static route including pre-release waiting and two points of reserve. This check makes no claim about simultaneous service feasibility.

For confirmatory work use the same frozen methods and profile definitions. The existing Step 6 test supports its frozen 6/10/14-robot layouts. A claim about 16/50 or additional ratios requires a separately registered benchmark manifest with novel map families, independent seeds and matched inputs. Publish that manifest and its hash before running methods on it. The pilot layouts and seeds are development data. Register any N2 and N4 expansion separately.

## Common simulation settings

| Item | Setting |
|---|---|
| Geometry | Identical grid, static walls, starts, port cells, EXIT and fixture hash |
| Observation convention | Tick 1 applies the action decided at the initial state |
| Release | Earliest tick allowed to request, provided SoC is below 30%; 0 and 1 both allow tick 1 |
| Energy | Move costs 0.5, undocked wait costs 0.1 including pre-release, charging adds 5 points/tick up to target |
| Stabilization | 20% short target and 90% full target; policies may differ in when they release or continue |
| Ports, endpoint | One robot per charger, one robot per EXIT cell per tick, qualifying completion at EXIT with at least 50% after full charge |
| Budget | 240 physical ticks for primary methods; 9A EECBS cutoff 2 s and retry allowance 2; ideal reference additionally uses native 35 s wall budget |
| C9A-net | Complete same-tick telemetry barrier, atomic batch downlink, 8-tick telemetry TTL and command expiry; logical controller time can pause |
| N0 / N5 | No injected loss/delay / blackout tick 30 through 49 on network clock starting at 0; protocol-specific base delays remain |
| Metric clock | Pre-action physical state determines first eligible request tick, service timestamp is the first dock tick |

## Metrics and paired analysis

1. Count physical violations, including vertex conflict and edge swap. Report all station and buffer violations as well. Zero observed collisions is a finite-benchmark result.
2. Count all-robot qualified completion, qualified EXIT fraction, robots depleted and team-level timeout or command expiry. Failure contributes to these outcomes even when the run terminates before the common tick budget. Report solver timeouts separately. The C9A-net counter in this pilot records explicit EECBS search_timeout codes. The native ideal runner also recognizes worker timeout flags and timeout messages, so the counters are not pooled.
3. Compute request-to-first-charge time, including travel, for served robots. Report max, linearly interpolated P95, sample size, eligible-but-unserved and total never charged separately. In the pilot, request time means **eligible to request**, even when the server receives telemetry later.
4. Compare makespan in ticks only for matched cases that both methods complete. Show common-success count and success discordance. Make the direction explicit with delta equal to right minus left. Do not compare unrelated success subsets.
5. Report wall-clock time and packet counts and bytes with per-tick or per-robot denominators. Record CPU only for in-process workloads; C9A-net wall time includes solver child work and CPU is blank. Results with early failure can send fewer packets. Byte accounting uses serialized simulator packets and counts transmitted packets prior to loss.

Read metrics in order of physical violations, qualified exits, depleted robots, team success, unserved, worst wait and P95, paired makespan, then execution and network costs. Validation ranking uses the sum of success-only makespans only after ties on the preceding metrics, which includes equal success counts. For conclusions report paired differences by map and run key and avoid ranking based on CPU collected during concurrent runs. For a confirmatory dataset with enough independent map families, use a family-cluster paired bootstrap with a fixed analysis RNG seed (9021) and 10,000 resamples for completion-rate difference and qualified EXIT fraction. Preserve paired variants within each cluster. Report estimates and uncertainty, common-success coverage for makespan, and all family-level results. With two development families report descriptive values only.

A change of winner at one observed load is a crossover in the pilot. Calling it a threshold requires replication across independent maps/seeds, additional levels around the crossover, and reporting simultaneous changes in completion and timing. A fleet-size ratio alone does not control topology, travel distances or absolute traffic.

## Planned limitations

C9A-net is a specific complete-batch protocol, with no command while its barrier is blocked. D-rule and D-learn can act with local sensing. Packet-loss streams are deterministic under the same seed and profile, but recipients and channel types differ. Under N5 both experience an identical outage window if they are still running. Logical controller time and physical time diverge under N5. The physical release clock is used only when received by the replica. At N0 the designated legacy fixture uses frozen matching solver requests and responses; the finding is limited to that trace. Native C9A-ideal live pilot runs provide an additional smoke comparison, with timing-sensitive solver results possible. P95 and makespan compare survivors and need the separate service/completion counts for interpretation. The simulation grid is discrete and the release schedule gates charging requests while bodies occupy their start cells. The tight battery check is single-robot feasibility. DAgger labels and capacity generalization have the limitations described in Bước 8.

