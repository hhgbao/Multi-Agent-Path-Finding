# Bước 4 · D-rule, đối chứng phi tập trung dùng luật

D-rule dùng cùng môi trường vật lý, LocalView và mạng của Bước 1–3. Mỗi robot tự chọn trạm, định tuyến, nhường cổng nếu cần, hoàn thành sạc và tự đi ra EXIT. Chính sách dùng luật là phiên bản đối chứng cho phần học chọn trạm sau này. Tệp `d-rule.lock.json` lưu cấu hình, seed và mã băm các tệp thực thi để phép so sánh có thể tái lập. Các gói 9A và C9A-net trước đây vẫn có trong ZIP để phục vụ những phép thử đã bàn giao ở Bước 3.

## Chạy từ Windows

Giải nén ZIP. Mở PowerShell tại thư mục chứa `run_acceptance.py`. Dùng Python 3.13. Bộ mô phỏng D-rule chạy bằng thư viện chuẩn trên CPU.

~~~powershell
Set-Location -LiteralPath 'C:\Users\Admin\Downloads\C9A Step 4'

py -3.13 .\run_acceptance.py --out '.\Replay nghiem thu'
Get-Content -LiteralPath '.\Replay nghiem thu\acceptance.json' -Encoding UTF8
Invoke-Item -LiteralPath '.\Replay nghiem thu\index.html'

py -3.13 -m unittest discover -s tests -v
~~~

Thay đường dẫn cho đúng thư mục của bạn. Đặt tên đầu ra mới mỗi lần chạy. Nếu chỉ muốn xem kết quả đã bàn giao, mở `evidence-step4\index.html` ngay. Trang replay chạy trực tiếp trong trình duyệt, có phát tự động, nút lùi và tiến từng tick, thanh kéo và lựa chọn robot. Các tệp nén `.json.gz` chứa toàn bộ trace để kiểm tra lại bằng mã. Trong replay HTML, thông tin của bộ đo được trình bày bên cạnh quyết định, với hai mốc rõ ràng là tick quan sát và tick sau thực thi.

Chạy riêng một ca với bật và tắt P2P, hoặc chạy ca mất mạng có seed.

~~~powershell
py -3.13 .\run_decentralized.py --case blocked_exit --radio both --out '.\EXIT bi chan'
py -3.13 .\run_decentralized.py --case eight_robots --network N5 --seed 7 --radio on --out '.\Mat ket noi N5'
~~~

`--radio off` tắt P2P nhưng beacon còn hoạt động. N5 cắt trao đổi trong tick 30–49 tại kênh mô phỏng. Bước 4 dùng `eight_robots` cho phép thử này, tách khỏi ca trạm đóng `port_outage`.

## Robot chọn trạm

- BFS tính số bước trên bản đồ tĩnh, tính cả đường vòng qua tường. Robot dùng beacon hợp lệ để biết cổng bận và đếm các ý định P2P còn hạn có ETA đi trước mình. Từ đó, nó ước lượng độ chờ gồm 12 tick cho cổng bận, 10 tick cho mỗi ý định đến trước và phụ phí khi dữ liệu cũ hoặc chưa biết.
- `service_forecast.py` tính `slack = pin − 0,5 × số bước − 0,1 × số tick chờ − 2`. Số 2 là điểm phần trăm pin dự phòng lấy từ hợp đồng 9A. Slack là ước lượng vì hàng chờ và đường đi có thể thay đổi. Trạm đóng hoặc không thể đến với pin hiện tại theo đường tĩnh bị loại khỏi tập ứng viên.
- D-rule ưu tiên thời gian tới lượt `số bước + tick chờ`, cộng phạt `12 × max(0, −slack)`. Khi hai trạm đều dự báo đủ pin, lựa chọn nghiêng về trạm có thể phục vụ sớm hơn. Robot giữ mục tiêu tối thiểu 3 tick khi phương án còn khả thi, yêu cầu điểm cải thiện ít nhất 4 trước khi đổi và hạn chế đi vòng xa thêm khi pin thấp.

| Ví dụ robot có 12% | A | B | C |
|---|---:|---:|---:|
| Số bước | 4 | 8 | 12 |
| Chờ ước lượng, tick | 50 | 5 | 0 |
| Slack, điểm phần trăm | 3 | 5,5 | 4 |
| Thời gian dự báo tới sạc, tick | 54 | 13 | 12 |

Trong ví dụ, B giữ được nhiều pin nhất. D-rule mặc định xếp C trước B khi chưa tính giữ mục tiêu hoặc các quan sát khác, vì cả hai có slack dương và C được phục vụ sớm hơn một tick. Bộ học sau này có thể học cách xếp những trường hợp gần hòa từ nhãn giáo viên. Điểm nối trong mã là `ChargingRule.station_priority(view, assessment)`. Bài đối chứng D-rule và D-learn có thể chia sẻ tập ứng viên, cơ chế giữ trạm, quy tắc sạc và luật di chuyển. Điểm mô hình sẽ cần thang điểm rõ ràng nếu muốn so sánh hoặc giữ nguyên ngưỡng đổi trạm 4.

