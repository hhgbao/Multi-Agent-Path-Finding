# Bước 12 · Điều gì thay đổi khi hệ tập trung có giao thức tốt hơn?

Bước 12 chạy 384 lượt so sánh trên dữ liệu phát triển, gồm 24 lượt pilot, và thêm 8 lượt cho kế hoạch 4 bước. Mỗi ô ở bảng dưới có 16 ca ghép cặp. Mỗi phương pháp ở từng điều kiện mạng có 384 cơ hội đưa robot ra EXIT đủ pin. Các ca thuộc hai họ bản đồ. Bước 10–11 là bằng chứng xác nhận của phiên bản đã khóa. Kết quả dưới đây mô tả các đối chứng mới trên tập phát triển.

## Kết quả toàn đội

| Phương pháp | N0 lý tưởng | N2 mất 30% | N4 trễ 3 tick mỗi chiều | N5 ngắt tạm thời |
|---|---:|---:|---:|---:|
| C9A-net | 14/16 | 0/16 | 0/16 | 14/16 |
| C9A-latest | 14/16 | 0/16 | 0/16 | 14/16 |
| C9A-buffered | 14/16 | 12/16 | 7/16 | 14/16 |
| C9A-buffered-charge | 14/16 | 14/16 | 7/16 | 14/16 |
| D-rule | 8/16 | 7/16 | 8/16 | 8/16 |
| D-learn | 7/16 | 7/16 | 8/16 | 7/16 |

[Biểu đồ hoàn thành](../study12/report/figures/completion.png) · [CSV tổng theo mạng](../study12/report/ablation.csv) · [CSV ghép cặp](../study12/report/paired.csv)

### Mất gói và độ trễ có hai cơ chế khác nhau

- **N2.** Thay giao thức đồng bộ bằng phiên bản nhận báo cáo còn hạn giúp số lần giải đường thành công tăng từ 0 lên 354 và số robot ra EXIT đủ pin từ 0 lên 77/384. Cả hai vẫn 0/16 đội. Thêm kế hoạch 8 bước đưa số đội lên 12/16 và EXIT lên 299/384. Phiên bản sạc cục bộ đạt 14/16 và 322/384. Bước từ C9A-net sang C9A-latest đồng thời thay đổi quy tắc nhận tin, ACK, TTL lúc phát lệnh và kiểm tra thực thi. Đây là tác động quan sát của nhóm thay đổi giao thức.
- **N4.** Phiên bản gốc thực thi một bước mỗi chu kỳ uplink/downlink. Cận 34 bước trong 240 tick vẫn đúng cho giao thức Bước 10. Phiên bản đệm dùng một lần nhận lệnh để áp dụng nhiều bước, nâng tổng số bước áp dụng trên 16 ca từ 313 lên 1.009 và đưa 7/16 đội hoàn thành. Robot EXIT đủ pin là 182/384 ở bản đệm và 185/384 ở bản đệm có sạc tại chỗ. D-rule đạt 8/16 đội và 203/384 robot. Khi so H1, H4, H8 riêng trên hai bản đồ pin danh định, kết quả EXIT là 1/32, 29/32, 32/32 và số đội đủ chuẩn là 0/2, 0/2, 2/2. H8 là độ dài định trước cho ma trận chính.
- **Sạc tại chỗ.** Biến thể này cho phép robot đã ở cổng tiếp tục phát hành động sạc theo mức mục tiêu được cấp khi đang chờ lệnh kế tiếp. Cùng hàm World và cùng giới hạn +5 điểm pin mỗi tick. Không tự nhả cổng và không vượt ngưỡng cho phép. Ở N2, thêm sạc tại chỗ giúp 2 đội mới hoàn thành. Trên 12 cặp cùng hoàn thành, giảm trung bình 16,33 tick. Ở N4, số đội giữ ở 7/16 và trên 7 cặp cùng hoàn thành giảm 6,57 tick. Số robot cạn pin tăng từ 2 lên 3 khi so hai bản đệm ở N4, trong khi số lượt bị chặn lệnh giảm từ 7 xuống 6. Hai kết quả cần đọc cùng nguyên nhân kết thúc.

### Khi nào D-rule vẫn có lợi thế?

Ở N4, so C9A-buffered-charge với D-rule có 6 ca cả hai thành công, 1 ca chỉ hệ tập trung thành công, 2 ca chỉ D-rule thành công và 7 ca cả hai thất bại. D-rule nhanh hơn trung bình 41 tick trên 6 cặp cùng thành công. Trong N2, thứ hạng hoàn thành đổi chiều với cùng đối chứng. C9A-buffered-charge đạt 14/16 và D-rule đạt 7/16. D-rule nhanh hơn trung bình 2 tick trên 7 cặp cùng thành công.

Trong ô N4 pin thấp, hai phương pháp đệm chỉ đạt 1/8 đội. D-rule và D-learn đều đạt 2/8. Ở N4 pin danh định, cả bốn phương pháp này đều đạt 6/8. D-rule có P95 từ yêu cầu đến dock là 75,30 tick ở N4 với 69 yêu cầu chưa được sạc. Hai số tương ứng của bản đệm có sạc là 144,30 tick và 109 yêu cầu chưa được sạc. Xem thời gian chờ và số chưa phục vụ cùng nhau.

