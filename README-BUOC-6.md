# Bước 6 · Dataset học chọn trạm từ Centralized 9A

Gói Windows này tiếp nối Safety Shield/G1 của Bước 5. Pipeline kiểm tra SHA-256 của Centralized 9A trước khi chạy cấu hình đã khóa gồm Hungarian theo lượt, EECBS, ô đệm riêng, Stabilize 20%/90% và EXIT flow. Dataset nằm trong `data-step6`. Bước này thực hiện sinh dữ liệu và kiểm tra chất lượng. Trọng số sẽ được huấn luyện ở bước kế tiếp.

## Kiểm tra dataset đã sinh

Giải nén ZIP và mở PowerShell trong thư mục chứa `inspect_dataset.py`. Dùng Python 3.13. Kiểm tra dữ liệu và sáu kiểm thử riêng của Bước 6 chỉ cần thư viện chuẩn.

~~~powershell
py -3.13 .\inspect_dataset.py --dataset '.\data-step6' --verify
py -3.13 .\inspect_dataset.py --dataset '.\data-step6' --split train --limit 2
Get-Content -LiteralPath '.\data-step6\quality.json' -Encoding UTF8
py -3.13 -m unittest discover -s tests -p test_dataset_step6.py -v
~~~

## Chạy lại giáo viên để sinh dữ liệu

Lần đầu tạo môi trường cần Internet để cài Mesa, NumPy và SciPy. EECBS Windows nằm trong ZIP 9A. Mỗi lần chạy cần một thư mục kết quả mới. Chạy smoke trước giúp kiểm tra ba nhóm dữ liệu và đường dẫn có dấu cách.

~~~powershell
py -3.13 -m venv .venv
$step6Python = Join-Path $PWD '.venv\Scripts\python.exe'
& $step6Python -m pip install -r .\requirements-step1.txt

& $step6Python .\build_dataset.py --out '.\Dataset nhanh' --smoke
& $step6Python .\inspect_dataset.py --dataset '.\Dataset nhanh' --verify

& $step6Python .\build_dataset.py --out '.\Dataset day du' --workers 3
& $step6Python .\inspect_dataset.py --dataset '.\Dataset day du' --verify
& $step6Python .\check_teacher_failures.py --out '.\QA timeout va pin'
~~~

Kết quả đầu ra khi tái lập có thể khác nếu thời gian chạy solver của máy khác đi. Lượt chính ghi ngân sách 9A và thống kê hội tụ theo episode để phát hiện sai khác. Tệp gzip có thể có metadata thời gian nén khác. Khi kiểm tra nội dung giữa hai lượt, so các dòng JSON sau giải nén và chất lượng nhãn.

## Khi nào có một hàng dữ liệu?

Trong một tick 9A, robot đã thực hiện chuyển động của tick đó trước khi orchestrator phân công. Bộ ghi chụp LocalView ở ranh giới này, trước lời gọi phân công theo lượt. Nhãn `teacher_station` được nối từ `assignment_history` sau khi lịch qua kiểm tra pin và robot được nhận vào hàng. `teacher_slot` là lượt trong ma trận gán. `dispatch_queue_position` là thứ tự khi phát lệnh. Hai giá trị có thể khác nhau sau khi 9A chỉnh hàng đợi. Các ca phân công không thành công có nhãn phụ `defer` và trạm rỗng.

EECBS chịu trách nhiệm lập đường. Trạng thái của lần lập đường cùng tick, nếu có, và bước di chuyển đã thực thi kế tiếp được ghi ở phía nhãn. Thời điểm bắt đầu phiên sạc, thời điểm EXIT và SoC cuối lượt cũng nằm ở đó. Robot học từ quyết định gán trạm đã chốt. Trường trạm được chọn riêng cho bài toán xếp hạng ứng viên.

## Ranh giới chống rò rỉ

| Phần | Nội dung |
|---|---|
| `features` | Pin chính mình, pha sạc, vị trí láng giềng tương đối, độ lệch ứng viên, khoảng cách BFS, sức chứa, chờ dự báo, biên pin, tuổi dữ liệu, số ý định nhận được và mặt nạ |
| `meta` | ID robot và kịch bản, tick, vị trí tuyệt đối, bản tin đã nhận và dữ liệu beacon để kiểm tra lại |
| `charge_label` | Trạm, lượt, thứ tự hàng, trạng thái phân công, solver, hành động tiếp theo, phiên sạc, EXIT và kết quả |
| Train loader | `dataset6.validate.training_pairs(root, "train")` chỉ xuất cặp `(features, teacher_station)`. Validation dành cho chọn mô hình. Loader từ chối test |

Các chính sách tập trung không phát P2P theo giao thức của D-rule. Để tái tạo đầu vào, một bản sao chỉ quan sát mô phỏng dựng tin bằng D-rule cục bộ trên quỹ đạo đang xảy ra của giáo viên. Ý định phát ở tick t đến sớm nhất t+1. Proxy không đọc trạm mà giáo viên phân công. Tổng thể này là dữ liệu quan sát cục bộ trên quỹ đạo của giáo viên. Khi học trò chạy kín vòng, quỹ đạo và tin thực tế có thể khác.