## Vòng đời và phục hồi

Replay ghi hai loại mốc. `decision` là lúc robot quan sát và chọn hành động. `execution` là trạng thái do môi trường đã thực thi. Những trạng thái ngắn như REQUESTING hoặc SELECTING có thể cùng xảy ra ở một tick. Robot có thể bỏ qua pha sạc ngắn nếu pin đủ.

~~~text
IDLE → REQUESTING → SELECTING → APPROACHING ↔ WAITING
                                                  ↓
                     SHORT_CHARGING → CONTINUE → FULL_CHARGING
                            ↓                          ↓
                         YIELDING                   EXITING
                            ↓                          ↓
                         PARKING                    COMPLETED
                            ↓
                         RESELECTING → quay lại chọn trạm
~~~

Đến 20%, robot xét các ý định đang còn hạn. Nếu robot khác sắp tới và dự trữ chờ của nó thấp hơn thời gian nạp phần còn lại cộng biên bàn giao, robot đang sạc tìm ô đỗ. Nó chỉ nhường khi có thể đi sang ô đỗ ngay và đủ năng lượng ước tính cho hai lượt đi, sáu tick đỗ, thời gian chờ pha và 2 điểm dự phòng. Nếu thiếu điều kiện, nó tiếp tục sạc đến 90%. Dự phòng này chưa bao quát mọi tắc nghẽn trong tương lai.

Robot đầy pin giải phóng cổng. Nếu thấy EXIT còn bị chiếm và có không gian tiếp cận, nó tiến tới một ô chờ bên cạnh. Nó vẫn dùng quy tắc tránh xung đột từ Bước 3. Ở lối chỉ có một ô tiếp cận, robot giữ lối trống khi có thể và chờ cửa thông. Một EXIT bị chặn vĩnh viễn được ghi là ca không hoàn thành khi chạm giới hạn tick.

## Kết quả nghiệm thu đã lưu

| Replay | Đạt chuẩn EXIT | Tick cuối | Bằng chứng tình huống |
|---|---:|---:|---|
| solo | 1/1 | 24 | Sạc lần đầu ở tick 4. Ra EXIT với 88% |
| one_port | 3/3 | 64 | Sạc lần đầu ở tick 2, 22 và 42. Cổng chỉ có một robot |
| yield_short | 3/3 | 70 | Vehicle_0 nhường sau phiên 20%, sau đó quay lại sạc 90%. Vehicle_1 vào sạc ở tick 9 |
| reroute | 4/4 | 66 | Vehicle_0 nhận beacon trạm 0 đã đóng và chuyển sang trạm 1 |
| outage | 8/8 | 92 | Tiếp tục di chuyển trong N5. Không giao gói trong cửa sổ ngắt |
| narrow | 6/6 | 76 | Robot qua đoạn hẹp, không có vi phạm thực thi |
| blocked_exit | 2/2 | 57 | Vehicle_0 giải phóng cổng, chờ EXIT, ra ở tick 37 với 86,6%. Vehicle_1 tiếp tục sạc rồi hoàn tất ở tick 57 |

Cả bảy ca đạt, tổng cộng **27/27 lượt robot ra EXIT đủ pin**, không ghi nhận va chạm hoặc cạn pin. Các ca này xác nhận robot biết tự xử lý những tình huống cụ thể trong mô phỏng. Chúng thuộc bộ phát triển và nghiệm thu, không dùng làm tập test cuối cho so sánh với Machine Learning.

## Xác nhận giáo viên đã tắt

Bộ nghiệm thu được chạy thêm từ một thư mục rút gọn chỉ có mã D-rule, luật vật lý, cấu hình JSON và trình tạo replay. Thư mục đó không có ZIP 9A, EECBS, bộ tích hợp 9A, Mesa, NumPy, SciPy, tập train hoặc checkpoint. Cả bảy ca vẫn đạt. Bằng chứng nằm ở `evidence-step4/teacher-off-audit.json`. Tệp `evidence-step4/regression.json` đối chiếu các ca cũ với Bước 3.

Giới hạn hiện tại gồm mô phỏng đồng bộ tick, cảm biến theo vùng lưới và không có bảo đảm thoát kẹt ở tất cả bố cục. Chính sách đã khóa cho phép kiểm tra phần học chọn trạm sau này trên cùng điều kiện. Cách chạy C9A-net và mạng N0–N8 nằm ở [NETWORK.md](NETWORK.md).
