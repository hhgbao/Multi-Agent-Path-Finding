# Bước 1 · Môi trường mô phỏng dùng chung cho sạc robot

**Chạy trên Windows bằng PowerShell, CPU.** Mô-đun này triển khai và kiểm tra vật lý dùng chung cho cấu hình Centralized 9A và bộ điều khiển robot của phần phi tập trung. Phần điều khiển phi tập trung ở đây là một chuỗi hành động mẫu dùng để kiểm tra giao diện vật lý. LocalView, tin nhắn và chính sách tự chọn trạm thuộc các bước kế tiếp.

## Chạy nhanh sau khi giải nén

Cài Python 3.13 64-bit và Python Launcher. Bản này được kiểm tra với Python 3.13.7. Đặt `$step1Root` thành đường dẫn đã giải nén, nơi có `demo_world.py`. Các lệnh ở mục này chỉ cần Python.

~~~powershell
$step1Root = 'C:\Users\Admin\Downloads\C9A Step 1'
Set-Location -LiteralPath $step1Root
py -3.13 .\demo_world.py
py -3.13 -m unittest discover -s tests -v
~~~

Kịch bản mẫu đặt một robot có 8% pin cách trạm một ô. Robot đến trạm ở tick 1 còn 7,5%. Nó bắt đầu nạp ở tick 2, đạt 20% ở tick 4 và nhường cổng, đi sang ô đệm ở tick 5. Nó quay lại sạc ở tick 8, đạt 90% ở tick 22, ra EXIT ở tick 24 với 89%. Mỗi bước di chuyển tốn 0,5 điểm pin và tick đứng đợi ở ô đệm tốn 0,1 điểm.

## Chạy hệ tập trung và phép đối chiếu

Các lệnh này cài Mesa, NumPy, SciPy, cần Internet khi máy chưa có các gói. File ZIP 9A chứa sẵn EECBS cho Windows. Sử dụng trực tiếp Python của venv để chạy, không cần activate hay thay chính sách PowerShell. Hãy dùng các tên thư mục kết quả mới cho mỗi lượt.

~~~powershell
py -3.13 -m venv .venv
$step1Python = Join-Path $PWD '.venv\Scripts\python.exe'
& $step1Python -m pip install -r .\requirements-step1.txt

& $step1Python .\run_central.py --out '.\Centralized demo'
Get-Content -LiteralPath '.\Centralized demo\central-summary.json'

& $step1Python .\run_parity.py --smoke --out '.\Parity smoke'
& $step1Python .\run_parity.py --out '.\Parity full'
Get-Content -LiteralPath '.\Parity full\parity.json'
Import-Csv -LiteralPath '.\Parity full\parity.csv' | Format-Table case_id,outcome,ticks,parity_9a,parity_world
~~~

Ca mặc định của `run_central.py` là `development-s101-narrow-outage`. Đây là ca **đóng trạm**, có phiên sạc đang diễn ra và các lượt xin sạc khác phải điều chỉnh. Để chạy ca 50 robot, dùng `--case rooms-s1-n50-m8-tight`. Tham số `--workers 2` của `run_parity.py` có thể chạy hai ca đồng thời. Mặc định chạy tuần tự để giảm tranh CPU với EECBS. Nếu máy chạm trần 35 giây ở một ca, dùng lượt tuần tự và tên thư mục đầu ra mới. Bộ đối chiếu xem ca chạm trần máy là lượt chưa kiểm chứng đủ và ghi rõ vào JSON.

## Phần nào được dùng chung

| Tệp | Vai trò |
|---|---|
| `centralized.lock.json` | Hash của ZIP gốc, cấu hình Hungarian + EECBS + stabilize + dedicated + flow, 2 lần thử lại, 240 tick, 35 giây mỗi lượt và 2 giây mỗi lần gọi EECBS |
| `integration/prepare.py` | Kiểm tra hash, tạo bản gốc để đối chiếu và bản tích hợp trong thư mục kết quả. Bản tích hợp gọi hàm vật lý chung tại các điểm đã xác định trong 9A |
| `shared_sim/physics.py` | Hao pin, nạp pin, sức chứa cổng một xe, kiểm tra bước di chuyển, xác nhận đến EXIT và lý do dừng |
| `shared_sim/world.py` | Cập nhật trạm, phiên sạc, ô đệm và bước đi từ các lệnh đã chọn. Có thể gọi bằng Python mà không nạp Mesa hoặc EECBS |
| `integration/run_worker.py` | Ghi tín hiệu thực thi từ 9A và ghi hoặc phát lại đầu vào, đầu ra bộ giải |
| `run_central.py` | Chạy trực tiếp Hungarian và EECBS thật từ bản tích hợp |
| `run_parity.py` | Đối chiếu gốc, tích hợp và World từng tick |
| `evidence/` | Bảng tổng hợp, kết quả từng ca và trace mẫu của lượt đã xác minh |

