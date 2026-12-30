# Kiểm tra chéo report Multi-Agent Robot Charging

**Người nhận làm ba việc.** Đối chiếu report với CSV. Chạy lại một nhóm ca trên máy mình. Ghi sai lệch theo ID lượt chạy và nguồn bằng chứng.

## 1. Gói này có gì?

| Tệp | Dùng để làm gì |
|---|---|
| C9A-Step13-IROS-Report.pdf | Bản đọc 6 trang. Đánh dấu trực tiếp câu, bảng và hình cần kiểm tra. |
| C9A-Step13-IROS-LaTeX.zip | Mã LaTeX, hình, bibliography, numbers.tex và audit.py sinh bảng từ kết quả. Upload ZIP này lên Overleaf nếu cần sửa hoặc biên dịch. |
| C9A-Step12-Ablation-Windows.zip | Source, cấu hình đã khóa, checkpoint, dữ liệu, CSV và replay của Bước 10–12. Bước 10 là benchmark xác nhận. Bước 11 giải thích cơ chế từ các replay. Bước 12 là ablation phát triển. |
| SHA256SUMS.txt và kiem_tra.py | Kiểm tra đúng ba tệp trên, giải nén vào thư mục mới, chạy audit và đối chiếu kết quả chạy lại. |
| DOI-CHIEU.csv | Chỉ mục đi từ bảng hoặc kết luận trong PDF đến CSV, bộ lọc và giá trị kỳ vọng. |
| PHIEU-NGHIEM-THU.csv | Mẫu ghi tình trạng và bằng chứng để trả lại nhóm. |

Chỉ cần gửi cả thư mục hoặc ZIP bàn giao. Trên Windows, giải nén ở đường dẫn ngắn như C:\MR để chừa chỗ cho các thư mục lồng của EECBS. Gói Bước 12 đã chứa bằng chứng cần thiết của Bước 10–11. Nếu dùng Drive, cấp quyền xem và tải cho đúng thành viên. Họ tải cả gói về máy và giải nén trước khi chạy PowerShell.

## 2. Đối chiếu dữ liệu trước, chưa cần cài solver

Cài Python 3.13 x64 và dùng Windows PowerShell hoặc PowerShell. Mở terminal ở thư mục chứa `kiem_tra.py`. Lệnh chạy bằng thư viện chuẩn, không cần GPU, PyTorch, LaTeX hoặc kết nối mạng.

```powershell
py -3.13 -B -X utf8 .\kiem_tra.py prepare --out '.\Doi chieu'
```

Chọn thư mục đầu ra chưa tồn tại. Kết quả tạo `Doi chieu\Step 12` và `Doi chieu\Step 13`. Script so SHA-256, đối chiếu dữ liệu các nhánh, kiểm tra trace, cận tại N4 và so lại `numbers.tex` tạo từ CSV với bản nguồn PDF. Xem kết quả ở `Doi chieu\kiem-tra-du-lieu.json`. Nếu có lỗi, chép thông báo và dừng dùng các số liệu bị ảnh hưởng cho đến khi xác định được nguồn.

## 3. Đối chiếu bằng mắt

Mở PDF và `DOI-CHIEU.csv`. Các đường dẫn dưới đây đều tính từ `Doi chieu\Step 12`.

1. **Bảng I và II, xác nhận kiến trúc.** Mở `evidence-step10/report/summary.csv` và `paired.csv`. Lọc nhánh B, cả hai phương pháp và đúng mạng. N5 có 36 fixture cho mỗi phương pháp. C9A-net đạt 23/36 đội, D-rule đạt 6/36. Số cặp cả hai thành công là 6, chỉ C9A-net là 17, chỉ D-rule là 0, cả hai thất bại là 13. Mức −3,17 tick tính theo D-rule trừ C9A-net trên sáu cặp cùng thành công. Mở `evidence-step11/audit/N5_joint.csv` để thấy từng cặp.
2. **Bảng III và IV, mô hình học.** Bảng III dùng so sánh `large_learning` trong `paired.csv`, mỗi mạng có 36 cặp. Bảng IV dùng nhánh A, mỗi phương pháp có 9 ca. D-rule đạt 7/9, D-BC và D-learn cùng đạt 6/9. Kiểm cả số robot đạt EXIT khi đội thất bại.
3. **Bảng V và Mục V-C, replay giao tiếp.** Lọc job 27, 30, 33 trong `evidence-step11/traces/summary.csv`. Ở N2, job 30 ghi 2.819/4.080 gói uplink tới, một bộ đầy đủ, một lô rỗng đã áp và 0 lần gọi solver. Toàn bộ 36 ca N2 có hai bộ đủ, đều ở tick mạng 171. N4 dùng ba tick lên, ba tick xuống và một tick chuyển trạng thái, nên tối đa 34 lô một bước trong 240 tick. `N4_bounds.csv` ghi cận dưới 40–50 bước trên 36 fixture.
4. **Bảng VI và VII, ablation.** Mở `study12/report/ablation.csv` và `paired.csv`. Mỗi ô chính có 16 ca, 384 cơ hội EXIT. N2 cho C9A-buffered-charge 14/16 đội, D-rule 7/16. N4 tương ứng 7/16 và 8/16. Để kiểm cặp cụ thể, mở `study12/report/pairs.csv`, lấy ID trái/phải rồi tra `runs.csv` cùng thư mục.
5. **Quy ước chung.** Đếm `success=True` để lấy số đội đủ chuẩn. `outcome=success` có thể xuất hiện khi một robot tới EXIT dưới 50% pin. Mỗi phép so phải khớp fixture, `input_hash`, mạng và seed. Chỉ tính makespan khi cả hai đủ chuẩn. Đọc P95 chờ kèm số yêu cầu chưa được sạc.

