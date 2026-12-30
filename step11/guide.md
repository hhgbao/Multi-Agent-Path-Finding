# Bước 11 · Kết quả, cơ chế suy giảm và hướng dẫn bảo vệ

**Mở trước** [Demo đồng bộ ba replay](evidence-step11/demo.html) · [Results tiếng Anh](evidence-step10/report/results.tex) · [10 hình PNG và SVG](evidence-step11/figures/) · [Bản thảo Discussion và phản biện](step11/discussion.md)

## Lần đầu trên Windows

Giải nén toàn bộ ZIP vào thư mục ngắn, ví dụ `C:\AI\Step 11`. Mở PowerShell ở nơi có `run10.py`, `step11` và `evidence-step11`. Thư mục có dấu cách dùng được. Để xem demo chỉ cần mở `evidence-step11\demo.html` bằng Chrome hoặc Edge. Dữ liệu nằm ngay trong trang. Không cần GPU, Internet hay localhost.

~~~powershell
# Đứng tại thư mục giải nén
Start-Process '.\evidence-step11\demo.html'
py -3.13 -B -X utf8 .\step11\check11.py
~~~

Lệnh Python dùng thư viện chuẩn. Chương trình đọc các khóa SHA-256, kiểm tra 462 lượt và 315 cặp so sánh, tái dựng bảng ghép cặp, kiểm tra cận N4, năm replay và lịch N2, tái tạo các bảng phân tích và trang demo. Cuối cùng nó kiểm tra 8 bảng trong LaTeX, sự hiện diện của 10 cặp hình, sáu bản ghi phát triển và hạn dùng tin nhắn. Kết quả mong đợi là dòng `PASS`. 315 cặp thuộc nhiều phép so sánh dùng lại lượt chạy. Không cộng chúng vào cỡ mẫu. Không thêm `-O` khi kiểm chứng.

**Lưu ý về thư mục.** Bản gốc Bước 10 vẫn nằm trong ZIP cũ. Khi cần tái tạo bằng `paper10.py`, luôn dùng đường dẫn đầu ra mới. Chạy vào `evidence-step10/report` sẽ ghi đè bài viết đã biên tập. Trên bản ZIP Bước 11, README.md và các tệp README-BUOC-1 đến 10 là hướng dẫn lịch sử. Dùng file hiện tại cho Bước 11.

### Muốn chạy lại mô phỏng với bộ tìm đường thật

Các lệnh sau dành cho Windows x64, Python 3.13. Tải thư viện lần đầu cần kết nối mạng. EECBS nằm trong archive Centralized 9A. Các lượt này dùng solver trực tiếp, có thể khác thời gian tùy máy. Nên dùng tên thư mục mới cho từng lần tái hiện.

~~~powershell
py -3.13 -m venv .venv
$py = Join-Path $PWD '.venv\Scripts\python.exe'
& $py -m pip install -r .\requirements-step9.txt
& $py -B -m unittest step11.test_dev11 step11.test_trace11 -v
& $py -B -m unittest discover -s tests -p test_step10.py
$tag = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -B -X utf8 .\step11\trace11.py --rerun --out ".\Replay $tag"
& $py -B -X utf8 .\step11\dev11.py --out ".\Development $tag"
~~~

`trace11.py --rerun` chạy các job 27, 30, 33, 54, 57 trên đúng fixture rồi kiểm tra các trường kết quả ngoài timing. `dev11.py` chỉ chọn hai fixture phát triển Step 9, thử bốn lượt N2, hai lượt N0 và đối chiếu lại hai lượt N2 đồng bộ với chương trình gốc. Tổng thí nghiệm đã đăng ký vẫn là 462. File `dev.csv` chứa sáu hàng thử nghiệm. `checks.json` ghi kết quả so khớp. Các thư mục work chứa bản tạm solver. Không cần chạy lại cả 462 job để kiểm tra bài viết.

### Tạo lại đồ thị và đọc báo cáo

~~~powershell
& $py -m pip install Pillow==13.0.0
& $py -B -X utf8 .\step11\plots11.py
& $py -B -X utf8 .\step11\diagrams11.py
& $py -B -X utf8 .\step11\check11.py
~~~

Đồ thị dùng Arial trên Windows. Các bản gốc vector và ảnh lớn nằm tại `evidence-step11/figures`. Các PNG dung lượng thấp cho trình biên dịch nằm ở `evidence-step10/report/fig11`. Để kiểm tra bản thảo trên Overleaf, đưa đúng `results.tex` và thư mục `fig11` cạnh nhau rồi chọn file đó làm tài liệu chính. Bản này là phần kết quả mở rộng, chưa dàn vào giới hạn trang hội nghị. Số hình cố định theo danh sách yêu cầu của nhóm, vì thế hình 9 và 10 được thảo luận trước phần phụ lục.

