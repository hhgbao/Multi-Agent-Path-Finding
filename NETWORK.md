# Mô hình truyền thông và C9A-net

## Lịch lỗi và cách sử dụng

| Mã | Điều kiện đã hiện thực |
|---|---|
| N0 | Không mất gói và không thêm trễ. P2P và cam kết vốn trễ một tick |
| N1 / N2 / N3 | Mất gói độc lập 10% / 30% / 50% theo seed, chiều, nguồn, đích, tick và thứ tự |
| N4 | Cộng 3 tick vào lịch giao gốc |
| N5 | Cắt các kênh mô phỏng tại tick 30–49, mở lại ở 50 |
| N6 | Mất liên lạc khi đầu gửi hoặc đầu nhận nằm trong vùng x=4–7, y=0–8 của fixture |
| N7 | Tắt tin ngang hàng và cam kết gửi tới trạm ở D, giữ beacon và đường nối máy chủ của C |
| N8 | Tắt báo cáo, lệnh, P2P, cam kết và beacon. D còn cảm biến cục bộ và công tắc tiếp xúc của cổng |

Các kênh dùng chung `Network` trong `local_sim/network.py`. Sự cố ở thời điểm gửi và ở thời điểm gói tới hạn đều được kiểm tra. Vùng N6 dùng vị trí đầu cuối tại thời điểm phát. Cam kết tại trạm có khóa theo robot, số thứ tự và hạn dùng. Mỗi lời gia hạn cập nhật hạn. Tin cũ không đè tin mới. Tin hủy mất gói vẫn được xử lý theo hết hạn. Beacon phát số cam kết còn hiệu lực. D-rule dùng các ý định P2P cụ thể để tính người tới trước, tránh cộng một robot lần nữa từ tổng beacon.

## Kiến trúc C9A-net được kiểm chứng

- Tiến trình World đóng vai trò vật lý. Nó gửi vị trí và pin thành các gói uplink riêng của robot, cùng một báo cáo trạng thái trạm. Dữ liệu động ban đầu cũng đi qua kênh này.
- Tiến trình máy chủ dựng bản sao 9A từ báo cáo đã đến. Nó chạy đúng cấu hình Hungarian + EECBS của 9A và xuất lệnh theo lô. Khi chưa có đủ báo cáo của cùng một tick, nó chờ và giữ quan sát cuối. Trong lúc chờ, World vẫn chạy tick, robot đứng yên, pin chờ tiếp tục được tính.
- Lệnh di chuyển, phiên sạc và quyền ô đệm đi qua một gói downlink tới bus thực thi theo lô. Cấu hình này chọn thực thi đồng thời một lô để giữ tính đúng đắn của quỹ đạo chung như đi nối đuôi. Một lô hết hạn không được thực thi. Nếu mất gói, có các lần gửi lại trong hạn.
- Máy chủ lập bước logic mới sau khi lô trước đã được bus thực thi. Hàng rào đồng bộ của mô phỏng dùng biên cập nhật đó. Cách này kiểm tra được ranh giới dữ liệu mạng và tái hiện 9A ở N0. Kết quả C9A-net phản ánh chính sách **chờ đủ báo cáo và giao lệnh theo lô** này. Nếu muốn nghiên cứu hệ tập trung dùng lệnh từng robot, bản sao dự báo hoặc giao thức ACK trên đường truyền riêng, cần mô hình hóa các biến thể đó và xác nhận mới.

Ở N0, C9A-net phát lại cùng trả lời EECBS của ca 9A `development-s101-narrow-outage`. Mỗi bài toán gọi solver được so trước khi nhận lời giải. Thân xe, pin, trạng thái trạm, ô đệm, các phiên sạc và EXIT khớp với 9A gốc qua 65 tick. Ở N5, trace lưu riêng trạng thái World và gói quan sát cuối mà máy chủ đã nhận. Có thể kiểm tra pin thật giảm trong khoảng 30–49 trong khi quan sát máy chủ giữ nguyên.

## Chạy C9A-net trên Windows