## 4. Chạy lại trên máy Windows của người kiểm tra

Sau bước 2, chạy từ thư mục gói bàn giao. Lần cài phụ thuộc cần Internet hoặc kho wheel sẵn có. EECBS Windows có trong gói Bước 12.

```powershell
$reviewRoot = $PWD.Path
$step12Root = Join-Path $reviewRoot 'Doi chieu\Step 12'
Push-Location -LiteralPath $step12Root
py -3.13 -m venv .venv
$step12Python = Join-Path $PWD '.venv\Scripts\python.exe'
& $step12Python -m pip install -r .\requirements-step9.txt
& $step12Python -B -m unittest s12.test_protocol tests.test_benchmark9
$rerun = Join-Path $reviewRoot ('r' + (Get-Date -Format 'HHmmss'))
& $step12Python -B -X utf8 -m s12.runner --out $rerun --phase subset --jobs 6 7 9 12 14 15 230 --workers 2
Pop-Location
py -3.13 -B -X utf8 .\kiem_tra.py compare --run $rerun --suite quick
```

| Job Bước 12 | Phương pháp và mạng | Kỳ vọng |
|---:|---|---|
| 6 | C9A-net, N2 | 0/16 EXIT đủ pin, hết ngân sách tại tick 240 |
| 7 | C9A-latest, N2 | 4/16 EXIT đủ pin, dừng vì cạn pin tại tick 190 |
| 9 | C9A-buffered-charge, N2 | 16/16 EXIT đủ pin, tick 123 |
| 12 | C9A-net, N4 | 0/16 EXIT đủ pin, dừng vì cạn pin tại tick 198 |
| 14 | C9A-buffered, N4 | 16/16 EXIT đủ pin, tick 181 |
| 15 | C9A-buffered-charge, N4 | 16/16 EXIT đủ pin, tick 176 |
| 230 | C9A-buffered, N4, pin thấp | Robot 7 còn 19,98%, lệnh nhả cổng bị chặn tại tick 26, đội thất bại và không ghi vi phạm vật lý |

Nếu C9A-latest hoặc C9A-buffered ghi nhiều lần gọi solver nhưng 0 lần giải thành công ở cả các ca danh định, hãy kiểm tra đường dẫn trước khi kết luận về thuật toán. Trong lần nghiệm thu, cùng binary EECBS mở được với đường dẫn ngắn và trả lỗi Windows 0xC0000106 ở một đường dẫn lồng sâu. Chuyển cả gói làm việc về thư mục ngắn và chạy lại với thư mục đầu ra mới.

Để chạy đủ 24 lượt pilot, dùng thư mục đầu ra mới và thay dòng runner bằng `--phase pilot --workers 4 --out $rerun`. Dùng `--suite pilot` khi chạy lệnh so sánh. Bộ pilot dùng một fixture 16 robot, 4 cổng, seed 91700, sáu phương pháp và bốn mạng. `s12.verify_rerun` trong repo còn có thể so cả các trạng thái và sự kiện mạng của đủ 24 lượt.

Nếu muốn chạy lại replay xác nhận Bước 10–11, dùng cùng môi trường Python ở thư mục `Step 12`.

```powershell
& $step12Python -B -X utf8 .\step11\trace11.py --rerun --out '.\Replay xac nhan moi'
```

Lệnh tái hiện các job 27/30/33/54/57. Toàn bộ benchmark 462 lượt và ma trận phát triển 392 lượt đã có dữ liệu gốc. Có thể dùng README Bước 10 và 12 trong repo khi được giao chạy lại toàn bộ.

## 5. Bàn giao ngược lại cho nhóm

- Điền `PHIEU-NGHIEM-THU.csv`. Chọn `Khớp`, `Sai lệch`, `Chưa chạy` hoặc `Bị chặn`.
- Gửi kèm `kiem-tra-du-lieu.json`, `doi-chieu-chay-lai.json`, log trong `errors` nếu có, và đúng dòng CSV hoặc replay hỗ trợ.
- Mỗi sai lệch cần ghi bảng/trang PDF, job, fixture, seed, giá trị kỳ vọng, giá trị thực tế và lệnh đã chạy. Với lỗi tái lập, thêm phiên bản Python và thông tin Windows.
- Thời gian đo CPU/wall thay đổi theo máy và mức song song. Script so sánh loại hai trường này. Sai khác về timeout solver, tick mô phỏng, EXIT hoặc trạng thái an toàn vẫn phải ghi lại, kể cả khi nghi do máy hoặc mức song song.
- Khi gửi lại, giữ nguyên các ZIP gốc. Đề xuất sửa nội dung ở bản ghi sai lệch hoặc bản sao LaTeX để nhóm luôn truy lại được bản đã đối chiếu.
