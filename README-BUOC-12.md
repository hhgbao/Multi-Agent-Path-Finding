# Bước 12 · Đối chứng tập trung chịu suy giảm liên lạc

**Mở đầu** [Đọc kết quả và cách dùng trong report](s12/results.md) · [Kiểm tra tính công bằng](s12/audit/scientific_audit.md) · [Bảng số liệu](study12/report/) · [Danh mục replay](study12/audit/replay_index.csv)

Bản này có 384 lượt phát triển chính và 8 lượt khảo sát độ dài kế hoạch. 24 lượt pilot đã nằm trong 384 lượt chính. Sáu phương pháp chạy trên cùng các ca 16/32 robot, 4/8 cổng, pin danh định/thấp và mạng N0/N2/N4/N5. Các ca 32 robot lấy 32 mục đầu từ đội 50 robot của Bước 9. Hai họ bản đồ đều thuộc dữ liệu phát triển. Các manifest, checkpoint, mã cũ và bằng chứng Bước 10–11 giữ nguyên từng byte.

## Mở ZIP và kiểm tra kết quả

Giải nén toàn bộ ZIP vào một thư mục mới, chẳng hạn `C:\AI\Buoc 12`. Mở PowerShell tại thư mục có `README-BUOC-12.md` và `s12`. Python 3.13 x64 là phiên bản đã kiểm tra. Lệnh kiểm chứng bằng chứng chỉ dùng thư viện chuẩn Python.

```powershell
py -3.13 -B -X utf8 -m s12.check
```

Lệnh này so mã băm 1.923 tệp từ Bước 11, kiểm tra phân tập bằng metadata, tạo lại bảng từ 392 kết quả gốc, phát lại 37 trace theo hàm vật lý và so sáu ca với Bước 11. Kiểm tra bảng `study12/report/coverage.json` để thấy 384 lượt chính, 8 lượt bổ sung và danh sách thiếu. Mã băm mọi tệp phát hành nằm trong `SHA256SUMS-BUOC-12.txt`. Chạy kiểm tra gói ngay sau khi giải nén nếu muốn đối chiếu đúng byte lúc đóng ZIP.

```powershell
py -3.13 -B -X utf8 -m s12.package --verify
```

## Chạy lại mô phỏng với EECBS

Cài Python 3.13 x64 trên Windows. Cần mạng lúc cài dependency lần đầu. Solver EECBS Windows được trích từ archive 9A đã đóng gói. Không cần GPU hoặc PyTorch. D-learn chạy trọng số NumPy CPU trong `checkpoints/dagger`. Ổ đĩa cần chỗ cho bản tạm của solver và replay.

```powershell
py -3.13 -m venv .venv
$step12Python = Join-Path $PWD '.venv\Scripts\python.exe'
& $step12Python -m pip install -r .\requirements-step9.txt
& $step12Python -B -m unittest s12.test_protocol tests.test_safety_step5 tests.test_local_step2 tests.test_network_step3 tests.test_world tests.test_benchmark9 step11.test_dev11
& $step12Python -B -X utf8 -m s12.runner --phase pilot --workers 4 --out '.\Chay lai Buoc 12'
& $step12Python -B -X utf8 -m s12.analyze --out '.\Chay lai Buoc 12'
```

Bảng pilot có 24 lượt, 6 phương pháp × 4 kịch bản mạng. Tất cả dùng fixture `p9-0-n16-m4-nominal` và seed mạng 91700. Đầu ra có `rows`, các replay nén và bảng CSV. Lần chạy từ máy khác có thể khác thời gian thực vì giới hạn tìm kiếm EECBS tính theo giây. So kết quả và dùng log để giải thích khi gặp timeout.

### Chạy đủ ma trận và độ dài kế hoạch

```powershell
& $step12Python -B -X utf8 -m s12.runner --phase full --workers 6 --out '.\Chay lai Buoc 12'
& $step12Python -B -X utf8 -m s12.runner --phase extra --workers 4 --out '.\Chay lai Buoc 12'
& $step12Python -B -X utf8 -m s12.analyze --out '.\Chay lai Buoc 12' --complete
```

