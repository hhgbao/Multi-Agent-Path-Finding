# Centralized vs. decentralized multi-robot charging under degraded communication

Simulation code, benchmark, trained checkpoints and paper source for comparing a **centralized** coordinator
(Hungarian assignment + EECBS path planning, run over a simulated network: **C9A-net**) with a **decentralized**
controller (**D-rule**, plus the learned variants **D-BC** and **D-learn**) on a battery-charging task.

> Tóm tắt tiếng Việt ở cuối file này.

## The task

A team of robots on a 4-connected grid must charge at stations that serve one robot at a time and then reach a common
EXIT cell within 240 ticks. A team succeeds only if the **last** robot also exits with at least 50% state of charge (SoC),
so one abandoned robot fails the whole team. Four network profiles are applied to every packet between robots,
stations and the central server:

| Profile | Meaning |
|---|---|
| N0 | ideal network |
| N2 | 30% packet loss (seeded) |
| N4 | +3 ticks delay on every link |
| N5 | complete blackout in network ticks 30 to 49 |

## Systems compared

| Name | Role |
|---|---|
| C9A-ideal | centralized reference, reads the true state, no network. Also the offline expert for D-BC / D-learn |
| **C9A-net** | **baseline**: the same centralized algorithms behind the simulated network (waits for a complete same-tick report set, sends one atomic one-step command batch) |
| **D-rule** | decentralized, rule-based station selection; every robot sees only its own LocalView |
| D-BC | D-rule with the station score replaced by an MLP trained by behavior cloning from C9A-ideal |
| D-learn | D-BC refined with DAgger (round 1) |

Movement, charging actions and the safety guard are rule-based and identical in all decentralized variants.

## Headline results (confirmatory benchmark, branch B: 432 paired runs)

Qualified teams out of 36 per cell (every robot exits with at least 50% SoC within 240 ticks, no physical violation):

| Network | C9A-net | D-rule | D-learn |
|---|---|---|---|
| N0 | 25 | 7 | 10 |
| N2 | 0 | 9 | 11 |
| N4 | 0 | 9 | 10 |
| N5 | 23 | 6 | 9 |

- No physical violation in any of the 462 registered runs.
- The centralized baseline fails under N2 and N4 because of its protocol: it needs a complete same-tick report set
  (probability about 0.23% under 30% loss with 17 sources) and allows one command step per batch (at most 34 batches
  fit in 240 ticks under N4, while the lower bound is 40 to 50).
- A development ablation shows that changing the centralized protocol (8-step command buffer plus local charging)
  reaches 14/16 teams under N2 versus 7/16 for D-rule, so the gap is about the protocol, not centralization itself.
- A computational advantage of the decentralized controller is **not** demonstrated: wall time, decision latency and
  bytes are measured at different scopes and runs shared a machine.

Full numbers: `paper/C9A-Step13-IROS-Report.pdf`, `evidence-step10/report/`, `study12/report/`.

## Repository layout

```
.
├── shared_sim/ local_sim/ integration/   simulation world, LocalView, centralized/decentralized adapters
├── bc_agent.py bc_features.py            learned station scorer (inference, feature extraction)
├── train7.py train8.py                   behavior cloning (step 7) and DAgger (step 8)
├── benchmark9*.py freeze9.py plan10.py   benchmark protocol, case generation, frozen design
├── run10.py dispatch10.py report10.py    confirmatory benchmark runner and report
├── s12/ step11/                          ablation study (step 12) and results checks (step 11)
├── tests/                                unit and protocol tests
├── checkpoints/                          BC and DAgger checkpoints (also on Hugging Face)
├── evidence-step10/report/               aggregated results of the 462-run benchmark (CSV, figures)
├── study12/report/                       aggregated ablation results
├── *.lock.json step9.lock.json           frozen configuration with hashes
├── README-BUOC-1..12.md  NETWORK.md      step-by-step documentation (Vietnamese)
├── paper/                                LaTeX source, figures, compiled PDF
└── handoff/                              acceptance sheet and cross-check CSV
```

Heavy artifacts (per-run JSON rows, replays, expert datasets, DAgger data) are **not** in this repository.
They live in the Hugging Face dataset and are downloaded into the same relative paths (see below).

## Setup

