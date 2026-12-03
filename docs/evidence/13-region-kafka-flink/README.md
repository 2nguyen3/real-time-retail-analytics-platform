# Độ trễ truyền dữ liệu khi Kafka và Flink khác region (02/12/2026)

Trạng thái: **đã có số đo cho kịch bản A và B; chờ rà soát**. Chưa đưa vào báo cáo.

Phép đo này thay thế phép đo cũ về độ trễ giữa các region (máy ở xa truy vấn PostgreSQL), vì phép đo cũ
không đo đường đi của dữ liệu giữa Kafka và Flink.

## Thiết kế

| Kịch bản | Producer và Kafka | Flink và PostgreSQL |
|---|---|---|
| A (mốc so sánh) | East Asia (cùng máy với Flink) | East Asia |
| B | India South Central | East Asia |

- Máy ảo `Standard_D4as_v4` ở cả hai vùng. Kafka 4.2.2 một broker, 3 partition, một job Flink streaming (idle timeout 5 giây, ghi JDBC mỗi 100 dòng hoặc 1 giây, như demo trực tuyến).
- Mỗi kịch bản 3 lượt. Mỗi lượt gồm 1 lần gửi khởi động (bỏ) và 30 lần gửi, mỗi lần 10 giao dịch (cùng 10 dòng đầu của `sor10_c01`, SHA-256 giống nhau trên các máy) với `run_id` riêng, nghỉ 5 giây giữa hai lần.
- Số đo: `latency_ms = t1 − t0`. `t0` là lúc ngay trước khi giao dịch đầu tiên của nhóm được đưa cho Producer. `t1` là lúc truy vấn đầu tiên thấy đủ 10 giao dịch trong `sales_by_store` trả về (hỏi cách nhau 0,05 giây; mỗi lần hỏi khoảng 2 ms).
- Ở B, Flink đọc Kafka ở India qua VNet peering, cổng Kafka chỉ mở cho đúng máy Flink (PLAINTEXT, không mã hóa).
- Mã: `tests/benchmark/region_latency/`. Hình: `docs/reports/diagrams/hinh-do-tre-kafka-flink-khac-vung`.

## Kết quả (90 lần gửi mỗi kịch bản, ms)

| Kịch bản | p50 | p95 | Nhỏ nhất | Lớn nhất | Kafka xác nhận (p50) |
|---|---:|---:|---:|---:|---:|
| A: cùng East Asia | 592,0 | 1 100,1 | 97,6 | 1 537,4 | 3,3 |
| B: Kafka ở India South Central | 739,4 | 1 168,5 | 123,3 | 1 559,6 | 3,2 |
| B trừ A | +147,4 (+24,9%) | +68,4 (+6,2%) | +25,7 | +22,2 | −0,1 |

Theo từng lượt (p50 / p95):

| Lượt | A | B |
|---|---|---|
| 1 | 533,5 / 1 100,1 | 748,0 / 1 082,4 |
| 2 | 639,0 / 1 068,9 | 756,5 / 1 116,4 |
| 3 | 696,6 / 1 188,9 | 730,2 / 1 222,4 |

Chi tiết từng lần gửi: `latency-trials.csv`; tóm tắt: `latency-summary.csv`; dữ liệu thô của hai bên: `latency-sender-raw.csv`, `latency-watcher-raw.csv`.

## Cách đọc và giới hạn

- Độ trễ gồm thời gian Flink gom lô trước khi ghi (đến 1 giây). Phần này làm số đo phân tán rộng (nhỏ nhất khoảng 100 ms, lớn nhất trên 1,5 giây) và che phần chênh do mạng. Vì vậy so sánh trung vị chính xác hơn so sánh giá trị đơn lẻ.
- Đoạn Producer đến Kafka nằm cùng vùng ở cả A và B nên thời gian Kafka xác nhận giống nhau (khoảng 3 ms). Phần chênh nằm ở đoạn Kafka sang Flink.
- Trung vị của A tăng dần qua ba lượt (533,5; 639,0; 696,6). Nguyên nhân chưa được kiểm chứng, nên khoảng chênh A và B nhỏ hơn mức dao động giữa các lượt của A, chưa thể gán trọn cho khoảng cách.
- Các lượt chạy tuần tự (A rồi B), không xen kẽ như đã dự kiến.
- Đồng hồ: bên gửi (VM India) và bên theo dõi (VM East Asia) đồng bộ với đồng hồ máy chủ Azure; độ lệch đọc từ `chronyc tracking` cỡ vài micro giây, nên không hiệu chỉnh (offset áp dụng 0 ms). Ở A, hai bên chạy trên cùng một máy.
- Đo ping giữa hai máy ảo: khoảng 75–80 ms.
- Một máy ARM ở Japan East là phương án duy nhất dùng được cho kịch bản thứ ba nhưng không được chọn; chỉ làm A và B.
- Lượt 3 của B được chạy lại đầy đủ sau khi đường kết nối từ máy điều khiển tới Azure bị gián đoạn trong lúc chạy (phần dở dang không dùng làm kết quả).
- Dữ liệu thử còn lại trong PostgreSQL có `run_id` bắt đầu bằng `rl`; chưa xóa.

## Kiểm tra điều kiện (02/12/2026, chỉ đọc, đúng tenant của người dùng)

| Kích cỡ máy ảo | East Asia, India South Central | Japan East | Malaysia West | UAE North |
|---|---|---|---|---|
| `Standard_D4as_v4` | dùng được | bị hạn chế (`NotAvailableForSubscription`) | không có kích cỡ này | không có kích cỡ này |
| `Standard_D4ds_v4` | chưa kiểm tra | bị hạn chế | bị hạn chế | chưa kiểm tra |
| `Standard_B4as_v2` | chưa kiểm tra | bị hạn chế | bị hạn chế | chưa kiểm tra |
| `Standard_D4as_v7` | chưa kiểm tra | có sẵn, hạn mức dòng này là 0 | chưa kiểm tra | chưa kiểm tra |
| `Standard_B4ps_v2` (ARM64) | chưa kiểm tra | có sẵn, hạn mức 10 vCPU | chưa kiểm tra | chưa kiểm tra |

Chính sách của subscription chỉ cho triển khai tại 5 vùng: East Asia, Japan East, Malaysia West, India South Central, UAE North. Không thay đổi chính sách.

## Tài nguyên Azure đã tạo thêm

- Hai VNet peering (East Asia và India South Central), trạng thái Connected.
- Hai quy tắc NSG trên máy ảo India: cho phép cổng 9095 từ đúng máy Flink, từ chối cổng này với các máy khác trong mạng.
- Cài thêm plugin Docker Compose trên máy ảo India.

## Đã thay thế minh chứng cũ

Minh chứng của phép đo cũ (`11-region-latency-*`, `11-benchmark-log-*` và thư mục `11-dunnhumby/`) đã bị xóa khỏi thư mục này;
vẫn xem lại được từ lịch sử Git (commit `314afc7` và `afc0021`). Dòng R10 trong `docs/plan/rubric_mapping.md` đã trỏ sang thư mục này.
Mã đo cũ `tests/benchmark/run_stage11.py` được giữ lại.

## Việc còn lại

Rà soát kết quả và đưa vào báo cáo thay mục 3.4 (bản nháp: `docs/reports/muc-3.4-moi.md`).
