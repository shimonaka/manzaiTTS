"""
ManzaiTTS - Webサーバー

FastAPIを使用したWebフロントエンド付きのTTS生成サーバー
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from pathlib import Path
import uuid
import os
import json

from manzai_tts import (
    generate_manzai_audio,
    generate_manzai_audio_by_section,
    parse_manzai_script,
    group_lines_by_section,
    AVAILABLE_VOICES,
    DEFAULT_TSUKKOMI_VOICE,
    DEFAULT_BOKE_VOICE
)


app = FastAPI(title="ManzaiTTS", description="漫才音声生成システム")

# 静的ファイル
STATIC_DIR = Path(__file__).parent.parent / "frontend" / "static"
OUTPUT_DIR = Path(__file__).parent.parent / "output"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# APIキー（環境変数から読み込み、必須）
API_KEY = os.environ.get("GOOGLE_API_KEY")
if not API_KEY:
    print("⚠️ 警告: GOOGLE_API_KEY環境変数が設定されていません。APIリクエストは失敗します。")


class GenerateRequest(BaseModel):
    script: str
    tsukkomi_voice: str = DEFAULT_TSUKKOMI_VOICE
    boke_voice: str = DEFAULT_BOKE_VOICE
    by_section: bool = True  # デフォルトでセクション分割生成
    section_delay: int = 30  # セクション間の待機時間


class GenerateResponse(BaseModel):
    job_id: str
    status: str
    message: str


# 生成ジョブの状態管理
jobs: dict = {}


@app.get("/")
async def index():
    """フロントエンドを表示"""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/voices")
async def get_voices():
    """利用可能なボイス一覧を取得"""
    return {
        "voices": AVAILABLE_VOICES,
        "defaults": {
            "tsukkomi": DEFAULT_TSUKKOMI_VOICE,
            "boke": DEFAULT_BOKE_VOICE
        },
        "recommendations": {
            "Kore": "落ち着いた男性声（ツッコミ向け）",
            "Puck": "明るめの男性声（ボケ向け）",
            "Charon": "低めの男性声",
            "Fenrir": "力強い男性声",
            "Aoede": "女性声",
            "Zephyr": "柔らかい声",
        }
    }


@app.post("/api/preview")
async def preview_script(request: GenerateRequest):
    """台本をプレビュー（パースして確認）"""
    try:
        lines = parse_manzai_script(request.script)
        return {
            "success": True,
            "total_lines": len(lines),
            "preview": [
                {
                    "speaker": line.speaker,
                    "text": line.text[:50] + ("..." if len(line.text) > 50 else ""),
                    "section": line.section
                }
                for line in lines[:10]  # 最初の10行のみ
            ]
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/api/generate", response_model=GenerateResponse)
async def generate_audio(request: GenerateRequest, background_tasks: BackgroundTasks):
    """音声生成を開始（バックグラウンドで実行）"""
    job_id = str(uuid.uuid4())[:8]
    output_dir = OUTPUT_DIR / job_id
    
    # セクション数を予測
    lines = parse_manzai_script(request.script)
    sections = group_lines_by_section(lines)
    total_sections = len(sections)
    
    jobs[job_id] = {
        "status": "processing",
        "message": f"準備中... (全{total_sections}セクション)",
        "output_dir": str(output_dir),
        "total_sections": total_sections,
        "current_section": 0,
        "by_section": request.by_section
    }
    
    background_tasks.add_task(
        run_generation,
        job_id,
        request.script,
        str(output_dir),
        request.tsukkomi_voice,
        request.boke_voice,
        request.by_section,
        request.section_delay
    )
    
    return GenerateResponse(
        job_id=job_id,
        status="processing",
        message=f"生成を開始しました (全{total_sections}セクション)"
    )


def run_generation(job_id: str, script: str, output_dir: str, tsukkomi_voice: str, boke_voice: str, by_section: bool = True, section_delay: int = 30):
    """バックグラウンドで音声生成を実行"""
    import traceback
    
    def progress_callback(current, total, section_name):
        jobs[job_id]["current_section"] = current
        jobs[job_id]["message"] = f"セクション {current}/{total}: 【{section_name}】"
    
    try:
        print(f"[{job_id}] 生成開始... (by_section={by_section})")
        
        if by_section:
            jobs[job_id]["message"] = "台本を解析中..."
            result = generate_manzai_audio_by_section(
                script,
                output_dir,
                tsukkomi_voice,
                boke_voice,
                API_KEY,
                section_delay,
                progress_callback
            )
        else:
            jobs[job_id]["message"] = "音声生成中..."
            result = generate_manzai_audio(
                script,
                output_dir,
                tsukkomi_voice,
                boke_voice,
                API_KEY
            )
        
        print(f"[{job_id}] 生成完了!")
        jobs[job_id] = {
            "status": "completed",
            "message": "生成完了",
            "result": result,
            "output_dir": output_dir
        }
    except Exception as e:
        error_msg = str(e)
        print(f"[{job_id}] エラー: {error_msg}")
        traceback.print_exc()
        jobs[job_id] = {
            "status": "error",
            "message": error_msg,
            "output_dir": output_dir
        }


@app.get("/api/status/{job_id}")
async def get_status(job_id: str):
    """ジョブの状態を取得"""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="ジョブが見つかりません")
    
    job = jobs[job_id]
    response = {
        "job_id": job_id,
        "status": job["status"],
        "message": job["message"]
    }
    
    if job["status"] == "completed":
        response["result"] = {
            "title": job["result"]["title"],
            "total_lines": job["result"]["total_lines"],
            "duration_seconds": job["result"]["duration_seconds"],
            "wav_url": f"/api/download/{job_id}/wav",
            "mp3_url": f"/api/download/{job_id}/mp3"
        }
    
    return response


@app.get("/api/download/{job_id}/{format}")
async def download_audio(job_id: str, format: str):
    """生成された音声をダウンロード"""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="ジョブが見つかりません")
    
    job = jobs[job_id]
    if job["status"] != "completed":
        raise HTTPException(status_code=400, detail="まだ生成が完了していません")
    
    output_dir = Path(job["output_dir"])
    
    if format == "wav":
        file_path = output_dir / "manzai.wav"
        media_type = "audio/wav"
    elif format == "mp3":
        file_path = output_dir / "manzai.mp3"
        media_type = "audio/mpeg"
    else:
        raise HTTPException(status_code=400, detail="無効なフォーマット")
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="ファイルが見つかりません")
    
    return FileResponse(
        str(file_path),
        media_type=media_type,
        filename=file_path.name
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