### D-learn đóng góp gì?

D-learn đưa nhiều robot ra EXIT đủ pin hơn D-rule ở cả bốn điều kiện mạng. Số robot của D-learn là 231, 229, 250, 242 so với 211, 191, 203, 218 của D-rule. Số đội D-learn đạt chuẩn bằng D-rule ở N2/N4 và thấp hơn một đội ở N0/N5. Makespan D-learn cao hơn trung bình từ 12,00 đến 16,29 tick, tùy mạng, trên 6–8 cặp cùng thành công. Dùng kết quả này như bổ sung cho RQ2 của Bước 10. Các bản đồ ở Bước 12 có quan hệ với dữ liệu học.

### Xem một ca bị chặn

Job 230 và 231 cùng lấy quan sát của `vehicle_7` ở tick 14 khi pin là 11,28%. Planner tạo kế hoạch ở tick mạng 17 và bước đầu được thực thi ở tick mạng 20. Robot đã mất 0,60 điểm pin trong thời gian chờ, còn 10,68% lúc bắt đầu. Sau hai bước chờ và một bước đi, robot còn 9,98%. Hai lượt sạc đưa pin lên 19,98%. Tại tick vật lý 26 lệnh nhả cổng đòi tối thiểu 20%, nên bộ kiểm tra bác lệnh và dừng ca. Cả hai phương pháp đệm gặp cùng loại lỗi ở 6/16 ca N4, đều nằm trong nhóm pin thấp.

Mã lập kế hoạch dùng mốc quan sát mới nhất để dự báo chuỗi lệnh. Kiểm tra khi nhận lệnh đã đối chiếu pin theo tick nhận, nhưng dự đoán các bước tiếp theo vẫn xuất phát từ mốc quan sát. Trên robot thật, bước tiếp theo nên gắn kế hoạch với mốc khởi hành hoặc sử dụng cận dưới pin tại các mốc thực thi khả dĩ, rồi gửi xác nhận hủy qua mạng và khôi phục bản sao bộ điều phối trước khi lập kế hoạch mới.

## English draft for the report

### Supplementary Methods

We ran a post hoc development study on two Step 9 map families at 16 and 32 robots, with four and eight single-port chargers, nominal and tight batteries, and the four benchmark network profiles. The 32-robot inputs are nested subsets of the 50-robot development cases. Six methods ran on each fixture and profile, including the archived C9A-net, the rule-based and learned decentralized policies, and three variants of the centralized protocol. The comparisons retained Hungarian assignment, EECBS, the physical environment and the frozen decentralized policies. C9A-latest accepts timestamped reports within an eight-tick freshness window. Each source attests to the last executed epoch and repeated acknowledgments permit recovery from a dropped acknowledgment. C9A-buffered issues up to eight consecutive joint steps. The receiver verifies the plan identifier and epoch, checks physical feasibility before each step, and vetoes the whole step upon failure. A separate variant continues already authorized charging during transmission gaps. In a smaller sensitivity study we evaluated four-step plans on two nominal fixtures.

### Supplementary Results

On the 16 paired N2 fixtures, C9A-latest restored 354 successful route searches and 77 qualified individual exits, while team completion remained 0/16. Buffered execution increased completion to 12/16 teams, and local charging increased it to 14/16. D-rule completed 7/16; all seven were shared with the buffered variant with local charging, yielding a mean makespan difference of −2.00 ticks for D-rule minus the centralized variant. In N4, each buffered variant qualified 7/16 teams, whereas D-rule qualified 8/16. D-rule was 41.00 ticks faster on six joint successes versus the buffered variant with local charging. In the same paired contrast there were one centralized-only success, two D-rule-only successes, and seven shared failures. Six N4 fixtures in each buffered variant triggered an early-release veto. D-learn increased individual exits in each profile but produced no increase in qualified teams and took longer among joint successes.

### Discussion and limitations

These results identify protocol choices that can alter the comparison in the original benchmark. Synchronization requirements, single-step execution and charging authorization affect completion under different network impairments. The original N4 bound pertains to its single-step protocol. The development study uses an atomic fleet actuator with a fleet-wide veto. The simulator supplies observations to that receiver but the planner accesses only delivered telemetry. Physical robot deployments with non-atomic program delivery and variable execution would require explicit coordination dependencies and a resynchronization procedure. The telemetry contrast also changes acknowledgment and admissibility rules. Conditions reuse two map families and nested starts. Treat these estimates as exploratory and include a separately registered evaluation on unfamiliar maps if making a confirmatory claim about the revised protocols.

## Khuyến nghị chốt report

Giữ hai câu hỏi đăng ký từ Bước 10. Dùng Bước 11 để giải thích giao thức gốc và đặt Bước 12 trong mục kiểm tra độ nhạy. Kết luận phù hợp là thứ hạng phụ thuộc vào lỗi mạng, giao thức thực thi và tình trạng pin. Nếu muốn mở rộng tuyên bố sang phiên bản tập trung đã cải tiến, chốt cơ chế dự báo pin, nghiệm thu đồng bộ sau khi hủy và đăng ký test mới trước khi mở kết quả. Bản report hiện tại có thể hoàn thiện với phạm vi quan sát đã nêu.
