# Bước 5 · Safety Shield, thoát kẹt và cổng G1

Bộ chắn nằm trên đường đi từ đề xuất của robot tới World. Mỗi bộ chắn chỉ nhận LocalView của robot đó. Bản 9A gốc, phương pháp học chọn trạm dự kiến và các bằng chứng từ Bước 1–4 nằm trong cùng gói.

## Chạy trên Windows

Giải nén ZIP vào thư mục mới và mở PowerShell tại nơi có `run_safety_gate.py`. Dùng Python 3.13. Mô phỏng G1 chạy bằng thư viện chuẩn trên CPU.

~~~powershell
Set-Location -LiteralPath 'C:\Users\Admin\Downloads\C9A Step 5'

py -3.13 .\run_safety_gate.py --out '.\Ket qua G1'
Get-Content -LiteralPath '.\Ket qua G1\g1.json' -Encoding UTF8
Invoke-Item -LiteralPath '.\Ket qua G1\index.html'

py -3.13 -m unittest discover -s tests -v
~~~

Dùng tên thư mục đầu ra mới khi chạy lại. Có thể mở thẳng `evidence-step5\index.html` để xem replay đã kiểm tra. Chọn robot và kéo tới tick quan sát tương ứng. Bảng chi tiết phân biệt đề xuất của chính sách, hành động đã thực thi, lý do chắn và trạng thái phục hồi. Tệp JSON nén lưu cả kiểm tra ban đầu và kiểm tra cuối.

## Quyền đi được quyết định ở đâu?

~~~text
Tiến trình robot → đề xuất Action
    → bộ chắn cục bộ kiểm tra đề xuất
    → bộ phục hồi cục bộ cân nhắc đổi bước hoặc gửi yêu cầu nhường
    → bộ chắn kiểm tra lại hành động cuối
    → World cập nhật vật lý và ghi vi phạm nếu có
~~~

`runtime.py` giữ một bộ phục hồi riêng theo robot. Lời gọi `guard(view, decision)` trong `safety_shield.py` chỉ nhận một LocalView và một quyết định. Lời gọi này không nhận danh sách quyết định của đội. World không chọn người thắng khi đề xuất xung đột. Bộ kiểm tra vật lý World xác nhận một lượt đi đúng sau khi các quyết định cục bộ đã được chốt.

| Rủi ro | Cách bộ chắn xử lý |
|---|---|
| Va cùng ô | Ô phải trống đầu tick. Các ô xuất phát có thể vào cùng một đích được gán pha khác nhau theo `(x + 2*y) mod 5`. |
| Đổi cạnh | Hai đầu cạnh đều đang có thân xe đầu tick nên không robot nào được đi vào ô của robot kia. |
| Tranh cổng | Ô cổng dùng cùng luật cấp lượt. Lệnh sạc còn cần robot đang đứng đúng ô, cổng mở khi bắt đầu, và đúng pha. |
| Tranh ô đệm | Dùng cùng kiểm tra chiếm ô. Phân loại ô đệm để đọc lý do bị chặn. Một robot đi vào ô trống trong tick hợp lệ sẽ tạo thân xe cản ở tick tiếp theo. |
| Tranh EXIT | EXIT là một ô thật trong tick vào cửa. Robot chưa hoàn thành sạc không được dùng EXIT. |
| Tường, ngoài biên và pin thiếu | Lệnh đi bị đổi thành WAIT. Pin chờ vẫn tiếp tục giảm. |
| Tin nhắn mất hoặc trễ | Tin nhường đường không cấp quyền vào ô. Khi không thể nhìn ô kề, robot đứng yên. |

Nếu robot nhìn hết các ô xuất phát có thể tranh cùng đích và chỉ có mình là ứng viên, nó được đi sớm hơn pha. Điều này cần cảm biến ít nhất hai ô trong mô hình lưới. Với bán kính một ô, robot chỉ được dùng pha chính. Mọi robot phải dùng cùng quy ước tọa độ và tick.

## Phục hồi dùng dữ liệu nào?

