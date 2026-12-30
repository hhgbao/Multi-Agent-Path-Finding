# Bước 7 · Robot học chọn trạm và trì hoãn bằng Behavior Cloning

**G2 đạt về chạy độc lập. D-rule vẫn là đối chứng mạnh hơn.** Chưa dùng test để đánh giá hay chọn mạng. Đây là thử nghiệm trên mô phỏng lưới ở N0. Không dùng để vận hành robot thật.

## 1 · Chạy trên Windows

Giải nén ZIP. Mở PowerShell tại thư mục có demo7.py. Đã chạy trên Windows với Python 3.13.7 x64, NumPy 2.4.0 và PyTorch 2.15.0+cu132 ở chế độ CPU. Demo chỉ cần NumPy. Không cần cài CUDA, solver, Mesa hay GPU cho demo. Cần Internet nếu phải tải thư viện. Dùng trực tiếp python.exe trong môi trường ảo để tránh đổi ExecutionPolicy.

~~~powershell
py -3.13 -m venv .venv
$python = Join-Path $PWD '.venv\Scripts\python.exe'
& $python -m pip install numpy==2.4.0
& $python .\demo7.py --index 9 --save .\replay.json.gz
& $python .\rollout7.py --all
& $python .\gate7.py '.\G2 khong giao vien'
~~~

Demo mở một tiến trình cho từng robot. Ca 9 có hai trạm đóng từ tick 1, mở lại tick 7, mạng vẫn tốt. Kỳ vọng 6/6 EXIT ở tick 104, 8 đề xuất bc_defer, 4 lần không có trạm hợp lệ. Chỉ số 1 là ca D-BC thắng, 4 là ca D-BC hết pin. Xem thứ tự 0–14 ở checkpoints/bc/validation_cases.json. Gate yêu cầu thư mục đích mới, tự chép bản tối giản, so lại 15 ca trừ CPU và chạy thêm hai ca tách tiến trình. Không có archive 9A trong bản tối giản. File cấu hình centralized.lock.json chỉ cung cấp hằng số chung.

Để train lại từ dữ liệu có sẵn, chạy tiếp trong cùng PowerShell. Dùng thư mục đầu ra mới mỗi lần. Nếu kho CPU không có đúng bản PyTorch bên dưới, cài bản torch CPU tương thích rồi ghi lại phiên bản. Thay đổi thư viện có thể làm thay đổi kết quả.

~~~powershell
& $python -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
& $python .\train7.py --out '.\BC lan 2'
& $python .\rollout7.py --folder '.\BC lan 2' --all
& $python .\diagnose7.py
& $python -m unittest discover -s tests
~~~

diagnose7.py và demo7.py mặc định dùng bản bàn giao, diagnose7.py ghi lại các file chẩn đoán. Muốn tái sinh dữ liệu bổ sung trên Windows, dùng môi trường có requirements-step1.txt và ZIP 9A. Xem README-BUOC-6.md cho dữ liệu nền. Chạy collect_outage.py outage_new và collect_partial.py partial_new bằng Python môi trường đó. So sánh report.json trước khi thay thư mục outage7, partial7 trong một bản sao dự án. Không đưa các ca QA hoặc test vào train. Không cần chạy lại 9A để dùng checkpoint.

## 2 · Mô hình học gì?

Giáo viên 9A có thông tin toàn cục. Hungarian cùng kiểm tra hàng đợi chọn trạm, EECBS lập đường và Stabilize điều khiển giai đoạn sạc. Học trò chỉ bắt chước lựa chọn trạm hoặc việc giáo viên chưa phân công ở lần gọi đó. Defer là nhãn đại diện từ việc từ chối phân công. Nó không chứng minh đứng chờ tối ưu. Khi chạy, học trò có thể quyết định lại sau một tick.

Dữ liệu gốc có 593 quyết định train và 130 validation, đều có trạm. Trên mỗi họ bản đồ phát triển, lấy ca 6 robot, tạo hai biến thể tắt một hoặc cả hai cổng trong 6 tick đầu. Có 28 ca train và 6 ca validation bổ sung, tất cả đều hoàn thành bởi 9A. Giữ nguyên họ và seed gốc nên những biến thể này có tương quan. Dùng cả hai kiểu để robot gặp tình huống một trạm đóng nhưng vẫn có thể chọn trạm khác. Không nhập các thử nghiệm quá tải thất bại. Chỉ học nhãn trạm đã xác nhận và vượt mask, cùng nhãn deferred không trùng. Nhãn trì hoãn trong phần bổ sung đến từ no_online_stations, chưa bao phủ quá tải hàng đợi.

