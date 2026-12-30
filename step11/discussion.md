# Interpreting completion, delay and learned dispatch

The following two sections are an English draft for the paper. The mechanism checks are post hoc analyses of the locked runs. They add no trials to the registered comparison.

## Discussion

### RQ1. The type of network impairment changed which system completed more teams

Under nominal communication (N0), C9A-net completed 25 of 36 teams and D-rule completed 7. During a 20-tick outage (N5), the corresponding counts were 23 and 6. The ranking reversed under 30% packet loss (N2) and a three-tick delay per link (N4). D-rule completed 9 of 36 teams under each impairment, whereas C9A-net completed none. Even in N2 and N4, D-rule completed only a quarter of the teams. Its relative advantage therefore leaves a large absolute service deficit.

Two properties of the communication protocol explain why loss and delay deserve separate treatment. C9A-net waits for a report from every robot and one station-status packet carrying the same timestamp. Under N2, reconstructing the deterministic loss schedule and checking it against the logged packet totals gives 130,350 received uplinks out of 187,190 sent. Only jobs 30 and 54 had a complete observation, once each at network tick 171. These jobs share the same placement and link seed, with four and eight ports respectively. In the replay of job 30, the one delivered command advanced the controller by one step without requesting movement or charging. No N2 job invoked the route solver. A packet arriving, a complete observation, an applied command batch and a route search are four distinct events.

Under N4, the route solver ran in every episode, with 322 calls and zero recorded search timeouts. The server admits one outstanding command batch. It discards older observations after the command takes effect. With three ticks in each direction, consecutive batches can take effect only every seven physical ticks. During gaps, undocked robots continue to consume energy. Docked robots gain energy only on an explicit charge action. Seven episodes produced 11 qualified robot exits in total. Of all 36 episodes, 34 ended in depletion and two reached the tick budget.

**A structural limit under N4.** Let H be the 240-tick episode budget, bᵢ the initial charge of robot i, and dᵢ its Manhattan distance from start to EXIT. A robot must reach 90% to be released after full charging, then reach EXIT with at least 50%. Each applied batch can move the robot by at most one cell or add at most five charge points. The two actions cannot coincide for that robot. An optimistic lower bound on the batches required by the team is

$$
L = \max_i \left(d_i+\left\lceil\frac{90-b_i}{5}\right\rceil\right).
$$

Ignoring all walls, station detours, contention and energy drain only makes this bound more favorable to the controller. Across the 36 fixtures, L ranged from 40 to 50 batches. The locked stop-and-wait protocol allows at most ⌊240/7⌋ = 34 batches. Thus even perfect route selection could not yield a qualified team under N4 in these fixtures. This bound depends on the command protocol, charging semantics and budget. A controller that executes several actions per command or charges autonomously between commands would require a new analysis.

The four profiles showed different failure mechanisms. In N0, job 159 recorded one search timeout among 156 calls and still completed at tick 195. The absence of successful teams in N2 and N4 cannot be explained by logged search timeouts. N5 left communication intact outside the outage window. C9A-net required a mean of 22.13 additional ticks on the 23 fixtures it completed under both N0 and N5.

### RQ1. Team coverage and speed answer different questions

Using D-rule minus C9A-net, the mean makespan difference was +18.71 ticks for seven joint successes in N0 and −3.17 for six in N5. All six N5 pairs involved 16 robots. D-rule finished earlier in three and later in three. Seventeen further N5 fixtures succeeded only with C9A-net, and 13 failed with both. No paired makespan exists for N2 or N4. The observed speed difference in N5 applies to a small, selected set of successful teams.

Load and capacity also matter. Under N0 with 50 robots, C9A-net completed 0/6 teams with four ports and 4/6 with eight. D-rule completed none in either group. Under N2 and N4, both methods scored 0/12 teams at 50 robots. D-rule still qualified 80/600 and 79/600 robots, respectively, compared with 0/600 and 2/600 for C9A-net. A zero team-rate difference in those cells is a floor effect. It gives little information about partial service.

### RQ2. Learned dispatch changed the completion–time trade-off

On the original holdout, D-rule completed 7/9 teams, compared with 6/9 each for D-BC and D-learn. The only discordant fixture was s6-f01-n10, where both learned policies ended in battery failure. Relative to D-rule on six joint successes each, D-BC took 3.33 additional ticks on average and D-learn took 1.17. Under the larger design, D-learn added 3, 2, 1 and 3 team successes relative to D-rule in N0, N2, N4 and N5, respectively, out of 36 per profile. The corresponding mean time penalties were 7.57, 8.86, 15.00 and 14.40 ticks on 7, 7, 8 and 5 joint successes. In N2, four teams succeeded only with D-learn and two only with D-rule. The net gain therefore conceals regressions on individual fixtures. At 50 robots, D-learn completed just one team in N2 and none under the other three profiles.