- **Sáu tick không giảm khoảng cách tốt nhất tới mục tiêu** là dấu hiệu cần kiểm tra. Robot thử lập lại BFS tới đích từ các ô hiện còn trống. Trường hợp kẹt chưa xử lý được có thể bật cờ yêu cầu đánh giá lại trạm ở tick kế tiếp. D-rule vẫn kiểm tra pin và lợi ích khi đổi.
- **Yêu cầu nhường** gồm ô đang bị chặn và số tick chờ còn chịu được. Robot chỉ cân nhắc nhường khi người gửi còn nhìn thấy, ở sát mình và yêu cầu còn mới. Nó chọn một ô lùi nếu có đủ pin. Khi radio tắt, luật từ ID và vị trí có thể chọn robot lùi trong ca đối đầu, còn quyền chiếm ô vẫn do pha quyết định.
- **Lặp qua lại** được phát hiện từ sáu vị trí gần nhất theo mẫu A–B–A–B–A–B. Robot thử một ô tránh. Nếu không có bước đạt kiểm tra, robot chờ.
- **Chờ quá lâu** ở nhánh phục hồi được gắn cờ `starvation_risk` sau 24 tick không tiến triển khi vẫn có dấu hiệu bị chặn. Đây là cảnh báo cục bộ để đọc trace. Cảnh báo không khẳng định một deadlock toàn cục.
- **Khẩn cấp pin** dừng chuyển động không đủ năng lượng. Nếu không tới được trạm, môi trường vẫn tính hao pin chờ và có thể kết thúc với `battery_failure`. Thất bại này được ghi riêng khỏi vi phạm an toàn.

## Kết quả G1

| Hạng mục | Đã chạy |
|---|---:|
| Ca sạc và ra EXIT | 7/7, 27/27 robot đạt chuẩn |
| Ca tiêm hành động sai hoặc thử phục hồi | 14/14 |
| Vi phạm đã thực thi | 0 |
| Quyết định bị bộ chắn can thiệp ở ca tiêm lỗi | 14 |
| Kiểm thử đơn vị và tích hợp | 47 |

Ví dụ để đọc replay.

- `edge_swap` có hai đề xuất đổi chỗ. Cả hai được đổi thành WAIT trước khi World cập nhật.
- `head_on_no_radio` có một robot bắt đầu ở pha ra EXIT và một robot cần sạc. Tại tick quan sát 6, robot cần sạc lùi khỏi chỗ đối đầu. Hai robot hoàn thành ở tick 14 và 44.
- `urgent_yield` có một robot 6% pin đối đầu với robot đã sạc. Nó phát yêu cầu ở tick 6. Robot kia nhận và nhường ở tick 7. Đội hoàn tất trong 40 tick.
- `livelock` dùng chính sách thử cố tình đi qua lại. Cơ chế phục hồi phát hiện mẫu và đưa robot ra khỏi dải lặp ở tick 5.
- `starvation_blocked_exit` giữ cửa EXIT bị chiếm vĩnh viễn. Lượt dừng ở 240 tick với cảnh báo chờ kéo dài và không ghi vi phạm. `energy_emergency` dừng vì cạn pin ở tick 5. Hai ca này đạt mục tiêu kiểm tra cách ghi nhận lỗi, với kết cục vận hành được giữ nguyên là thất bại.

Cơ chế tránh va chạm được đánh giá trong mô phỏng đồng bộ, cảm biến ô lưới đầy đủ theo bán kính và robot tuân theo bộ chắn. Chờ pha và cấm đi vào ô đang có người có thể tăng thời gian chờ hoặc làm kẹt trong bố cục không có ô tránh. Chu kỳ xung đột và đói dài trong mọi cấu hình vẫn là vấn đề thực nghiệm. Kết quả G1 xác nhận đủ điều kiện để bắt đầu sinh dữ liệu học trong phạm vi các ca đã kiểm tra.

`d-rule.lock.json` khóa bản D-rule có Safety Shield và phục hồi. `d-rule-step4.lock.json` giữ thông tin phiên bản Bước 4 để đối chiếu lịch sử. Khi so D-rule với D-learn, dùng cùng lớp chắn và cùng bộ phục hồi để sự thay đổi tập trung ở phần học chọn trạm.