Khi tích hợp vào báo cáo hai cột, người viết nên chuyển các bảng rộng và heatmap vào môi trường hai cột của mẫu hội nghị, thay số hình cố định bằng caption của mẫu, giữ các nhãn bảng riêng. Nếu dùng `\input{results}` trong tài liệu khác, khai báo `\def\StepElevenEmbedded{1}`, nạp amsmath, booktabs, graphicx, xcolor và sao chép bốn dòng definecolor vào preamble của tài liệu chính. Đặt fig11 cạnh tệp chính. Chế độ này bỏ tiêu đề trang riêng và ngắt trang cưỡng bức. Nên chọn lọc nội dung khi viết bản nộp.

## Đọc kết quả trong 90 giây

**Mở đầu.** Nhóm kiểm tra điều kiện nào giúp toàn đội ra khỏi khu sạc với pin tối thiểu 50% trong 240 tick. Một robot không đủ pin khiến cả đội mất điểm QTSR. Hãy đọc thêm số robot ra EXIT vì một đội thất bại vẫn có thể phục vụ nhiều robot.

**Câu hỏi 1.** Ở N0, C9A-net đạt 25/36 đội, D-rule 7/36. Mất kết nối từ tick 30 đến hết 49 vẫn cho C9A-net 23/36 so với 6/36. Trên sáu ca cả hai cùng hoàn thành, D-rule nhanh hơn trung bình 3,17 tick. Cả sáu đều chỉ có 16 robot, mỗi bên nhanh hơn ba lần. Không được phát biểu D-rule nhanh hơn trên mọi ca N5.

**Mở demo.** Chọn tick 35 để thấy lô có chuyển động đầu tiên của N4. Nhấn 74 để xem robot 4 ra EXIT ở N0. Nhấn 172 để thấy N2 nhận đủ 17 gói một lần nhưng lô lệnh rỗng. Nhấn 200 để thấy robot 4 cạn pin ở N4. Bản ghi dừng được giữ ở trạng thái cuối. Số lần gọi solver là tổng cả ca, không có nhãn thời điểm từng lần gọi. Xem [kịch bản chi tiết](evidence-step11/traces/README.md).

**Câu hỏi 2.** Ở test nhỏ D-rule đạt 7/9, BC và DAgger vòng 1 cùng đạt 6/9. Sang ma trận mới, D-learn giúp thêm lần lượt 3, 2, 1, 3 đội trên 36 ca ở N0, N2, N4, N5. Mức tăng makespan trung bình là 7,57, 8,86, 15,00 và 14,40 tick trên 7, 7, 8, 5 cặp cùng thành công. Chỉ có một đội D-learn đạt chuẩn ở 50 robot trong bốn điều kiện. Hai nhánh thay đổi cả bản đồ và cấu hình. Không quy toàn bộ chênh lệch giữa chúng cho số robot.

## Vì sao N2 khác N4?

- **N2**. Chỉ cần một gói robot hoặc gói tình trạng trạm vắng mặt, server thiếu bộ cùng thời điểm. 130.350/187.190 gói lên đã tới trong 5.570 tick cộng dồn. Có đúng hai bộ đủ, cùng tick mạng 171 ở hai ca có chung seed. Trong mỗi ca đó, bước đầu kiểm tra đường đi trước khi phân công nên không có lệnh di chuyển hay dịch vụ. Không ca nào trong 36 ca gọi solver. Kết luận này dựa trên `runs.csv`, lịch lỗi xác định theo seed, số gói đối chiếu từng lượt và replay kiểm tra cả hai bộ đủ.
- **N4**. Mỗi lượt mất 3 tick gửi lên, 3 tick trả về, thêm một cập nhật vật lý. Sau khi áp lệnh server bỏ báo cáo cũ. Tối đa 34 lô trong 240 tick. Một robot cần đi ít nhất khoảng cách Manhattan từ điểm đầu đến EXIT và sạc ít nhất số lần làm tròn lên của (90 trừ pin đầu) chia 5. Chọn robot có tổng lớn nhất. Ở job 33, robot 2 cần ít nhất 26 bước và 14 lần sạc, trong khi robot 4 là robot cạn đầu tiên. Đó là hai vai trò khác nhau. Cả 36 ca có cận dưới 40–50 lô. Cận này sẽ thay đổi nếu robot tự sạc liên tục hoặc nhận một kế hoạch dài thay vì từng lệnh. Đã có 322 lần gọi solver và 0 timeout tìm kiếm ở N4.
- **Đối chứng thăm dò**. Hai ca phát triển 16 robot, 4 cổng, pin nominal dùng seed 91700, 91701. Giữ Hungarian, EECBS và kênh truyền. Mỗi nguồn phải có gói mới sau lệnh trước, tuổi dưới 8 tick. Phần mềm ước tính lại pin do chờ. Khi thực thi, phía nhận đối chiếu vị trí, pin và trạm, bác cả lô nếu sai hoặc hết hạn. Nếu bác lô, ca dừng để tránh tiếp tục trên bản sao đã sai. Không truyền trạng thái thật cho bộ lập kế hoạch. Đây là giả định kiểm tra trên bus nguyên tử của mô phỏng, chưa có chi phí đồng thuận ngoài đời. Số bước server từ 0 lên 105, số lần giải đường thành công từ 0 lên 53, lô áp từ 0 lên 105, trong đó 97 lô có di chuyển hoặc dịch vụ. Số robot ra EXIT từ 0/32 lên 10/32. Cả hai phiên bản đều 0/2 đội, 0 vi phạm ghi nhận. Hai ca mới dừng vì cạn pin. Thử nghiệm chứng minh phục hồi được khâu lập đường trên hai ca này, chưa cho thấy cải thiện QTSR.