| Tập | Chọn trạm | Defer | Trong đó bắt buộc chờ | Tổng |
|---|---:|---:|---:|---:|
| Train | 772 | 90 | 14 | 862 |
| Validation | 168 | 8 | 0 | 176 |

14 mẫu chỉ còn một hành động có loss bằng 0. 76 mẫu defer còn lại có ít nhất một trạm mà robot cho là khả thi. Có 40 mẫu trong số này robot chưa quan sát thấy trạm nào đóng. Robot ở xa có thể thiếu thông tin để bắt chước thầy. Dữ liệu P2P bước 6 được dựng từ luật cục bộ trên quỹ đạo thầy, còn khi chạy thì các robot tự gửi ý định. Không sử dụng nhãn tương lai, ID, tick hay kết quả sạc làm đầu vào. Chỉ đọc hai file nhãn train và validation. Kiểm tra họ bản đồ bằng manifest sinh lại. Không chấm điểm test.

## 3 · Một lần dự đoán

1. bc_features.py lấy LocalView như bước 6. Pin, giai đoạn sạc, số láng giềng, số trạm hợp lệ và trạm biết đã đóng là thông tin chung. Mỗi trạm có khoảng cách đường đi, độ lệch tọa độ, chờ ước tính, pin dư, thông tin beacon và tin nhắn. Giá trị thiếu có cờ riêng. Chỉ tính trung bình và độ lệch chuẩn trên các hàng hành động hợp lệ của train, chuẩn hóa rồi chặn trong [−5,5].
2. bc_agent.py tạo một hàng 31 số cho từng trạm và thêm một hàng DEFER có cờ riêng. Một MLP dùng chung 31 → 128 → 64 → 1, ReLU, chấm từng hàng. Số trạm có thể thay đổi. Che trạm không hợp lệ và phần đệm bằng âm vô cùng. Softmax chuyển điểm thành xác suất. Khi chạy, lấy điểm cao nhất tương đương lấy xác suất lớn nhất trước khi áp quy tắc giữ mục tiêu.
3. Ví dụ trên quan sát của thầy ở validation s6-f05-n10, vehicle_3, tick 1, pin 14,39%. Seed 7 dự đoán S0 14,33%, S1 17,69%, S2 56,14%, trì hoãn 11,84%. Thầy chọn S2. Cross-Entropy của mẫu này bằng −ln(0,5614) ≈ 0,58. Đây là dự đoán trên dữ liệu, không phải tỷ lệ về EXIT.
4. AdamW cập nhật trọng số với learning rate 0,0003, weight decay 0,01, batch 256, trộn lại mỗi epoch. Đánh giá loss validation cuối từng epoch, dừng sau 5 lần không cải thiện, tối đa 30. Cả 3 seed đạt loss thấp nhất ở epoch 30. Mỗi seed lưu một checkpoint. Cả ba checkpoint đều chạy lại 15 ca validation, không chọn theo accuracy. File .pt chứa state_dict, norm, features và record. Bản NumPy weights.npz được xuất cùng trọng số, kiểm tra chênh lệch logit với PyTorch trên 176 mẫu trong ngưỡng 0,00002.
5. Robot chỉ hoãn tự nguyện tối đa hai tick liên tiếp khi chưa có mục tiêu, chưa đứng trên cổng, còn dư hơn chi phí đợi một tick ở ít nhất một lựa chọn và không bị yêu cầu xét lại trạm. Khi không còn lựa chọn hợp lệ thì luật cũ xử lý. Điểm chi phí là −4 × logit để ngưỡng đổi trạm 4 tương ứng chênh lệch 1 logit. Đây là quy ước chưa hiệu chỉnh. Giữ nguyên cơ chế giữ trạm, tránh đi vòng khi pin thấp, di chuyển, sạc, nhường, EXIT, phục hồi và hai lượt kiểm tra an toàn. Mô hình được chấm cả khi đang đi, trong khi thầy chỉ gán nhãn ở các lần phân công.

## 4 · Kết quả trên validation

