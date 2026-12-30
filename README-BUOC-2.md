# Bước 2 · LocalView, Action và Message

Bản này kế thừa ZIP **Bước 1 · C9A Shared Simulation**. ZIP gốc của Centralized 9A vẫn nằm trong gói. `shared_sim/world.py`, các hàm vật lý và cấu hình 9A giữ đúng nội dung trong ZIP Bước 1. Hồ sơ parity 53 ca của Bước 1 nằm trong thư mục `evidence`. Kết quả kiểm thử giao diện cục bộ của Bước 2 nằm trong `evidence-step2`.

## Chạy trên Windows

Giải nén và mở PowerShell ở thư mục có `demo_local.py`. Thay đường dẫn dưới đây bằng đường dẫn đã giải nén trên máy bạn. Demo và bộ 20 test chạy bằng Python 3.13 64-bit, chỉ dùng thư viện chuẩn.

~~~powershell
$step2Root = 'C:\Users\Admin\Downloads\C9A Step 2'
Set-Location -LiteralPath $step2Root

py -3.13 .\demo_local.py --out '.\Demo radio on'
py -3.13 .\demo_local.py --no-messages --out '.\Demo radio off'
py -3.13 -m unittest discover -s tests -v

Get-Content -LiteralPath '.\Demo radio on\summary.json' -Encoding UTF8
Get-Content -LiteralPath '.\Demo radio off\summary.json' -Encoding UTF8
~~~

Mỗi lượt cần một thư mục đầu ra mới. Ví dụ, đổi `Demo radio on` thành `Demo radio on lan 2` khi chạy lại. `--no-messages` tắt giao tiếp ngang hàng. Quan sát bằng cảm biến và beacon vẫn hoạt động.

Muốn chạy 9A và phép đối chiếu vật lý trên cùng gói, làm theo `README-BUOC-1.md`. Lệnh dưới đây chạy lại 4 ca kiểm tra nhanh nếu đã cài Mesa, NumPy và SciPy.

~~~powershell
py -3.13 -m venv .venv
$step2Python = Join-Path $PWD '.venv\Scripts\python.exe'
& $step2Python -m pip install -r .\requirements-step1.txt
& $step2Python .\run_parity.py --smoke --out '.\Parity 9A Step 2'
~~~

## Quyền thông tin của một robot

| Nguồn | Dữ liệu được gửi cho tiến trình robot |
|---|---|
| Bản đồ tĩnh biết trước | Tường, vị trí cổng sạc, EXIT và hằng số vật lý |
| Bản thân | ID, ô hiện tại, pin, pha vật lý và cờ đã hoàn thành sạc |
| Cảm biến robot lân cận | ID và vị trí trong ô vuông 11 × 11, tức mỗi trục cách tối đa 5 ô. Robot hoàn tất không còn trong vùng quan sát |
| Beacon trạm | Mở hoặc đóng, cổng có robot chiếm hay không và tick quan sát. Chỉ cập nhật trong khoảng cách Manhattan tối đa 8. Bản tin cũ được giữ tối đa đến trước khi tuổi tin bằng 6 tick |
| Tin ngang hàng | Ý định tới trạm, ETA hoặc lệnh hủy. Chỉ giao tới tối đa 8 hàng xóm trong bán kính Manhattan 8 tại lúc gửi. Inbox giữ tối đa 8 ý định còn hạn |

Khoảng cách Manhattan là tổng số ô chênh lệch theo hai trục. Bản đồ tĩnh chỉ chứa tường, ô đi được và tọa độ hạ tầng. Mỗi robot có cache beacon và hộp thư riêng. Một trạm chưa từng nhận dữ liệu hoặc đã hết hạn hiển thị `online=null` và `occupied=null`. Nếu cổng được nhìn thấy và trống, giá trị là `occupied=false`. Mô hình cảm biến hiện dùng khoảng cách lưới, chưa xét tường che sóng hay tầm nhìn vật lý. Pin của các robot lân cận, hàng đợi thật, số robot toàn đội, quyền giữ ô đệm và kế hoạch đường đi của các robot khác không nằm trong LocalView.

## Hành động và tin nhắn đi qua mô phỏng như thế nào?

