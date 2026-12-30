# Bước 8 · DAgger có kiểm tra trạng thái cho bài toán chọn trạm

**Quyết định sử dụng.** Giữ BC bước 7 ở checkpoints/bc làm mô hình học chính để đối chiếu. checkpoints/dagger là ứng viên thử nghiệm vòng 1, đạt 13/15 ca validation. D-rule đạt 14/15. Chưa đánh giá test, chưa triển khai MAPPO. Không có kết luận về robot thật.

## 1. Demo trên Windows

Giải nén đầy đủ ZIP. Mở PowerShell ở thư mục có demo8.py. Dùng Windows x64, Python 3.13. Đã chạy bằng CPU. Cần kết nối Internet nếu chưa có gói thư viện. Bản demo chỉ cần NumPy.

~~~powershell
py -3.13 -m venv .venv
$py = Join-Path $PWD '.venv\Scripts\python.exe'
& $py -m pip install numpy==2.4.0
& $py .\demo8.py --index 7 --save '.\replay DAgger.json.gz'
& $py .\demo7.py --index 7
& $py .\demo8.py --index 4
& $py .\rollout7.py --folder '.\checkpoints\dagger' --all
~~~

demo8 chạy từng robot bằng một tiến trình Python riêng. Mặc định dùng bản xuất NumPy, đã so logit với PyTorch ở 176 mẫu validation. demo7 vẫn dùng BC gốc. Tệp replay là JSON nén gzip, gồm quan sát, đề xuất, quyết định sau kiểm tra an toàn và trạng thái thật từng tick. Đây là demo dòng lệnh.

| Chỉ số demo | Ca | Kết quả |
|---|---|---|
| 7 | s6-f11-n10, seed 61611 | BC dừng vì cạn pin ở tick 86, 6/10 EXIT. DAgger 1 hoàn thành ở 119, 10/10 EXIT. vehicle_9 chưa được sạc ở BC, được sạc sau 24 tick ở DAgger. |
| 4 | s6-f08-n10, seed 61581 | BC và DAgger 1 cùng dừng vì cạn pin ở tick 77. |
| 2 | s6-f05-n14, seed 61552 | BC và DAgger 1 cùng dừng ở tick 66. |

Xem dagger8/win.json.gz, bc_loss.json.gz và loss.json.gz. Không lấy tick dừng sớm của ca thất bại để tính tiết kiệm thời gian.

## 2. Quy trình DAgger

Behavior Cloning (BC) học từ những gì giáo viên thấy khi chính giáo viên điều khiển. DAgger bổ sung những tình huống xuất hiện khi học trò tự điều khiển. Ở đây giáo viên chỉ được hỏi ngoại tuyến. Robot không được giáo viên sửa hành động giữa chừng. Đây là DAgger có chọn mẫu và có bộ lọc, không gán nhãn mọi tick.

1. collect8.py nạp BC seed 7 ở vòng 1 và nạp kết quả vòng 1 ở vòng 2. Mỗi vòng chạy 42 ca train gốc, mỗi ca một cấu hình N0, N5 hoặc N8 theo chỉ số và vòng. N0 là liên lạc bình thường, N5 ngắt từ tick 30 đến 49, N8 tắt liên lạc động. Việc luân phiên này không phải thử nghiệm so sánh mạng ghép cặp. Không dùng 9A trong quá trình robot tự chạy.
2. Lưu trạng thái toàn đội trước hành động cho giáo viên và quan sát cục bộ riêng cho học trò. Học trò chỉ nhận các trường trong bc_features.py, không nhận lịch sử của đội, ID, tick, loại lỗi, kết quả hay nhãn trạm của thầy. Gắn cờ khó chỉ phục vụ chọn mẫu. Lấy mẫu kiểu reservoir, tối đa ba cho từng loại khó trong một ca và bốn từ luồng ngẫu nhiên. Mẫu ngẫu nhiên có thể cũng là ca khó. Một số tick lấy mẫu bị loại nên tỷ lệ ngẫu nhiên cuối không cố định.
3. label8.py kiểm SHA-256 archive 9A, dựng lại bài toán phân công tức thời, chạy _dispatch_waiting_requests của chính C9A-ideal với Hungarian slots, Stabilize và kiểm tra khả năng phục vụ. Chỉ nhận quyết định được xác nhận hoặc từ chối tường minh mà robot được phép trì hoãn. Không dùng EECBS để tạo nhãn trạm. Không suy luận đường đi tương lai hay bảo đảm quyết định sẽ hoàn tất. Khi không có quyết định thì bỏ mẫu.
4. train8.py lấy dữ liệu cũ của bước 7 và gộp các nhãn từ vòng 1 đến vòng hiện tại. Loại trùng quan sát chính xác, ưu tiên dữ liệu đã có. Pool mới có 330 rồi 645 quan sát. Mỗi lần cập nhật lấy 192 mẫu cũ và 64 mẫu từ pool tích lũy. 75/25 là tỷ lệ trong batch, không phải tỷ lệ file. Mẫu có thể lặp qua các bước.
5. Tiếp tục từ trọng số trước đó, giữ chuẩn hóa BC và mạng 31 → 128 → 64 → 1. Mỗi vòng khởi tạo lại AdamW, lr 0,0003, 10 epoch × 5 lần cập nhật, seed 808 rồi 809. Không chọn giữa các epoch. Lưu một checkpoint cuối mỗi vòng. Đối chứng control1 và control2 cũng cập nhật 50 lần mỗi vòng, chỉ dùng dữ liệu cũ. Hai nhánh có cùng ngân sách, khác cách lấy mẫu. Các seed này là hai vòng nối tiếp, không phải hai lần huấn luyện độc lập.
6. evaluate8.py chấm D-rule, BC, hai ứng viên DAgger và hai đối chứng trên 15 ca validation N0 chung. Mỗi robot có bộ nhớ riêng và nhận LocalView qua JSON trong cùng tiến trình để đo. Giữ nguyên shield, recovery, đường đi, quy tắc sạc, giới hạn DEFER và ngưỡng đổi trạm của bước 7. Ưu tiên ít vi phạm, nhiều EXIT, ít chết, nhiều ca thành công, ít chưa phục vụ, max và P95 thấp, makespan, CPU và byte. Không dùng test để huấn luyện, chọn hay đánh giá.

