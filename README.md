# ManzaiTTS

Gemini 2.5 Pro TTS を使用した漫才音声生成システム

## 機能

- 📝 Markdown形式の漫才台本から音声を自動生成
- 🎭 ツッコミ（A）とボケ（B）で異なるボイスを設定
- 🎬 AI演技指導を自動付与（Gemini 2.0 Flash で生成）
- 🔥 後半に向けてテンション・BPMが自動上昇
- 📥 WAV / MP3 形式で出力
- 🌐 Webフロントエンド付き

## セットアップ

### 1. 依存パッケージのインストール

```bash
pip install -r requirements.txt
```

### 2. APIキーの設定（必須）

Google Cloud Console でAPIキーを作成し、環境変数に設定してください。

```bash
# Windows PowerShell
$env:GOOGLE_API_KEY = "your-api-key-here"

# Windows コマンドプロンプト
set GOOGLE_API_KEY=your-api-key-here

# Linux / macOS
export GOOGLE_API_KEY="your-api-key-here"
```

> **Note**: `.env.example` を `.env` にコピーしてAPIキーを設定することもできます。

### 3. サーバーの起動

```bash
cd backend
python server.py
```

ブラウザで http://localhost:8080 にアクセス

## 使い方

### Webフロントエンド

1. 台本テキストエリアに漫才台本を貼り付け
2. ツッコミ・ボケのボイスを選択
3. 「音声を生成」ボタンをクリック
4. 生成完了後、WAV/MP3をダウンロード

### コマンドライン

```bash
cd backend
python manzai_tts.py script.md -o ../output/test
```

## 台本フォーマット

```markdown
# 漫才台本「タイトル」

### 【セクション名】

**A:** ツッコミのセリフ

**B:** ボケのセリフ
```

## 演技指導システム

このシステムは以下の2段階で音声を生成します：

1. **Gemini 2.0 Flash** で演技指導付き台本を生成
2. **Gemini 2.5 Pro TTS** で音声を生成

演技指導は「令和ロマンくるま」風の高熱量指導で、以下のテンションカーブに従います：

| フェーズ | BPM | エネルギー |
|---------|-----|----------|
| 序盤 (0-30%) | 100 | Medium |
| 中盤 (30-70%) | 130 | High (Irritated) |
| 終盤 (70-99%) | 180 | MAXIMUM (Screaming) |
| オチ (100%) | - | Sharp stop |

## ボイス一覧

| ボイス名 | 説明 |
|---------|------|
| Kore | 落ち着いた男性声（ツッコミ向け） |
| Puck | 明るめの男性声（ボケ向け） |
| Charon | 低めの男性声 |
| Fenrir | 力強い男性声 |
| Aoede | 女性声 |
| Zephyr | 柔らかい声 |

## ディレクトリ構成

```
ManzaiTTS/
├── backend/
│   ├── manzai_tts.py    # メインロジック（演技指導・TTS生成）
│   └── server.py        # Webサーバー
├── frontend/
│   └── static/
│       ├── index.html   # フロントエンド
│       ├── style.css    # スタイル
│       └── app.js       # JavaScript
├── scripts/             # サンプル台本
├── .env.example         # 環境変数テンプレート
├── .gitignore
├── requirements.txt
└── README.md
```

## 注意事項

- **APIキーは必須です**: `GOOGLE_API_KEY` 環境変数を設定してください
- Gemini TTS APIにはレート制限があります。連続生成時は自動的にリトライします
- 長い台本はセクションごとに分割して生成されます
- MP3変換には ffmpeg が必要です（なくてもWAVは生成されます）

## ライセンス

MIT License
