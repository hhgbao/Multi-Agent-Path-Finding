# Reviewer questions | Step 12

## Is the original baseline artificially weakened?

It reproduces a specific deployed communication policy. The server in C9A-net waits for a complete same-tick observation, plans through Hungarian/EECBS and sends one team action at a time. The paper should state this protocol in Methods and distinguish it from buffered execution. In the exploratory suite under N2, C9A-net qualifies no robots, C9A-latest qualifies 77/384 but no teams, and the eight-step buffer with local charging qualifies 322/384 robots and 14/16 teams. D-rule qualifies 191/384 robots and 7/16 teams. These results motivate evaluating protocol choices as part of any architecture comparison. [Main ablation](../../study12/report/ablation.csv)

## Does the N2 result identify the effect of letting timestamps differ?

The N2 traces show that the same-tick barrier gated controller calls in the original implementation. The latest variant also changes ACK and freshness handling, idle-energy estimation and the receiver guard. The paired gains measure the combined new protocol. A minimal single-factor study could keep that wrapper fixed and switch only the input grouping rule. [N2 event audit](../../evidence-step11/traces/n2_link_audit.csv), [new protocol](../protocol.py)

## Why does C9A-net fail at N4 even when all links deliver?

Delay is three ticks in each direction. A new controller cycle requires the previous command’s application and the subsequent physical sample. The 240-tick horizon allows 34 explicit single-step batches. Each locked N4 fixture has a distance-and-charge lower bound of 40–50 steps. A buffer lets many physical steps share one round trip. The eight-step pilot executed 103 steps, whereas C9A-net executed 28 before an energy failure. [N4 bounds](../../evidence-step11/audit/N4_bounds.csv), [matched pilot](../../study12/report/pilot.csv)

## Does the buffer solve reliability for tight batteries?

Several N4 runs ended on a guard veto. In job 230, vehicle_7 had 19.98% charge and the plan requested release at 20%. The server predicted from sample time, then the batch arrived after a delay. Active robots continued draining energy before launch. The receiver blocks such a transition and ends the speculative replica’s run. A stronger next reference would schedule a future launch, model waiting until launch and support rollback to acknowledged execution state. [Replay index](../../study12/audit/replay_index.csv), [per-tick evidence](../../study12/audit/milestones.csv)

## Did the advanced centralized reference gain hidden access to global state?

The server subprocess receives static geometry and requests constructed from delivered reports. Within a buffer it rolls forward its own model predictions. The simulation’s actuator bus separately reads current state to preflight and veto a joint step. The whole simulation therefore assumes a synchronized atomic bus. Independent per-robot packet delivery and safety under split execution remain outside this prototype. [Protocol](../protocol.py), [runner](../runner.py), [information-isolation test](../test_protocol.py)

## Is it fair to enable autonomous charging only in the central ablation?

The shared World still applies the same capacity, service rate, thresholds and EXIT check. The central variant gives an already-docked robot authority to issue charge actions up to its previously assigned target when no buffered step executes. D-rule and D-learn already issue charge actions locally. This is a control-policy ablation within a fixed physical model. In N2 it raises eight-step completion from 12 to 14 of 16 teams and shortens average joint success by 16.33 ticks over 12 pairs. In N4 it does not add a team success. [Paired estimates](../../study12/report/paired.csv), [World rules](../../shared_sim/world.py)

## How many independent observations support the findings?

The pooled count of 16 per profile/method combines two maps, two fleet sizes, two capacities and two energy modes. Within each map, starts, releases, ports and seeds are shared or nested. There are two independent authored development families. H4 was measured on two 16/4 nominal fixtures and reuses H1/H8 rows. Formal extrapolation to new map families needs a locked follow-up with more representative families and network seeds. [Design](../../study12/design.json), [cell summary](../../study12/report/cells.csv)

## Could the learning result be training leakage?

Step 12 intentionally uses development layouts derived from two training families. It uses the frozen DAgger round-1 exported weights with no teacher in the simulation. Thus its ML result is descriptive in-development evidence, not an independent validation. The locked original holdout remains the place to assess the prior out-of-family comparison. The training code uses train and validation splits, and the audit checks split identities and hashes. [Split manifest](../../data-step6/split_manifest.json), [validation selection](../../evidence-step9/validation/validation.json), [audit verification](../../study12/audit/verification.json)

## Why report both team and individual success?

A guard veto or one depletion can terminate a team run while preserving exits already achieved. In N4 the buffered-charge variant has 7/16 qualifying teams and 185/384 qualified exits. D-rule has 8/16 and 203/384. D-learn also has 8/16 but reaches 250/384. Count both. For time, compare only cases in which both teams qualify and publish the counts of the successful cases excluded by that restriction. [Ablation](../../study12/report/ablation.csv), [pair-level rows](../../study12/report/pairs.csv)

## What do zero recorded physical violations establish?

The tests exercise vertex occupancy, swaps, exits, port and buffer conflicts, stale/duplicate packets, incomplete caches, stops, battery, lost ACKs and outage recovery under the implemented assumptions. The pilot and extended results record physical violations separately from preflight or shield interventions. These tests support simulator behavior. Physical certification and universal collision freedom require hardware and model assumptions beyond this benchmark. [Tests](../test_protocol.py), [termination counts](../../study12/report/terminations.csv)

## Can we claim a crossover threshold?

The profiles are qualitatively distinct interventions and the grid has two fleet sizes. A change in ranking across N2 and N4 or across loads is a conditional observation. A threshold would need an ordered parameter sweep, held-out maps with independent network seeds and a preregistered crossover criterion. [Protocol](../protocol.md)

## What result should the audience reproduce first?

Re-run the paired N4 development pilot on the fixture p9-0-n16-m4-nominal with link seed 91700. Compare jobs 12, 13, 14 and 15 using the row and replay index. Follow physical steps, qualified exits and the first terminal event. For a negative case, open jobs 230 and 231 and inspect the charge-capacity guard. [Replay guide and commands](../../README-BUOC-12.md), [replay index](../../study12/audit/replay_index.csv)