`validate_row` kiểm tra danh sách trường cho phép, thứ tự cùng độ dài danh sách trạm, nhãn bị mask, dấu thời gian của beacon và P2P, cùng thời điểm của kết quả đến sau dispatch. Không nhập `meta`, hash quan sát, đường tương lai hay dự báo hàng đợi nội bộ của giáo viên vào mô hình. `teacher_station` là chỉ số bắt đầu từ 0 theo thứ tự trạm của hàng. Giữ trật tự hoặc hoán vị đồng thời đặc trưng, mask và nhãn khi tạo batch.

## Bộ dữ liệu và chất lượng

| Tập | Họ bản đồ | Lượt mô phỏng | Quyết định chọn trạm hợp lệ |
|---|---:|---:|---:|
| Train | 14 | 42 | 593 |
| Validation | 3 | 9 | 130 |
| Test giữ riêng | 3 | 9 | 126 |
| Tổng | 20 | 60 | 849 |

Mỗi họ có ba cấu hình 6, 10 và 14 robot với tương ứng 2, 3 và 4 trạm. Việc chia 70/15/15 được khóa theo họ bản đồ trước khi chạy, với seed chia 61218. Kiểm tra hình học chuẩn hóa tám biến thể xoay/lật ở cả mức mặt bằng và bố trí trạm. Bộ sinh dùng ID và seed mới, đồng thời đối chiếu với 13 khóa hình học phát triển đọc được từ các fixture đóng gói cùng 9A. Các ca cũ dùng để điều chỉnh V1–V10 và 9A giữ vai trò dữ liệu phát triển. Test Bước 6 dành cho đánh giá cuối và ở đây chỉ được mở để kiểm tra cấu trúc, tính toàn vẹn và thời gian dữ liệu.

- 60/60 lượt chính hoàn thành. Có 2.532 lần gọi bộ lập đường, không timeout tự nhiên trong tập chính.
- 849/849 nhãn qua mặt nạ cục bộ. Không có nhãn bị lọc năng lượng, hàng lặp theo quy tắc đã định hoặc bản ghi từ tương lai. Không quan sát thấy cặp **đặc trưng giống hệt trong cùng tập** nhưng nhãn khác nhau. Trạng thái gần giống và sự khác biệt thông tin giữa thầy và trò vẫn là giới hạn khi học bắt chước.
- 249 phiên sạc ngắn và 600 phiên sạc cuối trong tập chính. 42 lần chọn trạm khác so với lần gán hợp lệ trước đó của cùng robot.
- Có 595 hàng với tin ngang hàng nhận được. Số liệu SoC, tỷ lệ theo pha và số nhãn từng trạm nằm trong `quality.json`.
- Hai ca kiểm soát nằm ngoài cả ba tập. Ca ép timeout ghi nhận một timeout rồi hoàn thành. Ca cố ý không đủ năng lượng ghi bảy quyết định hoãn rồi dừng vì hết pin. Xem `qa_only.json`.

## Đọc ba hàng thật từ train

| Kịch bản và robot | Quan sát tại lúc gán | Nhãn và kết quả hậu kiểm |
|---|---|---|
| s6-f00-n6, vehicle_0, tick 4 | 24,54%. S0 cách 10 bước, chờ ước lượng 24 tick, slack 15,14. S1 cách 20 bước, chờ 4 tick, slack 12,14 | S0, lượt 1. Sạc bắt đầu ở tick 26. EXIT ở tick 52 còn 84% |
| s6-f00-n14, vehicle_5, tick 21 | 19,23%. S1 và S3 đều cách 7 bước. Slack lần lượt 11,53 và 12,53 | 9A gán S3, lượt 2. Thứ tự phát lệnh là 3. Sạc ở tick 69, EXIT ở tick 111 |
| s6-f00-n10, vehicle_1, tick 31 | 17,60% sau phiên sạc ngắn. S2 cách 2 bước, slack 12,40 | 9A gán S2, lượt 0. Phiên tiếp theo bắt đầu ở tick 47. EXIT ở tick 88 |

Các hàng này minh họa dữ liệu đã ghi và quyết định thực tế. Chờ dự báo là ước lượng của học trò từ quan sát cục bộ. Lựa chọn của 9A còn phụ thuộc vào lịch gán đồng thời của các robot khác.

Đây là dataset khởi đầu cho Behavior Cloning. Các lượt chính đều khả thi và chưa có mẫu timeout tự nhiên, mức tải trên 14 robot hoặc mất gói trong quan sát học trò. Đánh giá closed-loop và bổ sung trạng thái mà chính học trò tạo ra sẽ kiểm tra khả năng tổng quát hóa.