Developed and tested on **Windows 11 with Python 3.13**.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-step9.txt   # mesa, numpy, scipy
```

The centralized baseline needs EECBS (C++). It ships inside the legacy centralized system archive
`multi-robot-windows-moc-4-centralized-hop-nhat-9a.zip` (SHA-256
`d2b8072ba38c1010f1cb8025e51a4a0865b54eb0ccca33ae511f03bd4e4e29d2`), attached to the GitHub release.
Put the archive next to the scripts; `centralized.lock.json` records the expected hash. EECBS has its own
license (research and non-profit use, see below).

## Download the large data

```bash
pip install huggingface_hub
python scripts/download_data.py --dataset hhgbao/charging-mapf-benchmark
```

This restores `evidence-step10/`, `study12/`, `data-step6/`, `dagger8/` and the other evidence folders in place.

## Reproduce

```powershell
# tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# step 10: confirmatory benchmark (re-run from the frozen manifest, resumable)
.\.venv\Scripts\python.exe .\freeze9.py
.\.venv\Scripts\python.exe .\run10.py --smoke --out '.\Smoke Step 10'
.\.venv\Scripts\python.exe .\dispatch10.py --out '.\Benchmark lap lai' --central 4 --local 6
.\.venv\Scripts\python.exe .\report10.py --execution '.\Benchmark lap lai' --out '.\Report lap lai'

# replay one run (job number from replay_selection.json)
.\.venv\Scripts\python.exe .\run10.py --out '.\Replay 0027' --replay 27

# step 11 / 12 checks
py -3.13 -B -X utf8 .\step11\check11.py
py -3.13 -B -X utf8 -m s12.check
py -3.13 -B -X utf8 -m s12.package --verify
```

Notes:
- Absolute wall-clock times depend on the machine. Do not use timings from runs with different parallelism as a hardware benchmark.
- Training from scratch (not needed for the benchmark): `train7.py` (BC) and `train8.py` (DAgger); see `README-BUOC-7.md` and `README-BUOC-8.md`.
- Per-step documentation is in `README-BUOC-N.md` (Vietnamese). `README-ORIGINAL-STEP10.md` is the original step-10 readme.

## Data format

Each benchmark job writes `rows/NNNN.json` (fixture SHA, network seed, method, all metrics) and a compressed replay
`replays/NNNN.json.gz` with per-tick observations, proposals, executed actions, true state and packets.
`evidence-step10/report/runs.csv` has one row per run; main columns: `case`, `family`, `robots`, `stations`, `energy`,
`method`, `network`, `outcome`, `success`, `makespan`, `qualified_exits`, `dead`, `violations`, `wait_max`, `wait_p95`,
`unserved`, `solver_calls`, `solver_timeouts`, `episode_timeout`, `wall_s`, `cpu_s`, `bytes`.

Definitions: `episode_timeout` = the run ended at the 240-tick budget without completing; `solver_timeouts` = EECBS searches
that hit the 2 s per-search limit. Per-robot exit times are not logged, so Sum of Costs is not available from the CSVs.

## Limitations

Three confirmatory map families with one placement/network seed each (results are descriptive, no confidence intervals);
a discrete-grid simulator with fixed battery model; the baseline represents one specific centralized protocol;
the ablation was run on development families only; the EECBS solver CPU time is not included in the wall-time comparison.

## License

- Code and documentation: **MIT** (see `LICENSE`).
- Data and checkpoints on Hugging Face: MIT as well.
- EECBS (inside the legacy archive attached to the release) is **not** covered by this license. It is Copyright The University of
  Southern California, free for educational, research and non-profit use; commercial use needs permission from USC.
  Keep its `license.md` with any copy. Results that depend on EECBS therefore inherit that restriction for commercial use.
- `paper/ieeeconf.cls` is the IEEE conference class file under its own terms.

## Citation

```bibtex
@misc{charging_mapf_2026,
  title  = {Centralized versus decentralized multi-robot charging under degraded communication},
  author = {hhgbao},
  year   = {2026},
  note   = {Code, benchmark and checkpoints},
  url    = {https://github.com/hhgbao/Multi-Agent-Path-Finding}
}
```

---

## Tóm tắt tiếng Việt

Repo này so sánh hệ điều phối **tập trung** (Hungarian + EECBS chạy qua mạng mô phỏng, tên **C9A-net**, là baseline) với hệ
**phi tập trung** (**D-rule** theo luật, **D-BC** và **D-learn** học chọn trạm sạc từ chuyên gia tập trung) cho bài toán
sạc pin nhiều robot dưới bốn điều kiện mạng (N0, N2, N4, N5). Benchmark xác nhận gồm 462 lượt, không có vi phạm vật lý.
Baseline tốt hơn khi mạng ổn định hoặc chỉ gián đoạn ngắn (25/36 so với 7/36 đội ở N0), còn khi mất gói hoặc trễ kéo dài
baseline không hoàn thành đội nào (0/36) trong khi D-rule hoàn thành 9/36, do giao thức của baseline (chờ đủ báo cáo cùng tick,
mỗi lô một bước). Chưa chứng minh được lợi thế về tính toán của hệ phi tập trung.

Mã nguồn, tài liệu và kết quả tổng hợp nằm ở GitHub; dữ liệu nặng (rows, replay, dataset chuyên gia) và checkpoint nằm ở
Hugging Face. Tài liệu từng bước viết bằng tiếng Việt trong `README-BUOC-1..12.md`. Chạy trên Windows 11, Python 3.13.