## Đường dẫn kiểm chứng

| Câu hỏi | Tệp bắt đầu | Cách truy |
| --- | --- | --- |
| Một kết luận dùng những job nào? | evidence-step11/audit/pairs.csv | Lọc contrast, profile, outcome. Dùng left_job và right_job để tìm dòng trong audit/jobs.csv hoặc evidence-step10/report/runs.csv. |
| Đúng đầu vào và trọng số nào? | evidence-step11/audit/jobs.csv | So case, input_hash, network_seed trong evidence-step10/design.json. Kiểm SHA weights.npz ở checkpoints/bc hoặc checkpoints/dagger qua step9.lock.json. |
| Tại sao N5 nhanh hơn 3,17 tick? | evidence-step11/audit/N5_joint.csv | Tổng sáu delta_ticks bằng −19, chia 6. 17 ca chỉ C9A-net thành công vẫn có trong mẫu số QTSR. |
| Họ bản đồ, tải, cổng, pin và mức suy giảm? | evidence-step11/tables | network, load, ports, load_ports, family, cells và fixtures. Đọc đơn vị trong README của thư mục. |
| Tại sao N4 không kịp? | evidence-step11/audit/N4_bounds.csv | Xem witness, đối chiếu từng robot ở N4_robots.csv. Nghiệm thu 36 cận dưới và 1.176 dòng robot. |
| Tìm gói và lệnh cụ thể? | evidence-step11/traces | summary, ticks, batches, vehicle_4, n2_link_audit và sources. #27, #30 ở evidence-step10/replays. #33, #54, #57 ở traces/raw. |
| Đối chứng có làm thay kết quả khóa? | evidence-step11/dev | Sáu hàng riêng, bản ghi nén chứa trạng thái, gói tin, tuổi quan sát và lệnh. Không nhập chúng vào bảng xác nhận. |

## Chốt bản nộp

Trưởng nhóm kiểm tra bốn mẫu số 36, 1.176, 9 và 90. Bạn nghiên cứu soát Discussion và giới hạn ba họ bản đồ trong `step11/discussion.md`. Bạn tích hợp chọn hình 9, 10 và hai bảng ghép cặp cho thân bài. Bạn kỹ thuật xác minh demo và lưu bản ZIP kèm SHA. Các bảng chi tiết đưa sang phụ lục. Mọi ô heatmap đều có dấu † vì chỉ có ba họ với một seed mỗi họ. Không có kiểm định hoặc khoảng tin cậy được đăng ký. Không gán ngưỡng phổ quát cho tỷ lệ robot/cổng.

Lưu ý ba job 244, 253, 446 có trạng thái thô success nhưng thiếu pin tại EXIT. Dùng trường success đã lọc trong runs.csv. Riêng failures.csv không bao quát ba ca này. Cột R trong bảng mới bằng N0 trừ mạng suy giảm theo điểm phần trăm, trái dấu với thay đổi mạng trong network_deltas.csv. Chênh lệch robot EXIT gộp theo tổng robot cũng khác trung bình tỷ lệ của từng ca. Không dùng thời gian chạy trên máy song song để suy ra độ trễ phần cứng của robot.
