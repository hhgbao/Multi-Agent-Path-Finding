# Bước 3 · Robot tự chọn trạm, sạc và ra EXIT

Bản Windows này nối chính sách dùng luật `charging_rule` vào LocalView, Action và Message của Bước 2. Mỗi robot chạy trong tiến trình riêng. Nó chọn trạm, lập đường và quyết định sạc từ phần quan sát được. Mô phỏng kiểm tra luật vật lý và lưu trace. Nhánh phi tập trung chạy bằng Python 3.13 và thư viện chuẩn, trên CPU.

Gói cũng có thử nghiệm C9A-net và mô hình mạng N0–N8 dùng chung cho hai nhánh. ZIP Centralized 9A gốc và cấu hình đối chứng nằm trong gói. Cách đóng gói lệnh và giới hạn của C9A-net được mô tả trong [NETWORK.md](NETWORK.md).

## Chạy bằng PowerShell

Giải nén ZIP tới một thư mục mới. Đổi đường dẫn cho khớp máy của bạn. Mỗi lần chạy yêu cầu tên thư mục kết quả mới.

~~~powershell
Set-Location -LiteralPath 'C:\Users\Admin\Downloads\C9A Step 3'

py -3.13 .\run_decentralized.py --case tight_queue --radio both --out '.\Demo tranh cong'
py -3.13 .\inspect_robot.py '.\Demo tranh cong\tight_queue-on.json.gz' --robot vehicle_1
py -3.13 .\inspect_robot.py '.\Demo tranh cong\tight_queue-on.json.gz' --robot vehicle_0 --tick 3

py -3.13 .\run_decentralized.py --all --radio both --out '.\Kiem thu D-rule'
py -3.13 -m unittest discover -s tests -v

py -3.13 .\run_decentralized.py --case port_outage --network N5 --seed 7 --radio on --out '.\D gian doan'
~~~

`--case` nhận `solo`, `two_ports`, `one_port`, `tight_queue`, `wall_detour`, `narrow`, `port_outage` hoặc `eight_robots`. `--radio off` tắt P2P và vẫn giữ beacon. Trong chế độ mạng có seed, `--network N8` tắt kênh trao đổi dữ liệu, bao gồm beacon. Robot vẫn có cảm biến cục bộ và cảm biến tiếp xúc khi đứng trên cổng sạc.

## Một robot làm gì?

1. Khi pin dưới 30%, robot dùng BFS trên bản đồ tĩnh để tính số bước đến từng trạm. Nó đọc tình trạng cổng trong beacon và ý định đang còn hạn của robot gần đó. Giá trị `wait_ticks` gồm 12 tick nếu cổng đang bận, 10 tick cho mỗi cam kết ước tính tới trước và một phần dự phòng nếu dữ liệu cũ hoặc chưa biết.
2. Robot tính `margin = pin − 0,5 × số bước − 0,1 × tick chờ dự báo − 2`. Điểm cần tối thiểu hóa là số bước cộng chờ dự báo và phần phạt khi margin âm. Một dự báo chờ bi quan làm trạm kém hấp dẫn. Trạm đóng hoặc không đủ pin tới theo đường tĩnh bị loại. Robot giữ mục tiêu ít nhất 3 tick khi trạm vẫn khả thi và chỉ đổi nếu điểm giảm đủ 4, trừ trường hợp phải chọn lại vì trạm cũ bị loại. Robot còn ít dư địa năng lượng cũng tránh tự đổi sang trạm xa hơn.
3. Robot phát mã trạm, ETA và số tick còn có thể đứng chờ sau khi trừ năng lượng tới trạm và dự phòng. Đây là ước lượng do robot chủ động chia sẻ. Nó gia hạn sau mỗi 2 tick, gửi tin hủy khi cập bến hoặc bỏ mục tiêu và chuyển sang cam kết mới khi đổi trạm.
4. Robot đi theo BFS có tránh các robot trong tầm nhìn. Nó chỉ đi vào ô còn trống ở đầu tick. Khi nhiều ô xuất phát có thể đi vào cùng một đích, pha `(x + 2*y) mod 5` cho mỗi ô kề một lượt khác nhau. Nếu quan sát được hết các ô kề đích và thấy mình là ứng viên duy nhất, robot đi luôn. Hai robot không thể đổi cạnh vì cả hai ô đích đều đang có người ở đầu tick. Quy tắc này dùng tọa độ và nhịp chung trong mô phỏng. Nó có thể làm robot chờ ở hành lang khó thoát hoặc ở cổng chật.
5. Khi tới cổng dưới 20%, robot có thể sạc lên 20% trước. Nếu tin còn hạn cho thấy một robot sắp tới không thể chờ an toàn đến hết phiên, và có ô đệm rảnh cùng biên pin cho cả hai lượt đi, robot nhường cổng. Sau khi đỗ tạm, nó tự xin lại. Khi không có lý do nhường, robot tiếp tục sạc đến 90%. Robot kết thúc phiên cuối, tránh các thân xe còn trong lối và đi tới EXIT. Chuẩn hoàn thành là còn ít nhất 50% pin tại EXIT.