| Chính sách | Accuracy ngoại tuyến | Ca thành công | EXIT đủ pin | Cạn pin | Chưa được sạc | Chờ max / P95 |
|---|---:|---:|---:|---:|---:|---:|
| D-rule | — | 14/15 | 119/126 | 1 | 1 | 87 / 55,8 |
| D-BC 7 | 139/176 | 12/15 | 107/126 | 3 | 5 | 99 / 67 |
| D-BC 17 | 142/176 | 11/15 | 99/126 | 4 | 10 | 99 / 64 |
| D-BC 27 | 138/176 | 11/15 | 104/126 | 4 | 8 | 99 / 64,75 |

Không ghi nhận vi phạm chuyển động ở 60 lượt chính. Thứ tự chọn giữa các D-BC là ít vi phạm, nhiều EXIT đủ pin, ít chết, nhiều ca thành công, ít chưa phục vụ, max rồi P95 thấp, makespan trung bình thấp, CPU rồi byte thấp. Seed 7 thắng nhờ số EXIT. Trên 9 ca gốc, D-rule đạt 8/9 và D-BC 7 đạt 6/9. Cả hai đạt 6/6 ca bổ sung. Seed 7 đúng 105/130 nhãn gốc, 135/168 nhãn trạm tổng cộng, nhận ra 4/8 defer và báo nhầm một lần. Mẫu defer quá ít để suy rộng.

Chờ tính từ tick yêu cầu đầu tiên ghi theo quy ước bước 5 tới lần bắt đầu sạc đầu tiên, gồm cả đi đường. Max và P95 chỉ tính robot đã được sạc, P95 nội suy tuyến tính. Ca dừng ngay khi có robot chết, nên chưa EXIT không đồng nghĩa đã chết. Trên 11 ca cả hai cùng thành công, trung bình makespan D-rule 90,82 và D-BC 98,36 tick. Tổng CPU mô phỏng đơn tiến trình lần lượt 7,69 và 9,06 giây. Tổng byte mô phỏng 5.980.724 và 5.880.146, bị ảnh hưởng bởi các ca dừng sớm. Không kết luận D-BC tiết kiệm truyền thông. Chạy N0 cùng seed, không so với 9A ở đây. World phi tập trung kích hoạt yêu cầu theo pin từ đầu, chưa áp lịch release_ticks riêng của thầy ở ca 14 robot. Cần đồng bộ trước benchmark đối chiếu trực tiếp với 9A.

## 5 · Bằng chứng và giới hạn

- s6-f05-n10, seed 61551. D-rule có robot cạn pin ở tick 45. D-BC đưa đủ 10 robot ra EXIT ở tick 156 dù có robot mất 99 tick mới được sạc.
- s6-f08-n10, seed 61581. Cả hai ban đầu chọn S2 cho vehicle_1, pin 14,47%, cách 14 bước. D-BC giữ mục tiêu, robot đi vòng về (4,3) ở tick 13. Sau 18 tick gồm 17 lần đi và một lần đợi, pin chỉ còn 5,87%. Không còn trạm khả thi, robot chết ở tick 77. D-rule đổi sang S0 ở quan sát 8 rồi quay về S2 ở 11, bắt đầu sạc ở tick 30, cả đội hoàn tất ở 109. Hai quỹ đạo của cả đội khác nhau nên chưa thể quy nguyên nhân cho riêng một lần đổi trạm.
- Giữ nguyên trọng số, cấm hành động defer tự nguyện trên 15 ca. Kết quả vẫn 12/15, 107 EXIT, 3 chết, max 99. P95 giảm từ 67 xuống 65, makespan trung bình ca thành công từ 103,17 xuống 101,33. Chưa có bằng chứng defer cải thiện hiệu suất trong bộ này.
- Đề xuất vòng sau thu thêm quyết định thật khi hàng đợi đầy nhưng sau đó nhận được slot, lấy nhãn 9A trên trạng thái học trò tự đi tới, đo tần suất vòng lặp và thử bộ lọc năng lượng tính đường vòng. Tách từng thay đổi thành đối chứng, giữ kín test. G2 xác nhận độc lập, chưa đạt mục tiêu thay thế D-rule.

Xem checkpoints/bc/validation_results.json theo từng seed, evidence-step7/diagnosis.json cho đối chứng, g2.json cho kiểm tra độc lập. Replay .json.gz chứa frames, views, proposals, decisions, recovery và state từng tick. Các file win và loss theo góc nhìn D-BC, rule_win và rule_loss theo góc nhìn D-rule. Đọc README-BUOC-6.md và README-BUOC-5.md để xem nguồn nhãn và bộ kiểm tra chuyển động.