## 3. Giới hạn của việc chuyển trạng thái

D-BC không cấp vé vào cổng và không sở hữu hàng chờ như 9A. Ý định P2P và điểm đứng chờ tự chọn không tạo quyền giữ chỗ. Không biến các ý định đó thành vé. Bộ chuyển giữ nguyên vị trí, pin, phiên đã kết thúc, trạng thái đã sạc, robot đã rời sân và chủ cổng. Robot đang sạc là đầu hàng duy nhất của cổng, có đích 20 hoặc 90, thời điểm bắt đầu và một phiên bản phân công mới hợp lệ. 9A tự kiểm tra quyền vào cổng. Không phục dựng phiên bản vé lịch sử chưa từng tồn tại.

Các robot đang xin sạc được xem là một đợt yêu cầu mới đến hạn ngay lúc chụp. Không gán lại quyền cho robot đang sạc. Từ chối tình huống có bãi đỗ hoặc vé không ánh xạ được, chuyển pha ngay tại cổng, pin đã đạt mục tiêu mà chưa rời cổng, chủ cổng sai, robot ngoài batch và hành động không hợp lệ. Dữ liệu không chứa quyền đặt chỗ vật lý của D-BC ngoài quyền đang sạc. Các ca kẹt EXIT chỉ lưu chẩn đoán vì robot đó đã hoàn thành sạc.

**Đây là tái phân công từ trạng thái vật lý có kiểm tra.** Không khôi phục một lịch sử 9A giả định với đầy đủ thứ tự yêu cầu trước đó, hàng đợi đã cam kết, bộ đếm thương lượng, tuyến EECBS và lịch xuất phát. Vì vậy chưa thay BC trong báo cáo chính. Đối chiếu ở audit8.py khớp 14/14 đợt phân công đầu tiên của các ca train 10 robot. Kiểm tra thêm hai trạng thái có sạc và lịch sử phiên, loại đúng 10 trường hợp cố ý làm hỏng vé, bãi đỗ, giai đoạn hoặc cổng. Chưa chứng minh tương đương mọi trạng thái giữa chừng. Xem dagger8/audit.json.

## 4. Phạm vi dữ liệu

| Thông tin | Vòng 1 | Vòng 2 |
|---|---:|---:|
| Trạng thái lấy mẫu gồm chẩn đoán | 698 | 695 |
| Nhãn hợp lệ trước gộp | 330 | 320 |
| Trong đó được chọn qua luồng ngẫu nhiên | 69 | 70 |
| Giáo viên chọn khác đề xuất học trò | 48 | 40 |
| Chờ từ 5 tick liên tục | 233 | 223 |
| Biên pin tốt nhất dưới 3 điểm % | 127 | 125 |
| Từ ba đề xuất cùng trạm | 271 | 253 |
| Đổi trạm ít nhất hai lần trong 12 lựa chọn gần nhất | 3 | 4 |
| Trong thời gian mất liên lạc | 117 | 126 |
| Quay lại sau sạc ngắn | 8 | 6 |
| Gần cổng có tín hiệu bận | 84 | 63 |
| Sự kiện đứng chờ cách EXIT tối đa 4 bước, chỉ chẩn đoán | 51 | 33 |