Luật di chuyển nằm ở `local_sim/navigation.py`. Luật chọn trạm, quảng bá cam kết, sạc và nhường nằm ở `local_sim/charging_rule.py`. `runtime.py` chuyển quyết định sang lệnh World. World ghi lỗi nếu các đề xuất không tương thích, không tự sửa đường hoặc chọn người thắng cho D-rule.

## Đọc kết quả phát triển

| Ca | Số robot | Makespan P2P bật / tắt | Chờ lâu nhất đến lần sạc đầu, bật / tắt |
|---|---:|---:|---:|
| solo | 1 | 24 / 24 | 3 / 3 |
| two_ports | 4 | 50 / 52 | 25 / 27 |
| one_port | 3 | 64 / 64 | 41 / 41 |
| tight_queue | 3 | 70 / 65 | 47 / 42 |
| wall_detour | 4 | 56 / 54 | 32 / 30 |
| narrow | 6 | 76 / 70 | 45 / 42 |
| port_outage | 4 | 66 / 66 | 41 / 41 |
| eight_robots | 8 | 92 / 116 | 62 / 88 |

Tất cả 16 lượt trong bảng hoàn thành, tổng 66/66 lượt robot ra EXIT đạt chuẩn. Không ghi nhận va chạm thực thi hoặc cạn pin trong bộ ca này. Đây là ca phát triển. Một kiểm thử đối chứng cố ý đặt robot không có đường tới trạm để xác nhận hệ ghi đúng thất bại.

- Ở `two_ports`, tại tick quan sát 3, vehicle_3 nhận ý định của hai robot đi trước tới trạm 0 và một robot tới trạm 1. Khi cộng chờ, điểm hai trạm là 35 và 27. Robot đổi sang trạm 1. Khi tắt P2P, nó giữ trạm 0 tại tick đó và chọn lại ở tick 22.
- Ở `wall_detour`, vehicle_0 có cùng khoảng cách Manhattan tới hai trạm, nhưng BFS cho 10 và 4 bước. Robot chọn trạm 1 lúc xuất phát.
- Ở `tight_queue`, vehicle_1 báo còn khoảng 7 tick có thể chờ với biên dự phòng. Vehicle_0 đã đạt 20% nên nhường tại tick quan sát 3. Vehicle_1 bắt đầu sạc ở tick 9 khi bật P2P và tick 21 khi tắt. Makespan của đội tăng từ 65 lên 70 tick vì có thêm một phiên nhường và quay lại. P2P giúp đúng robot cần ưu tiên trong ca này và đồng thời làm cả đội kết thúc muộn hơn.
- Lượt phát triển trước khi siết quy tắc đã dừng ở tick 82 trên `eight_robots` khi bật radio. Vehicle_0 đổi trạm nhiều lần rồi cạn pin. Lượt đã sửa nhận diện rủi ro đi vòng khi pin thấp và dùng ngân sách chờ để quyết định nhường. Trace trước sửa được giữ trong `evidence-step3/early-eight-robots-on.json.gz`.

`inspect_robot.py` phân biệt tick đầu vào và tick sau khi cập nhật. Ví dụ, lệnh `DOCK_SHORT` đề xuất ở tick quan sát 8 sẽ được ghi là bắt đầu sạc ở tick 9. `results.json` có thời điểm sạc, EXIT, pin và điểm đánh giá từng trạm. Tệp `.json.gz` ghi LocalView và lệnh theo từng tick để tái kiểm tra.

Các kết quả hiện tại chưa đo tránh va chạm trên robot thật hoặc bảo đảm mọi đội sẽ thoát kẹt. Việc tránh va chạm đã kiểm tra được dưới giả định cảm biến ô lưới, đồng bộ tick và toàn bộ robot tuân theo luật. Kịch bản 16 lượt dùng robot tự quyết định bằng luật. Phần học mô hình vẫn thuộc các bước sau.