Từ thư mục đã giải nén chứa `run_c9a_net.py`, cài phụ thuộc mô phỏng headless một lần. Không cần GPU. ZIP có bộ giải EECBS Windows từ bản 9A.

~~~powershell
py -3.13 -m venv .venv
$c9aPython = Join-Path $PWD '.venv\Scripts\python.exe'
& $c9aPython -m pip install -r .\requirements-step1.txt

& $c9aPython .\run_c9a_net.py --network N0 --out '.\C9A N0 parity'
& $c9aPython .\run_c9a_net.py --case port_outage --network N5 --seed 7 --out '.\C9A N5'
py -3.13 .\run_decentralized.py --case port_outage --network N5 --seed 7 --radio on --out '.\D N5'

Get-Content -LiteralPath '.\C9A N0 parity\summary.json'
Get-Content -LiteralPath '.\C9A N5\summary.json'
~~~

Để tái lập các cặp dùng chung ca đóng trạm, chạy mỗi cấu hình ở một thư mục mới.

~~~powershell
foreach ($profile in 'N0','N2','N4','N5') {
    & $c9aPython .\run_c9a_net.py --case port_outage --network $profile --seed 7 --out ".\C9A $profile paired"
    py -3.13 .\run_decentralized.py --case port_outage --network $profile --seed 7 --radio on --out ".\D $profile paired"
}
~~~

## Metrics

Các tệp kết quả ghi số gói phát, đến, bị bỏ hoặc hết hạn, gói vô hiệu hóa, gói còn chờ khi kết thúc, số byte JSON UTF-8, trung bình và P95 trễ. Số byte tính theo envelope mô phỏng, không đại diện overhead Wi-Fi. C ghi P95 tuổi của báo cáo tại lúc máy chủ lập bước. D ghi P95 tuổi beacon tại lúc giao. Phục hồi N5 được tính từ tick 50 đến lần thực thi lệnh mới đầu tiên ở C hoặc lần giao gói đầu tiên ở D. Hai mốc phục hồi này đo hai sự kiện khác nhau. Muốn so cùng một chỉ tiêu vận hành, dùng thời điểm bắt đầu phục vụ sạc hoặc lần EXIT đạt chuẩn đầu tiên sau gián đoạn từ trace.

Bốn cặp ở seed 7 là thử nghiệm tích hợp, với topology và giao thức phát lệnh đã khai báo. Kết luận trên nhiều bản đồ, nhiều tải và thiết kế mạng khác cần benchmark chính thức.

| Cùng ca port_outage, seed mạng 7 | C9A-net | D-rule |
|---|---|---|
| N0 · mạng lý tưởng | 4/4, hoàn thành tick 63 | 4/4, hoàn thành tick 66 |
| N2 · mất 30% | 2/4, dừng ở giới hạn 240 tick | 4/4, hoàn thành tick 66 |
| N4 · thêm 3 tick mỗi chiều hoặc liên kết | 0/4, dừng do cạn pin tick 100 | 4/4, hoàn thành tick 66 |
| N5 · ngắt tick 30–49 | 4/4, hoàn thành tick 83 | 4/4, hoàn thành tick 67 |

Không có vi phạm chuyển động ghi nhận trong bốn cặp. Ở N5, có đúng 20 tick không thực thi lô mới. Quan sát cuối của máy chủ giữ tại tick 29. Ví dụ, pin thực của vehicle_0 giảm từ 17,2 xuống 15,3 điểm trong các trạng thái cuối tick được ghi trong khoảng này. Báo cáo đầu tiên được chấp nhận trở lại ở tick 50.

D-rule cũng hoàn thành 4/4 trên ca này khi thử đủ N0–N8, bao gồm 68 tick ở N8. N6 được thử trong D-rule với vùng mô tả ở bảng trên. Trong C9A-net, báo cáo gộp của trạm không có tọa độ đầu cuối theo mô hình vùng. Gói N6 của C9A-net chưa nằm trong các ca đối chứng thực nghiệm.