`full` có 384 lượt bao gồm pilot. `extra` có 8 lượt H4 cho hai fixture danh định. Lệnh tiếp tục các job còn thiếu nếu giữ đúng mã và thư mục. Chạy các lệnh nối tiếp. Chọn `--workers 1` hoặc `2` nếu máy yếu. Bản kiểm chứng đã chạy pilot trong khoảng 72 giây với 6 tiến trình và 368 lượt còn lại trong khoảng 7 phút với 8 tiến trình trên máy này. Các mốc thời gian chỉ để dự trù. Log lỗi nằm trong `errors`. Phiên chạy mới cùng thư mục bỏ qua các job đã có kết quả và giữ log lỗi cũ làm dấu vết.

### Chạy riêng các replay để demo

```powershell
& $step12Python -B -X utf8 -m s12.runner --phase subset --workers 3 --jobs 6 7 8 9 12 13 14 15 38 230 231 --out '.\Replay Buoc 12'
```

- Job 6–9 cùng N2 và cùng fixture. So số lần tìm đường thành công, bước áp dụng, EXIT đủ pin.
- Job 12–15 cùng N4 và cùng fixture. So một hành động mỗi lô với kế hoạch 8 bước.
- Job 38 bị chặn di chuyển khi robot còn 0,31% pin. Job 230–231 bị chặn rời cổng khi robot còn 19,98% so với yêu cầu 20%.
- File `study12/audit/milestones.csv` thuận tiện khi kéo nhanh theo tick. Dùng các replay `json.gz` để kiểm tra từng lệnh, trạng thái robot, epoch, gói tin và quyết định hủy.

### Vẽ lại biểu đồ từ bảng phát hành

```powershell
& $step12Python -m pip install Pillow==13.0.0
& $step12Python -B -X utf8 -m s12.plot
```

Thư mục `study12/report/figures` có bốn hình PNG và SVG. `ablation.csv` là bảng tổng theo mạng. `paired.csv` có bốn nhóm thành bại. `pairs.csv` có ID hai job và cùng hash fixture để truy ngược từng con số. `load.csv`, `energy.csv`, `family.csv` và `cells.csv` phân tích biến tải. `design.json` lưu nguồn của từng kết quả, tham số, seed và SHA của mã cùng checkpoint.

## Quy ước khi đọc các chỉ số

| Trường | Cách đọc |
|---|---|
| QTSR | Thành công toàn đội với tất cả robot đến EXIT ở mức pin tối thiểu 50%, không vi phạm hay cạn pin, trong 240 tick. |
| `applied` và `active` | Lệnh đội tập trung đã áp và lệnh có di chuyển hoặc dịch vụ. Với D, mỗi frame là một tick có quyết định, kể cả đứng chờ. Dùng `active` để xem tick có thao tác và kiểm tra quy ước trước khi so. |
| `solver_calls`, `solved`, `plan_calls` | Lần gọi solver, lần giải thành công và lần tạo kế hoạch. Các biến thể đệm có thể gọi solver nhiều lần trong một kế hoạch. |
| `auto_services` | Hành động sạc ở khoảng giữa các kế hoạch khi robot đã có quyền sạc. Cột `active` riêng cho khung lệnh được áp, nên không bao gồm hành động này. |
| `stale`, `p95_age` | Số báo cáo không dùng được bao gồm khác epoch, cũ hoặc hết hạn. P95 age đo tuổi ở thời điểm lập kế hoạch cho C và tuổi trạng thái beacon được chính sách thấy cho D. |
| `recovery_active` | Tick có bước hoạt động đầu tiên từ khi kết thúc blackout ở tick mạng 50. Có thể dùng kế hoạch đã lưu hoặc quyết định cục bộ. |
| Wait và makespan | P95/chờ lâu nhất chỉ lấy robot đã dock và cần đọc cùng unserved. Δ makespan là phải trừ trái, tính trên cặp cả hai đủ chuẩn. |
| CPU và byte | CPU của bộ lập kế hoạch và solver tập trung chưa đo đồng nhất, để trống. Byte của mô phỏng gồm payload và metadata, bao gồm gói báo cáo mang ACK ở bản mới. |
| `veto_*` | Một lệnh bị từ chối và ca dừng an toàn. QTSR tính ca đó là thất bại, dù robot chưa cạn pin. |

Theo dõi kết quả thật trong `study12/report/runs.csv` và replay. Thay các biến thí nghiệm tại `s12/design.py` hoặc thời hạn tại `s12/protocol.py` khi thiết kế nghiên cứu mới. Dùng thư mục đầu ra mới để ghi manifest của cấu hình mới.
