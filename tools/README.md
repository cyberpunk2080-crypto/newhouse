# yt_transcript — YouTube 連結轉逐字稿

> 注意：YouTube 會封鎖資料中心 IP，所以這個工具要在你自己的電腦上執行，
> 不能在雲端容器裡跑。

## 安裝（一次即可）

```bash
cd tools
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

若要用 Whisper 路線（影片沒有字幕時），另外安裝 ffmpeg：

- macOS: `brew install ffmpeg`
- Windows: `winget install Gyan.FFmpeg`
- Ubuntu: `sudo apt install ffmpeg`

## 使用

```bash
# 抓 YouTube 現有字幕（最快）
python yt_transcript.py "https://youtu.be/ymANESK7Cxo"

# 強制用 Whisper 語音辨識（品質較好，較慢）
python yt_transcript.py "https://youtu.be/ymANESK7Cxo" --whisper --whisper-lang zh

# 指定輸出位置與字幕語言順序
python yt_transcript.py URL --out ~/Desktop/transcripts --lang zh-TW en
```

輸出會在 `transcripts/<影片ID>.txt`（純文字）與 `.srt`（含時間戳）。

## 常見問題

- **`RequestBlocked` / `IpBlocked`**：你的 IP 被 YouTube 擋了，通常是用了 VPN 或在雲端主機上。
  換回家用網路再試，或改用 `--whisper`。
- **`Sign in to confirm you're not a bot`**：yt-dlp 需要瀏覽器 cookies，
  可加 `--cookies-from-browser chrome`（請自行修改腳本 `opts`），但不建議用主帳號。
- **Whisper 很慢**：換小一點的模型 `--model small`；有 NVIDIA 顯卡會自動用 GPU。
