# Bước 9 · Pilot benchmark cho robot sạc pin

Bản này lấy ZIP Bước 8 làm mốc. Các kết quả đã đồng bộ lịch xin sạc ở Bước 9 được lưu riêng. Xem **step9_protocol.md** để viết Methods và Experimental Setup. Tập test Bước 6 vẫn giữ khóa.

## Chạy bằng PowerShell

Giải nén ZIP vào thư mục có dấu cách nếu muốn. Mở PowerShell tại thư mục chứa benchmark9.py. Dùng Windows x64 và Python 3.13. Solver EECBS của 9A đã đóng gói. Runtime phi tập trung dùng NumPy CPU. Chạy cả hệ tập trung cần thêm Mesa và SciPy.

~~~powershell
py -3.13 -m venv .venv
$step9Python = Join-Path $PWD '.venv\Scripts\python.exe'
& $step9Python -m pip install -r .\requirements-step9.txt
& $step9Python .\freeze9.py
& $step9Python .\benchmark9.py pilot --smoke --validation .\evidence-step9\validation\validation.json --out '.\Pilot smoke Windows'
Get-Content '.\Pilot smoke Windows\runs.csv'
~~~

Smoke mặc định chạy ca 16 robot, 4 trạm trên hai mạng N0/N5 cho C9A-net, D-rule và D-learn. Mỗi đường dẫn đầu ra phải mới. Chạy lại toàn bộ validation, 96 lượt factorial, các ca tải cùng tỷ lệ và hai mốc C9A-ideal bằng script sau.

~~~powershell
.\reproduce9.ps1 -Python $step9Python -Out 'Lan chay Step 9'
~~~

Nếu PowerShell chặn thực thi script, gọi các lệnh Python trực tiếp.

~~~powershell
& $step9Python .\benchmark9.py validation --out '.\Validation lap lai'
& $step9Python .\benchmark9.py pilot --validation '.\Validation lap lai\validation.json' --out '.\Pilot day du'
& $step9Python .\summarize9.py '.\Pilot day du'
& $step9Python .\audit9.py --out '.\Audit lap lai' --trace '.\Pilot day du\p9-0-n16-m4-nominal-N5-C9A-net.gz'
& $step9Python -m unittest discover -s tests
~~~

Không cần huấn luyện lại hoặc tải PyTorch để chạy pilot. Bộ kiểm thử đầy đủ có kiểm tra checkpoint PyTorch từ Bước 7, nên cần cài PyTorch nếu muốn chạy toàn bộ suite. Có thể chạy riêng Bước 9 bằng lệnh sau.

~~~powershell
& $step9Python -m unittest discover -s tests -p test_benchmark9.py
~~~

## Audit môi trường và đường truyền

| Hạng mục | Nơi kiểm tra | Kết quả hoặc cách đưa vào thí nghiệm |
|---|---|---|
| Bản đồ, vị trí, pin, cổng | benchmark9_cases.py, World.__init__, integration/net_server_worker.py::build, 9A benchmarks/moc4.py::run_case | Cùng fixture và SHA-256; mỗi trạm một cổng |
| Lịch xin sạc | 9A agents/vehicle.py::needs_charging, benchmark9.py::local_episode, net_server_worker.py::serve | Tick hành động 1 là hành động đầu; 0 và 1 cùng mở ngay. Trước mốc robot chờ tại chỗ, không chạy policy hoặc recovery, vẫn mất 0,1 điểm pin/tick |
| Đi, chờ, sạc, hoàn thành | shared_sim/world.py::step và apply_service, shared_sim/physics.py, integration/prepare.py | 0,5/0,1/5 điểm pin, sạc ngắn 20%, sạc đầy 90%, đến EXIT sau sạc đầy và được tính đủ chuẩn từ 50% |
| An toàn | shared_sim/physics.py::movement_errors, World.step, 9A sim/charging_routes.py | Cổng và ô đệm được World kiểm tra; vi phạm chuyển động ghi riêng. Các chính sách tránh va chạm và điều phối được giữ theo từng hệ |
| Giới hạn mô phỏng | centralized.lock.json, shared_sim/world.py, run_c9a_net.py, 9A benchmarks/moc4.py | 240 tick cho đối chứng chính. 9A-ideal chạy thêm giới hạn wall-clock 35 giây như bản gốc. C9A-net còn có hết hạn gói lệnh, EECBS 2 giây mỗi lần tìm |
| Khác biệt chính sách | agents/negotiating_orchestrator.py, local_sim/charging_rule.py, local_sim/recovery.py | Hungarian, EECBS và quyền vào cổng ở 9A; luật tiếp cận và thông báo ý định P2P ở robot. Đo ảnh hưởng toàn hệ thống |
| Khác biệt truyền thông | run_c9a_net.py::run, integration/net_server_worker.py::serve, local_sim/network.py | 9A bản mạng chỉ thấy báo cáo đã giao. World chỉ áp lệnh từ gói nhận. Cùng seed và profile; loại kênh, số gói và thời gian giao cơ sở khác nhau |