1. Adapter giao gói đến hạn và chụp LocalView từ trạng thái trước chuyển động. Nếu kịch bản đóng hoặc mở trạm ở tick này, trạng thái mới được đưa vào beacon và vào World trong cùng lần cập nhật.
2. Từng tiến trình nhận đúng một dòng JSON cho LocalView của nó. Tiến trình robot trả về hành động, tối đa một đề xuất tin và một lý do dùng để đọc trace.
3. Adapter chuyển `WAIT` hoặc bốn hướng đi thành lệnh cho World. Hành động sạc có loại và mã trạm. Chỉ robot đứng đúng ô mới được chuyển lệnh gắn cổng, sạc hoặc nhả. World kiểm điều kiện cổng, xung đột ô và đổi cạnh. Khi hai đề xuất xung đột, World báo lỗi theo hợp đồng Bước 1, không phân công đường đi cho robot.
4. Adapter lấy danh tính người gửi từ tiến trình được gán, thêm số thứ tự, tick gửi và hạn dùng. Chính sách không điều khiển trường người gửi. Tin gửi lúc t đến sớm nhất t+1. Hộp thư bỏ bản trùng, bản cũ, bản sai người nhận và bản hết hạn. Tin `CANCEL` xóa ý định đã lưu của chính nguồn gửi.

`local_sim/contracts.py` định nghĩa các cấu trúc chính. `sensing.py` trích xuất phần quan sát được. `wire.py` mã hóa và tái tạo các giá trị bất biến. `runtime.py` là adapter gọi World và tiến trình robot. `worker.py` chỉ đọc LocalView từ stdin và ghi quyết định ra stdout. Trace kiểm thử có cả trạng thái đầy đủ để người chạy đối chiếu, nhưng chỉ chuỗi `wire[robot_id]` được gửi vào stdin của robot tương ứng.

## Kết quả nhìn thấy trong demo

Robot được theo dõi là `vehicle_0`. Ở tick quan sát 0, nó thấy `vehicle_1` và ô kế tiếp còn trống. Nó đi từ (2,4) đến (3,4), pin từ 24% xuống 23,5%. Khi bật P2P, inbox của nó từ tick 0 đến 4 có lần lượt **0, 1, 1, 0, 0** bản tin còn hiệu lực. Tin đến tick 1. Tin hủy phát ở tick 2 được xử lý ở tick 3. Khi tắt P2P, cả năm tick đều có inbox rỗng.

| Phép thử | Kết quả |
|---|---|
| Thay đổi robot ở xa, pin, số robot, trạng thái cổng và ô đệm ngoài tầm | Chuỗi JSON LocalView giống hệt qua 5 tick, kể cả khi đổi số robot từ 3 lên 4 |
| So sánh quyết định trong hai thế giới trên | Hành động, đề xuất gửi tin và lý do giống nhau |
| Dời robot lân cận vào đúng ô kế tiếp | Quyết định ở tick 0 đổi từ `EAST` sang `WAIT` |
| Thay pin của robot lân cận nhưng giữ vị trí | LocalView không đổi |
| Kiểm tra bộ hành động sạc | Robot gắn vào cổng ở 18%, nạp tới 20%, rồi nhả cổng trong lượt kế tiếp |
| Kiểm thử đơn vị và tích hợp | 20/20, gồm 12 kiểm thử Bước 2 và 8 kiểm thử World kế thừa |

**Đọc bằng chứng.** Mỗi demo ghi `base.json`, `hidden.json`, `visible.json` và `summary.json`. Tại cùng tick, so `wire.vehicle_0` giữa hai file `base.json` và `hidden.json`. Phần `state` ghi toàn bộ thế giới để xác nhận rằng hai kịch bản thực sự khác nhau. Phần `applied` và `state` thể hiện lệnh đã vào World và trạng thái sau đúng một lần cập nhật.

Phạm vi xác nhận là các chính sách được chạy qua giao diện Bước 2 trong mô phỏng. Tiến trình riêng bảo vệ ranh giới API và bộ nhớ của mô phỏng. Mã Python của chính sách vẫn có quyền hệ điều hành của người chạy. Gói này dùng chính sách minh họa, với kênh P2P lý tưởng trễ một tick và tùy chọn tắt. Chính sách tự chọn trạm, phối hợp xung đột và hoàn thành chu kỳ sạc–EXIT trên nhiều robot sẽ dùng giao diện này ở Bước 3.