The learned component ranks stations and can defer a decision subject to local safeguards. It shares the motion, service and safety logic with the rule-based policy. Branch B measures the change associated with this deployed checkpoint relative to D-rule. Only Branch A compares behavior cloning directly with the selected DAgger checkpoint. Changing map families, port counts and battery distributions between branches prevents attribution of the reversal to fleet size alone.

## Threats to validity

- **Dependence and precision.** Branch B used three authored families with one placement seed and one network seed per family. The 36 fixtures per profile reuse these families, nested starts, release schedules and nested station sets. A fixed load × capacity × energy × network cell contains three family-level observations. Pooled percentages describe this balanced design. Individual exits and matched variants are dependent. The protocol specified descriptive results, so all heatmap cells have limited evidence for generalization.
- **Construct validity.** C9A-net and D-rule differ in assignment, routing, service management, information access and message semantics. The comparison evaluates these deployed systems. Per-packet loss with a shared seed does not impose identical losses on every robot. The local policy retains static geometry, onboard sensing and direct dock status at its current cell. N0 removes injected impairments while retaining native channel delays. In N4, local peer message lifetime also increases by the injected delay. An alternative communication protocol evaluated on development maps must remain separate from the confirmatory estimates.
- **Endpoint selection.** An episode stops on the first detected depletion, potentially censoring other robots. Counts of qualified exits include partial successes before termination. Time to first dock includes travel, starts at request eligibility and excludes unserved robots. A profile with no service has undefined waiting times. Joint-success makespan excludes failed pairs, and eligible pairs differ between profiles. Recovery events and timing scopes also differ between architectures. Central CPU totals are unavailable because solver child time is excluded.
- **Generalization.** The simulation assumes a discrete grid, fixed energy costs and a finite budget. An isolated route to a charger does not guarantee simultaneous feasibility. The absence of observed safety violations in 462 runs cannot establish hardware safety. To claim a crossover threshold, specify a practically meaningful difference before further evaluation, sample independent families and multiple seeds around the candidate boundary, and quantify uncertainty in matched differences while preserving family clusters. Check adjacent loads and network levels, service coverage and both systems' absolute rates. No such threshold is estimated here.

---

## Ghi chú cho người phản biện

### Đường dẫn đối chiếu số liệu

Mọi đường dẫn dưới đây tính từ thư mục chứa run10.py. Các tệp CSV nằm trong evidence-step10/report. Bảng chính dùng 432 lượt nhánh B. Nhánh A có 27 lượt và ba lượt C9A-ideal là mốc riêng. Không đưa các ca phát triển vào mẫu số xác nhận.

| Khi hội đồng hỏi | Mở tệp hoặc hàm | Điểm cần kiểm tra |
|---|---|---|
| Hai hệ có cùng đầu vào không? | plan10.py, new_cases và plan. run10.py, read_design. runs.csv | Ghép case, input_hash, network_seed và network. Họ bản đồ và seed liên kết một-một. Pin tight tính từ bốn cổng đầu, được giữ cố định khi tăng lên tám. Số cổng tăng cùng thay đổi vị trí phục vụ khả dụng. |
| Bắt đầu tính chờ lúc nào? | benchmark9.py, record_demand, central_episode và metrics. shared_sim/world.py, World.step | Mốc đầu là tick đủ điều kiện yêu cầu với pin dưới 30%, sau khi qua release. Mốc cuối là tick dock đầu tiên. Robot không được phục vụ ghi riêng. Không thay chờ khuyết bằng 0. |
| Lệnh đến có tương đương solver chạy không? | run_c9a_net.py, run. integration/net_server_worker.py, serve và solve. Archive 9A, sim/model.py, OrderedScheduler.step | Bộ đếm tăng khi gọi route_coordinator.solve. Một batch có thể chỉ chuyển trạng thái. Trình lập lịch xử lý robot trước, sau đó orchestrator xử lý yêu cầu. Replay 0030 có một batch rỗng. |
| Timeout có phải nguyên nhân chung? | failures.csv, runs.csv, các trường solver_timeouts, outcome, ticks, dead | N2 có 22 ca cạn pin và 14 ca hết tick. N4 tương ứng 34 và 2. Timeout tìm đường là mã search_timeout riêng, có thể xảy ra trong ca thành công như job 159. Một ca có thể có nhiều robot cạn pin. |
| Tại sao N4 giới hạn được số lệnh? | run_c9a_net.py, biến pending, min_report và reports.clear(). shared_sim/world.py, step và apply_service. shared_sim/physics.py, movement_errors, add_charge và reached_exit | Tick mạng 0 quan sát, 3 nhận và phát, 6 áp lệnh. Sau cập nhật, tick vật lý là 7. Quan sát tiếp theo hợp lệ sớm nhất ở tick mạng 7. Trong khoảng trống, pin robot đang sạc đứng yên. |
| Vì sao cùng seed vẫn có thể mất gói khác nhau? | local_sim/network.py, send, blocked và receive. local_sim/network_adapter.py, NetworkRadio.send và beacons. local_sim/sensing.py, Sensors.observe | Hàm băm dùng seed, tick, kênh, nguồn, đích và số thứ tự. P2P có độ trễ nền 1 tick. Beacon có độ trễ nền 0. Cảm biến cục bộ vẫn hoạt động khi vô tuyến bị gián đoạn. |
| Có thể kết luận DAgger tốt hơn BC ở tải lớn không? | step9.lock.json, run10.py, main. bc_agent.py, Student.choose và station_priority. paired.csv, small_imitation và large_learning | Nhánh B thiếu D-BC. Nhánh A ghép 6 robot với 2 cổng và pin nominal, 10 với 3 cổng và pin tight, 14 với 4 cổng và pin mixed. Chênh lệch giữa hai nhánh không cô lập được tác động tăng tải. |
| Dấu của chênh lệch có gì dễ nhầm? | paired.csv, network_deltas.csv, summary.csv | paired.csv lấy bên phải trừ bên trái. Mức suy giảm R lấy N0 trừ cấu hình lỗi, do đó cần đổi dấu qtsr_delta trong network_deltas.csv. qualified_fraction_delta là trung bình chênh lệch tỷ lệ theo ca. Tỷ lệ EXIT gộp dùng tổng robot đạt chuẩn chia tổng robot. Hai cách có trọng số khác nhau. |