Các cờ có thể chồng lấp. Cờ đông dựa trên đề xuất cùng tick, kể cả robot đang phục vụ. Đây là tín hiệu phát hiện, chưa xác nhận mọi lần là kẹt thật. Hai vòng không sinh nhãn DEFER mới hợp lệ. Khả năng trì hoãn vẫn học từ 90 nhãn train cũ. Dữ liệu đổi trạm và quay lại còn rất ít. Không suy rộng tới mọi loại lỗi.

## 5. Kết quả có thể dùng trong báo cáo

| Phương pháp | Ca thành công | EXIT đủ pin | Cạn pin | Chờ max / P95 | Makespan ghép cặp |
|---|---:|---:|---:|---:|---:|
| D-rule | 14/15 | 119/126 | 1 | 87 / 55,8 | 87,7 |
| BC | 12/15 | 107/126 | 3 | 99 / 67 | 95,4 |
| DAgger 1 | 13/15 | 112/126 | 2 | 99 / 66,8 | 99,2 |
| DAgger 2 | 11/15 | 98/126 | 4 | 99 / 67,75 | 100,0 |
| Chỉ dữ liệu cũ 1 | 12/15 | 108/126 | 3 | 99 / 67 | 96,8 |
| Chỉ dữ liệu cũ 2 | 11/15 | 98/126 | 4 | 99 / 65,9 | 93,6 |

Không ghi nhận vi phạm chuyển động trong 90 lượt validation. Thời gian chờ gồm cả đi đường tới lần sạc đầu tiên, chỉ tính robot đã được phục vụ. P95 là phân vị 95%. Makespan ghép cặp chỉ tính trên 10 ca cả sáu phương pháp cùng thành công. Không trực tiếp so với bảng bước 7 tính trên 11 ca. Chi phí CPU và truyền tin thô có trong summary.json, chịu ảnh hưởng tải máy và ca dừng sớm.

Vòng 1 tăng một ca thành công so với cả BC và đối chứng cùng ngân sách, nhưng chờ tối đa không giảm và makespan ghép cặp tăng. Vòng 2 có loss validation thấp hơn vòng 1 mà vận hành kém hơn. Chưa đủ bằng chứng để kết luận DAgger vượt trội. Chỉ có ba họ bản đồ validation và một chuỗi huấn luyện. Chưa thử độ bền mạng trên validation trong bước này. Chưa đồng bộ release_ticks của nhóm 14 robot với giáo viên cho benchmark trực tiếp.

## 6. Tái lập

Xem README-BUOC-7.md cho nguồn dữ liệu gốc. Để chấm lại các trọng số có sẵn chỉ cần NumPy. Lệnh evaluate8 ghi lại các JSON kết quả, nên thực hiện trên bản sao nếu muốn giữ số CPU ban đầu.

~~~powershell
& $py .\evaluate8.py .\dagger8
Get-Content .\dagger8\summary.json
~~~

Muốn chạy lại toàn bộ, cần môi trường PyTorch cho học trò và Mesa, SciPy cho 9A. Đã thử trên Python 3.13.7 với torch 2.15.0+cu132 chạy CPU và môi trường 9A riêng. Dùng bản torch CPU phù hợp nếu kho không có đúng phiên bản. Không cần API key. Chạy tại thư mục gốc đã giải nén. Chọn thư mục kết quả mới.

~~~powershell
& $py -m pip install torch --index-url https://download.pytorch.org/whl/cpu
py -3.13 -m venv .teacher
$teacher = Join-Path $PWD '.teacher\Scripts\python.exe'
& $teacher -m pip install -r requirements-step1.txt
.\reproduce8.ps1 -Out 'Lan lap 8' -Python $py -Teacher $teacher
& $py -m unittest discover -s tests
~~~

Nếu PowerShell chặn chạy file .ps1, có thể chạy riêng từng lệnh sau trong cùng PowerShell.

~~~powershell
$parent = 'checkpoints/bc'
foreach ($i in 1,2) {
    & $py collect8.py $parent $i "Lap8/r$i"
    & $teacher label8.py "Lap8/r$i"
    & $py train8.py Lap8 $i
    & $py train8.py Lap8 $i --control
    $parent = "Lap8/r$i/model"
}
& $teacher audit8.py Lap8
& $py evaluate8.py Lap8
~~~

Thư mục tái lập có các bản giải nén 9A riêng để có thể kiểm tra. Kết quả mới không tự ghi đè checkpoints/dagger. Đọc r1/queries.json và r2/queries.json để kiểm lý do loại, snapshots.gz và labels.gz là JSON Lines nén. Các tệp chứa trạng thái toàn đội chỉ dành cho kiểm toán ngoại tuyến. Mỗi model có best_model.pt, weights.npz, schema, chuẩn hóa, config và training_history.csv. Bản trọng số có sẵn chỉ cần NumPy để suy luận.