9A-net sử dụng tick vật lý của báo cáo đã nhận để kiểm tra mốc release. Đồng hồ điều phối bên trong vẫn tiến theo các batch lệnh. Trong ca release = 6, hai hệ giữ nguyên tọa độ ở năm tick đầu và pin lần lượt là 14,9, 14,8, 14,7, 14,6, 14,5%. Audit N0 khớp toàn bộ 65 tick trên fixture chuẩn với đầu ra EECBS đã lưu, bao gồm kiểm tra fingerprint yêu cầu solver. Audit N5 kiểm gói được giao, dữ liệu đã biết và tick lệnh được thực thi. Trong ca kiểm tra, 20 tick ngắt mạng giữ nguyên quan sát server và không có lệnh được áp, lệnh trở lại ở tick mạng 50. Xem evidence-step9/audit/audit.json.

## D-learn và thử nghiệm bộ giám sát

| Chính sách | Thành công validation N0 | EXIT đủ pin | Cạn pin | Chờ max / P95 |
|---|---:|---:|---:|---:|
| D-rule | 13/15 | 110/126 | 2 | 79 / 57,0 |
| D-BC | 10/15 | 98/126 | 5 | 99 / 64,0 |
| D-DAgger vòng 1 | 13/15 | 114/126 | 2 | 99 / 64,85 |
| DAgger + giám sát | 12/15 | 110/126 | 3 | 99 / 64,90 |

D-learn là checkpoint DAgger vòng 1. Bộ giám sát thử nghiệm xét lại trạm nếu sau 5 tick vẫn chưa cải thiện khoảng cách tốt nhất, biên pin dự báo dưới 4 điểm, đã qua 8 tick kể từ lần đổi do giám sát, và có lựa chọn thay thế với dự phòng tốt hơn khi tính đường tránh robot đang thấy. Nó kích hoạt 4 lần trên 2 ca. Ca s6-f11-n14 chuyển từ thành công sang cạn pin. Hai bản vẫn cùng thất bại ở s6-f08-n10. Kết quả không đạt tiêu chí sống sót nên bộ giám sát bị loại khỏi D-learn. Giữ kết quả âm cho ablation.

## Đọc dữ liệu bàn giao

- evidence-step9/pilot/runs.csv là bảng từng lượt. paired.json là so sánh C9A-net với D-rule theo mạng và theo tải. Chênh lệch makespan bằng D-rule trừ C9A-net trên cặp cả hai thành công.
- evidence-step9/pilot/summary.json tổng hợp 96 lượt chính riêng với ca bổ sung. Hai mốc C9A-ideal nằm trong runs.csv.
- evidence-step9/validation/validation.json có D-rule, BC, DAgger và bản giám sát. Replay JSON gzip lưu quan sát, đề xuất, thực thi và trạng thái theo tick.
- evidence-step9/extra-network có sáu lượt N2/N4 trên cùng một fixture. Đây là smoke, chưa đủ mẫu để suy rộng. Ca N2 minh họa rằng xác suất thu đủ tất cả báo cáo trong cùng tick giảm nhanh với kích thước đội.
- step9.lock.json khóa source benchmark, hai checkpoint, cấu hình 9A và D-rule, manifest Bước 6, profile mạng, seed pilot và protocol có giả thuyết, metric và cách xử lý thất bại. File chỉ xác nhận thiết kế đã khóa. Nếu đăng ký thêm test 16/50 robot, cần manifest riêng theo họ bản đồ và seed mới trước khi chạy test đó.