### Tự kiểm tra hai lập luận về cơ chế

Đoạn Python dưới đây đọc tệp khóa và số liệu gốc, không khởi chạy solver. Chạy bằng Python 3.13 tại thư mục chứa run10.py. N2 được tái dựng theo hàm băm của simulator. Tổng hai chiều phải khớp từng ca, trong đó mỗi ca chỉ có tối đa một batch đủ và downlink đó đến ngay. Chỉ replay 0030 được dùng ở đây để xác nhận nội dung batch rỗng. N4 kiểm tra cận dưới tối thiểu theo từng robot.

~~~python
import csv, hashlib, json, math
from pathlib import Path

root = Path("evidence-step10")
raw = (root / "design.json").read_bytes()
assert hashlib.sha256(raw).hexdigest() == (root / "design.sha256").read_text().strip()
fixtures = {f["case_id"]: f for f in json.loads(raw)["fixtures"]}
lock = json.loads(Path("centralized.lock.json").read_text())
with (root / "report/runs.csv").open(encoding="utf-8-sig", newline="") as f:
    rows = [r for r in csv.DictReader(f) if r["branch"] == "B" and r["method"] == "C9A-net"]

def arrives(row, t, src, dst="server", channel="uplink", seq=None):
    key = f"{row['network_seed']}|{t}|{channel}|{src}|{dst}|{t+1 if seq is None else seq}"
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big") / 2**64 >= .30

sent, received, full, bounds = 0, 0, [], []
target = lock["options"]["charge_target"]
rate = lock["options"]["charging_policy"]["charge_rate"]
cap = lock["budget"]["max_ticks"] // (1 + 2 * 3)
for r in rows:
    case = fixtures[r["case"]]
    assert case["input_hash"] == r["input_hash"]
    if r["network"] == "N2":
        ids = ["stations"] + [f"vehicle_{i}" for i in range(int(r["robots"]))]
        heard = [sum(arrives(r, t, s) for s in ids) for t in range(int(r["ticks"]))]
        ready = [t for t, n in enumerate(heard) if n == len(ids)]
        assert len(ready) <= 1
        assert all(arrives(r, t, "server", "actuator_bus", "downlink", 1) for t in ready)
        assert int(r["packets_delivered"]) == sum(heard) + len(ready)
        assert int(r["packets"]) == len(heard) * len(ids) + len(ready)
        assert int(r["solver_calls"]) == 0
        sent += len(heard) * len(ids)
        received += sum(heard)
        full.extend((r["job_id"], t) for t in ready)
    if r["network"] == "N4":
        g = case["geometry"]
        x, y = g["exit"]
        need = [abs(x-u) + abs(y-v) + math.ceil((target-b)/rate)
                for (u,v), b in zip(g["starts"], g["batteries"], strict=True)]
        bounds.append(max(need))
for net in ("N2", "N4"):
    assert len({r["case"] for r in rows if r["network"] == net}) == 36
print(received, sent, full)
print(min(bounds), max(bounds), cap, sum(n > cap for n in bounds))
~~~

Đầu ra kỳ vọng cho N2 là 130350 báo cáo đến trên 187190 báo cáo gửi, hai cặp (30, 171) và (54, 171). N4 trả về 40, 50, 34, 36. Mốc 34 là số batch tối đa khi chạy đủ 240 tick. Ca dừng vì cạn pin có thể nhận ít hơn.
