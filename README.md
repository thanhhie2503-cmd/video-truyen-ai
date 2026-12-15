# Video Truyện AI — xưởng làm video kể chuyện hoạt hình

Tự động làm video kiểu **truyện đời thường hoạt hình 2D có giọng kể và phụ đề tiếng Việt**:
mỗi cảnh là một bức tranh, chuyển động zoom nhẹ, giọng đọc tiếng Việt, phụ đề chạy ở dưới,
và một **ô số tiền** ở góc trên bên trái (ví dụ: `TIỀN CƯỚC HÔM NAY — 600.000 đ`).

```
Chủ đề ──► [1] Kịch bản (Claude) ──► [2] Ảnh từng cảnh ──► [3] Giọng đọc ──► [4] Dựng video
           stories/*.json             images/scene_XXX.png    audio/*.mp3      final.mp4
```

## 1. Cài đặt

Cần **Python 3.10+** và **ffmpeg**.

- Windows: tải ffmpeg tại https://www.gyan.dev/ffmpeg/builds/ rồi thêm thư mục `bin` vào PATH
  (hoặc `winget install ffmpeg`)
- macOS: `brew install ffmpeg`
- Ubuntu: `sudo apt install ffmpeg`

```bash
pip install -r requirements.txt
cp .env.example .env      # rồi điền khóa API bạn có (không bắt buộc)
```

## 2. Chạy thử ngay (không cần khóa API)

```bash
python -m studio all stories/vi-du-bin-tiet-kiem-mua-qua-cho-me.json
```

Lệnh này dùng **ảnh tạm** (placeholder) và **giọng đọc Edge miễn phí**, ra file
`projects/<ten-truyen>/final.mp4`. Thêm `--voice-provider silent` nếu máy không có internet.

## 3. Quy trình làm một video thật

### Bước 1 — Viết kịch bản

**Cách A: tự động bằng Claude** (cần `ANTHROPIC_API_KEY` trong `.env`):

```bash
python -m studio story "Bin bị khách bom 5 đơn đồ ăn trong một ngày" --scenes 80
```

80 cảnh ≈ 8–9 phút video. Kịch bản lưu vào `stories/`.

**Cách B: miễn phí qua claude.ai**: mở `prompts/viet_kich_ban.md`, thay `{{CHU_DE}}`,
`{{SO_CANH}}`, `{{NHAN_VAT}}` rồi dán vào claude.ai. Lưu JSON nhận được thành `stories/<ten>.json`.

Bạn nên đọc lại và sửa lời kể trong file JSON trước khi làm tiếp.

### Bước 2 — Tạo ảnh

Chọn `image.provider` trong `channel.json`, hoặc truyền `--image-provider`:

| provider | Cần gì | Ghi chú |
|---|---|---|
| `manual` | không | Tạo file `prompts.txt`. Bạn dán từng prompt vào ChatGPT / Gemini / Bing Image Creator, lưu ảnh thành `projects/<ten>/images/scene_001.png`, `scene_002.png`... |
| `openai` | `OPENAI_API_KEY` | gpt-image-1, tự động toàn bộ |
| `gemini` | `GEMINI_API_KEY` | gemini-2.5-flash-image, tự động toàn bộ |
| `drawn` | không | **Tự vẽ tranh hoạt hình bằng code**, miễn phí, nhân vật giống hệt nhau mọi cảnh. Mỗi cảnh cần trường `draw` (bối cảnh, nhân vật, biểu cảm, tư thế, đồ vật) — xem `studio/drawn.py` và ví dụ `stories/quan-ca-phe-giam-gia-50.json` |
| `placeholder` | không | Ảnh tạm để thử dựng |

```bash
python -m studio images stories/<ten>.json --image-provider manual
```

**Giữ nhân vật giống nhau giữa các cảnh:**
1. Tạo một ảnh nhân vật chính đẹp nhất, lưu thành `assets/characters/bin.png`.
2. Với `openai` / `gemini`, ảnh này được gửi kèm mỗi lần tạo để nhân vật giữ đúng ngoại hình.
3. Với `manual`: tải ảnh này lên cùng prompt trong ChatGPT/Gemini.

Ảnh nào chưa ưng thì xóa file đó rồi chạy lại lệnh: chỉ những ảnh còn thiếu được tạo lại.

### Bước 3 — Giọng đọc

```bash
python -m studio voice stories/<ten>.json
```

Giọng mặc định là `vi-VN-NamMinhNeural` (nam). Muốn giọng nữ thì đổi thành `vi-VN-HoaiMyNeural`
trong `channel.json`. Tốc độ đọc chỉnh ở `rate`, ví dụ `"+8%"`.

### Bước 4 — Dựng video

```bash
python -m studio render stories/<ten>.json
python -m studio render stories/<ten>.json --from 10 --to 15   # dựng thử một đoạn
```

Nhạc nền: bỏ file mp3 vào `assets/music/` và khai báo `"music": "assets/music/ten.mp3"`
trong `channel.json`. Chỉ dùng nhạc bạn có quyền sử dụng (ví dụ YouTube Audio Library).

## 4. Tùy chỉnh kênh — `channel.json`

- `characters`: mô tả ngoại hình từng nhân vật bằng tiếng Anh. Mỗi prompt ảnh đều tự gắn mô tả này vào.
- `art_style`: phong cách vẽ chung.
- `video.width/height`: `1920x1080` (ngang, giống video mẫu) hoặc `1080x1920` (dọc cho TikTok).
- `video.zoom`: mức zoom chậm của mỗi cảnh (1.0 = đứng yên).
- `video.watermark`: tên kênh ở góc dưới bên phải.
- `subtitle.size`, `subtitle.max_chars_per_chunk`: cỡ chữ và độ dài mỗi dòng phụ đề.

## 5. Cấu trúc kịch bản (`stories/*.json`)

```json
{
  "title": "...",
  "summary": "...",
  "scenes": [
    {
      "narration": "Lời kể tiếng Việt",
      "image_prompt": "Mô tả tranh bằng tiếng Anh (không cần ghi phong cách vẽ)",
      "characters": ["Bin"],
      "overlay_label": "TIỀN CƯỚC NGÀY 1",
      "overlay_value": "520.000 đ"
    }
  ]
}
```

Ô số tiền được **giữ nguyên** qua các cảnh sau cho đến khi có giá trị mới.
Đặt `overlay_value` là `"-"` để ẩn ô.

## 6. Lưu ý khi đăng TikTok / YouTube

- Hãy làm **nhân vật và câu chuyện riêng** của kênh bạn. Không sao chép nhân vật, logo
  hay kịch bản của kênh khác: vừa vi phạm bản quyền, vừa dễ bị nền tảng hạn chế tiếp cận.
- Không dùng logo hay đồng phục của hãng thật (Grab, Be, Xanh SM...) trong ảnh.
- TikTok yêu cầu gắn nhãn **"Nội dung do AI tạo"** cho video dùng ảnh/giọng AI.