Pilot chạy hai họ bản đồ phát triển, chưa đủ bằng chứng cho một ngưỡng tổng quát. Mốc release điều khiển lịch yêu cầu, robot hiện diện trong mô phỏng từ đầu. Thời gian chờ trong bảng gồm thời gian đi đến lần sạc đầu tiên. Các robot chưa được phục vụ báo riêng. Phép đo wall-clock được thực hiện trong khi có các tiến trình benchmark khác chạy, nên dùng để ước lượng chi phí tái lập ở máy này. Chi phí CPU toàn hệ tập trung không được suy ra từ CPU của tiến trình Python cha.


## Kết quả 96 lượt chính

| Mạng | Phương pháp | Ca hoàn thành | EXIT đủ pin | Cạn pin | Chưa được sạc | Chờ max / P95 |
|---|---|---:|---:|---:|---:|---:|
| N0 | C9A-net | 11/16 | 371/528 | 3 | 53 | 218 / 159,30 |
| N0 | D-rule | 6/16 | 187/528 | 10 | 188 | 113 / 80,10 |
| N0 | D-learn | 7/16 | 241/528 | 9 | 163 | 153 / 109,00 |
| N5 | C9A-net | 10/16 | 299/528 | 6 | 90 | 222 / 155,60 |
| N5 | D-rule | 6/16 | 192/528 | 10 | 196 | 107 / 88,35 |
| N5 | D-learn | 7/16 | 256/528 | 9 | 169 | 174 / 117,00 |

Không ghi nhận vi phạm vật lý trong 96 lượt. C9A-net có hai lượt chạm giới hạn 240 tick, đều ở 50 robot, 4 trạm, pin nominal, N0. Không ghi nhận mã search_timeout từ EECBS ở các lượt C9A-net chính. Đây là bộ đếm timeout tìm kiếm tường minh, khác bộ phân loại timeout rộng hơn của C9A-ideal.

C9A-net và D-rule cùng hoàn thành sáu ca mỗi điều kiện. Trên sáu cặp cùng thành công, D-rule chậm hơn 13 tick ở N0 và nhanh hơn 4 tick ở N5. Nhóm ca thất bại chứa nhiều robot chưa sạc. Vì vậy P95 hoặc max thấp hơn không đủ để kết luận công bằng hơn.

Với 50 robot, 8 trạm, pin nominal, C9A-net và D-learn đều hoàn thành cả bốn ca ghép theo bản đồ và mạng. D-rule thất bại cả bốn. Cặp cùng tải 12/3 và 24/6 có đủ sáu phép so sánh theo mạng và phương pháp ở mỗi quy mô. Cả hai quy mô đều hoàn thành, với makespan khác nhau. Sáu lượt bổ sung N2/N4 chỉ chạy trên một fixture. Ở N2, C9A-net không thu được lô telemetry đầy đủ để gọi solver trong 240 tick; ở N4 có 14 lượt gọi solver và một robot cạn pin. D-rule và D-learn đều đạt 16/16 EXIT trong hai smoke này. Các con số minh họa tác động của giao thức gom lô; chưa đủ mẫu để khái quát sang kiến trúc tập trung khác.

Ablation s6-f11-n14 cho thấy D-DAgger đạt 14/14 ở tick 107, còn bản giám sát đổi trạm ba lần và dừng ở tick 89 với 10/14 EXIT. Đây là đánh đổi đã đo trong validation, chưa xác định được mỗi lần đổi trạm đóng góp bao nhiêu vào thất bại. Replay được lưu trong evidence-step9/validation.