Mỗi tick xử lý thay đổi trạng thái trạm trước, sau đó xét gắn vào cổng, tăng pin hoặc nhả cổng, thực thi chuyển động đồng thời, trừ pin và xác nhận EXIT. Robot di chuyển được trừ pin theo mức đầu tick. Robot ở yên và đang sạc không bị trừ thêm pin chờ. Robot ở ô trạm sạc có thể nạp trong tick bắt đầu phiên. Robot vừa bước tới ô trạm sẽ được xét gắn vào cổng từ tick tiếp theo.

Mỗi cổng là một ô lưới với sức chứa một robot. A1 kích hoạt nhu cầu theo cấu hình của bộ điều khiển. Các mốc sạc là 20% cho phiên ổn định và 90% cho phiên cuối. Đạt chuẩn cần sạc xong, vào đúng EXIT và pin còn ít nhất 50%. EXIT được tính như một ô thật trong tick robot đi vào. Robot đã hoàn tất không còn chiếm ô ở tick tiếp theo. Một robot hết pin làm dừng lượt theo hợp đồng của 9A.

Bộ điều khiển chịu trách nhiệm chọn mục tiêu, quyết định có nhường cổng ở 20% hay không, gán ô đệm và đề xuất bước đi. Mô phỏng kiểm tra quyền chiếm ô, gọi luật vật lý và ghi lỗi khi hai đề xuất xung đột. World hỗ trợ phát cùng một băng lệnh cho nhiều bộ điều khiển. Chính sách phi tập trung ở bước sau sẽ chỉ nhận LocalView. Không truyền đối tượng World hoặc bản trạng thái toàn đội cho từng robot khi triển khai LocalView.

## Parity kiểm tra gì

1. Chạy ZIP 9A gốc trên đầu vào phát triển với EECBS thật. Ghi vị trí, pin, phiên sạc, trạm đang mở, hành động, ô đệm, lệnh phân công, các yêu cầu, các lần gọi solver và kết cục. Hai ca ép timeout có chủ ý đi theo cơ chế tiêm lỗi có sẵn của fixture.
2. Chạy bản tích hợp từ đúng ZIP với cùng fixture. Các đầu vào solver phải khớp từng lần gọi trước khi phát lại kết quả tương ứng. Đối chiếu theo tick gồm vị trí, pin, trạng thái, trạm đích, hàng phân công, thời điểm sạc, EXIT và lý do dừng. Việc phát lại bộ giải loại sai khác do thời gian máy trong lần giải thứ hai.
3. Chạy World trên những lệnh thực thi đã ghi. Vị trí, pin, pha vật lý, cổng, ô đệm, phiên sạc, EXIT, tình trạng an toàn và kết cục phải khớp. Trạm đích và thứ tự ưu tiên thuộc bộ điều khiển nên được so ở phép đối chiếu 9A gốc và 9A tích hợp.
4. Kiểm tra va cùng ô, đổi cạnh, xuyên tường, ô đệm trùng, đóng cổng khi đang sạc, vào EXIT sớm và pin thiếu bằng bộ unit test độc lập.

Sai số SoC cho phép là 0,000001 điểm phần trăm. Một ca có kết cục `battery_failure` vẫn có thể đạt parity nếu cả ba lượt có cùng diễn biến và cùng tick dừng. Đây là kiểm thử tương đương, không phải benchmark so hiệu năng C và D. Các fixture được dùng ở đây đều thuộc tập phát triển hoặc hồi quy. Các khoảng thời gian chạy máy trong trace phục vụ chẩn đoán. Chúng không dùng để so tốc độ khi bản tích hợp phát lại các câu trả lời của solver.

## Đọc trace và tiếp tục phát triển

Mỗi ca tái lập có `fixture.json`, `original.json.gz` và `integrated.json.gz`. Có thể đọc bằng Python.

~~~powershell
& $step1Python -c "import gzip,json; p=r'.\Parity full\case-00\original.json.gz'; d=json.load(gzip.open(p,'rt',encoding='utf-8')); print(d['frames'][0])"
~~~

World nhận hành động qua `World.step(services=..., moves=..., availability=..., bays=...)`. `services` là lệnh đặt vào cổng, nạp hoặc nhả đang được thực hiện ở tọa độ đầu tick. `moves` là bảng ID robot → ô tiếp theo, bỏ qua ID để đứng yên. `availability` nhận các thay đổi mở hoặc đóng cổng của kịch bản. `bays` là các yêu cầu giữ ô đệm do bộ điều khiển đưa ra, dùng từ đầu vào có quyền. Các mốc `start_tick` và `end_tick` trong bản ghi phiên dùng chỉ số của 9A, bắt đầu từ 0. State sau lần cập nhật thứ nhất có `tick=1`. Chỉ số đến lần sạc đầu tính theo tick hiển thị.

Bước kế tiếp là ánh xạ cấu trúc `StaticMap`, `RobotState` và `Move` của các phiên bản phi tập trung trước sang giao diện này. Khi xây dựng LocalView, cần kiểm tra ảnh hưởng của thay đổi trạng thái robot ngoài tầm nhìn lên quyết định cục bộ. Giao thức nhường đường, tự chọn trạm, giới hạn thời gian chạy của bộ điều khiển D và benchmark dưới điều kiện mất gói được triển khai ở các bước riêng.
