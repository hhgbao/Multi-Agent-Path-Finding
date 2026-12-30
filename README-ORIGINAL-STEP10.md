# Bước 10 · Benchmark xác nhận

## Cài trên Windows

Giải nén ZIP, mở PowerShell tại thư mục có run10.py. Dùng Python 3.13 x64. Khóa Bước 9 giữ nguyên. Bản chạy benchmark dùng NumPy CPU, Mesa và SciPy. EECBS đi kèm archive Centralized 9A. Không cần train lại. Nếu chưa có thư viện, cần mạng để tải các gói.

~~~powershell
py -3.13 -m venv .venv
$step10Python = Join-Path $PWD '.venv\Scripts\python.exe'
& $step10Python -m pip install -r .\requirements-step9.txt
& $step10Python .\freeze9.py
& $step10Python -m unittest discover -s tests -p test_step10.py
& $step10Python .\run10.py --smoke --out '.\Smoke Step 10'
~~~

Smoke dùng ca phát triển 16 robot, 4 cổng, pin nominal. Cả ba phương pháp chạy N0/N5. Tệp output mỗi job lưu SHA fixture, seed mạng, phương pháp và metric. Giải nén ZIP ra thư mục trống có dấu cách cũng dùng cùng lệnh.

## Chạy lại theo manifest đã khóa

~~~powershell
& $step10Python .\dispatch10.py --out '.\Benchmark lap lai' --central 4 --local 6
& $step10Python .\report10.py --execution '.\Benchmark lap lai' --out '.\Report lap lai'
& $step10Python .\paper10.py --execution '.\Benchmark lap lai' --out '.\Report lap lai'
~~~

Chạy lại cùng câu lệnh và cùng số shard để tiếp tục sau khi dừng. Mỗi shard có source EECBS và scratch riêng. Chỉ tiếp tục khi phiên chạy trước đã dừng. Các job có JSON hoàn chỉnh sẽ được bỏ qua. Nếu máy ít nhân hoặc thiếu RAM, dùng ít shard hơn với thư mục đầu ra mới. Thời gian phụ thuộc CPU và EECBS. Không sử dụng timing từ hai mức song song như phép so hiệu suất phần cứng. Hai lần lỗi hạ tầng vẫn thiếu kết quả thì job còn trong coverage.json. Các lỗi được lưu dưới errors và có thể kiểm tra trước khi thử lại.

Bản report đã nộp chứa runs.csv, cells.csv, summary.csv, paired.csv, network_deltas.csv, failures.csv, coverage.json, hai hình SVG, results.tex và replay_selection.json. Dùng lệnh sau để tái tạo các replay đã chọn.

~~~powershell
.\replay10.ps1 -Python $step10Python -Out 'Replay lap lai'
~~~

Nếu PowerShell chặn file ps1, gọi trực tiếp, thay số job theo danh sách replay_selection.json.

~~~powershell
& $step10Python .\run10.py --out '.\Replay 0027' --replay 27
~~~

## Phạm vi diễn giải

- Nhánh A đánh giá holdout Bước 6, 9 fixture từ 3 họ. Runner chỉ lấy hình học và điều kiện đầu từ manifest. File nhãn giáo viên không đi qua đường thực thi.
- Nhánh B đăng ký 432 lượt trên ba họ tường mới, với toàn bộ ma trận mức tải, cổng sạc, pin, mạng và phương pháp. Có thêm ba lượt C9A-ideal ở 16 robot, 8 cổng, pin nominal và N0. D-learn đồng nhất với checkpoint DAgger vòng 1.
- Dùng mẫu số hoàn thành theo từng ô. Đọc số ca cả hai thành công kèm chênh lệch makespan. Số âm trong so sánh kiến trúc là D-rule nhanh hơn. P95 chờ chỉ bao gồm robot được sạc. Đọc kèm unserved và demand_count.
- Trường capacity_events đếm các lỗi bác thao tác cổng được báo trong môi trường, trong đó invalid_dock gồm cả các trường hợp cổng không khả dụng. CPU time của hệ tập trung để trống vì thời gian CPU của tiến trình con solver chưa được cộng. P95 decision đo lời gọi policy cục bộ; P95 server response đo chờ phản hồi của tiến trình tập trung. Recovery ở C9A-net là lệnh được áp dụng đầu tiên sau khi kết nối lại; ở robot phi tập trung là gói đến đầu tiên. Các trường này không cùng phạm vi đo và đọc riêng.
- Hình SVG và LaTeX lấy số từ JSON lượt chạy. Bảng có thể xuất cả khi benchmark chưa xong; coverage.json lưu mọi ID còn thiếu. Chỉ dùng bản final khi coverage khớp trạng thái mà report công bố.

Xem step10_protocol.md để biết thiết kế và tiêu chí xử lý lỗi. Manifest SHA ghi tại evidence-step10/design.sha256. Các mốc 64 robot, 10/50% loss, tắt Beacon/P2P riêng, ngưỡng 29–33 yêu cầu và so Hybrid/EECBS chưa nằm trong ma trận khóa này.

Trong ZIP tạm, thư mục **evidence-step10/interim-latest** chứa báo cáo chốt theo snapshot. coverage.json ghi mẫu số kế hoạch, các lượt đã phân tích và từng lượt chưa có kết quả tại thời điểm chốt. Thư mục execution có thể chứa thêm lượt vừa hoàn tất trong lúc đóng gói. Chạy report10.py trên thư mục execution để đọc kết quả mới nhất của bản sao.
