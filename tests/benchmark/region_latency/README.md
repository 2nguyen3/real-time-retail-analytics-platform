# Độ trễ truyền dữ liệu khi Kafka và Flink khác region

Đo thời gian từ lúc Producer bắt đầu gửi một nhóm nhỏ giao dịch đến lúc đủ nhóm đó xuất hiện trong
`sales_by_store`. Hai kịch bản, Flink và PostgreSQL luôn ở East Asia:

| Kịch bản | Producer và Kafka | Ghi chú |
|---|---|---|
| A | East Asia (cùng máy Flink) | Mốc so sánh. Một máy, một đồng hồ |
| B | India South Central | Kafka mở một cổng cho đúng máy Flink |

Chưa có kết quả đo nào. Thư mục này chỉ chứa mã. Không ghi địa chỉ IP, mật khẩu hay ID tài khoản vào đây.

## Thành phần

- `sender.py`: chạy cạnh Kafka. Mỗi lượt gửi 1 lượt khởi động (trial 0, bị bỏ) và 30 lượt đo, mỗi lượt 10 giao dịch với `run_id` riêng. Ghi `t0`.
- `watcher.py`: chạy cạnh Flink và PostgreSQL. Hỏi `sales_by_store` đến khi đủ 10 giao dịch của từng lượt. Ghi `t1`. Chạy trước `sender.py`.
- `summarize.py`: ghép hai file CSV, trừ độ lệch đồng hồ, tính p50, p95, nhỏ nhất, lớn nhất.

## Trình tự cho một lượt (rep)

1. Trên máy đặt Kafka: khởi động Kafka. Với B, thêm `docker/compose.kafka-remote.yaml`, đặt `KAFKA_EXTERNAL_HOST` và `KAFKA_EXTERNAL_BIND` là IP riêng của máy Kafka.
2. Trên máy đặt Kafka: `producer/consumer_probe.py --capture-baseline ~/rt_start.json`. Với B, chép file này sang máy Flink.
3. Trên máy Flink: đặt `FLINK_KAFKA_BOOTSTRAP=<IP riêng máy Kafka>:9095` (B) hoặc để mặc định (A), rồi `sql/flink/run_jdbc.py --name <tên> --start ~/rt_start.json` (job không có `--end`).
4. Trên máy Flink: `watcher.py --prefix <prefix> --scenario <A|B> --rep <n>`.
5. Trên máy Kafka: `sender.py --input <tệp jsonl> --prefix <prefix> --scenario <A|B> --rep <n>`.
6. Hủy job Flink sau khi xong. Dùng `--prefix` mới cho mỗi lượt.

## Đồng hồ

B dùng hai máy, hai đồng hồ. Trước và sau mỗi lượt, chạy `chronyc tracking` trên cả hai máy
và ghi lại độ lệch. Truyền độ lệch (đồng hồ máy theo dõi trừ đồng hồ máy gửi, tính bằng ms) cho
`summarize.py --offset-ms`. Nếu độ lệch không đo được thì báo rõ và không trừ.

## Việc chưa kiểm chứng

Chưa chạy `sender.py` và `watcher.py` với Kafka, Flink và PostgreSQL thật. Mới kiểm tra cú pháp,
việc nhập mô-đun, thay địa chỉ Kafka trong SQL Flink và `summarize.py` bằng dữ liệu giả.
