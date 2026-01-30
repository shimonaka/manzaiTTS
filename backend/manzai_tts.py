"""
ManzaiTTS - 漫才台本から音声を自動生成するシステム

Gemini 2.5 Pro TTS を使用して、演技指導付きの漫才音声を生成する。
"""

import json
import os
import re
import wave
import subprocess
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, asdict


# ===== 設定 =====
SAMPLE_RATE = 24000
DEFAULT_MODEL = "gemini-2.5-pro-preview-tts"  # Pro版（高品質）

# 推奨ボイス設定
AVAILABLE_VOICES = [
    "Aoede", "Charon", "Fenrir", "Kore", "Puck",
    "Zephyr", "Orbit", "Nova", "Lyra", "Helios"
]

# 漫才用デフォルトボイス
DEFAULT_TSUKKOMI_VOICE = "Kore"   # ツッコミ（A）- 落ち着いた男性声
DEFAULT_BOKE_VOICE = "Puck"      # ボケ（B）- 明るめの男性声


@dataclass
class ManzaiLine:
    """漫才のセリフ1行"""
    speaker: str           # "A" or "B"
    text: str              # セリフ内容
    section: str           # セクション名（【掴み】など）
    line_index: int        # セリフ番号
    total_lines: int       # 総セリフ数
    acting_direction: str = ""  # 演技指導


def parse_manzai_script(script_text: str) -> list[ManzaiLine]:
    """
    Markdown形式の漫才台本をパースしてセリフリストを生成
    
    Args:
        script_text: 漫才台本のMarkdownテキスト
    
    Returns:
        ManzaiLineのリスト
    """
    lines = []
    current_section = "導入"
    
    # **A:** または **B:** のパターン
    pattern = r'\*\*([AB])(?:（[^）]*）)?:\*\*\s*(.+)'
    
    # セクションパターン（【〜】）
    section_pattern = r'###?\s*【([^】]+)】'
    
    for text_line in script_text.split('\n'):
        # セクション検出
        section_match = re.search(section_pattern, text_line)
        if section_match:
            current_section = section_match.group(1)
            continue
        
        # セリフ検出
        match = re.match(pattern, text_line)
        if match:
            speaker = match.group(1)
            text = match.group(2).strip()
            if text:
                lines.append(ManzaiLine(
                    speaker=speaker,
                    text=text,
                    section=current_section,
                    line_index=len(lines),
                    total_lines=0  # 後で更新
                ))
    
    # 総セリフ数を更新
    total = len(lines)
    for line in lines:
        line.total_lines = total
    
    return lines


def calculate_tension_level(line: ManzaiLine) -> dict:
    """
    セリフの位置に応じてテンション・速度レベルを計算
    
    Returns:
        {"bpm": int, "energy": str, "phase": str}
    """
    progress = line.line_index / max(line.total_lines - 1, 1)
    
    if progress <= 0.3:
        return {"bpm": 100, "energy": "Medium", "phase": "序盤"}
    elif progress <= 0.7:
        return {"bpm": 130, "energy": "High", "phase": "中盤"}
    elif progress < 0.95:
        return {"bpm": 180, "energy": "MAXIMUM", "phase": "終盤"}
    else:
        return {"bpm": 100, "energy": "Release", "phase": "オチ"}


def generate_acting_direction(line: ManzaiLine) -> str:
    """
    セリフに演技指導を生成
    
    Args:
        line: ManzaiLineオブジェクト
    
    Returns:
        演技指導テキスト（英語）
    """
    tension = calculate_tension_level(line)
    
    if line.speaker == "A":  # ツッコミ
        if tension["phase"] == "序盤":
            return "Read aloud with a polite but slightly annoyed tone, normal pace"
        elif tension["phase"] == "中盤":
            return "Read aloud irritated and frustrated, fast pace, cutting off slightly"
        elif tension["phase"] == "終盤":
            return "Read aloud screaming at the top of lungs, voice cracking, rapid-fire, in sheer panic"
        else:  # オチ
            return "Read aloud with exasperated resignation, sharp stop at the end"
    
    else:  # ボケ（B）
        if tension["phase"] == "序盤":
            return "Read aloud with casual interest, normal speed"
        elif tension["phase"] == "中盤":
            return "Read aloud matter-of-factly, ignoring any frustration, steady pace"
        elif tension["phase"] == "終盤":
            return "Read aloud disturbingly calm and smug, completely ignoring common sense, rapid-fire"
        else:  # オチ
            return "Read aloud with innocent confusion, slight pause before speaking"


def generate_global_style_prompt(tsukkomi_voice: str, boke_voice: str) -> str:
    """
    グローバルな演技スタイル設定を生成
    """
    return f"""## Global Style Instructions

A high-octane Japanese Manzai (comedy duo) performance in Japanese language.

[Role A] is the Tsukkomi (straight man): Starts polite but quickly loses temper, ending in hysterical shouting. Voice: {tsukkomi_voice}
[Role B] is the Boke (funny man): Remains eerily calm and logical like an event planner, fueling the Tsukkomi's rage. Voice: {boke_voice}

The tempo accelerates dramatically throughout the performance.
- Opening (0-30%): BPM 100, Medium energy
- Middle (30-70%): BPM 130, High energy (irritated)  
- Climax (70-99%): BPM 180, MAXIMUM energy (screaming/hysterical)
- Punchline (100%): Sharp release

Priority: Energy and authenticity over perfect clarity. This is comedy performance.
Language: Japanese
"""


def prepare_tts_prompt(lines: list[ManzaiLine], tsukkomi_voice: str, boke_voice: str) -> str:
    """
    TTS用の完全なプロンプトを生成（演技指導埋め込み）
    """
    global_style = generate_global_style_prompt(tsukkomi_voice, boke_voice)
    
    annotated_script = "\n## Annotated Script\n\n"
    
    for line in lines:
        direction = generate_acting_direction(line)
        line.acting_direction = direction
        
        annotated_script += f"{direction}\n"
        annotated_script += f"{line.speaker}: {line.text}\n\n"
    
    return global_style + annotated_script


def generate_manzai_audio(
    script_text: str,
    output_dir: str,
    tsukkomi_voice: str = DEFAULT_TSUKKOMI_VOICE,
    boke_voice: str = DEFAULT_BOKE_VOICE,
    api_key: Optional[str] = None
) -> dict:
    """
    漫才台本から音声を生成（一括生成）
    
    Args:
        script_text: 漫才台本のMarkdownテキスト
        output_dir: 出力ディレクトリ
        tsukkomi_voice: ツッコミのボイス名
        boke_voice: ボケのボイス名
        api_key: Google API キー（Noneの場合は環境変数から取得）
    
    Returns:
        生成結果のメタデータ
    """
    import time
    
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise ImportError("google-genai パッケージがインストールされていません。pip install google-genai を実行してください。")
    
    # APIキー取得
    if api_key is None:
        api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("APIキーが設定されていません")
    
    client = genai.Client(api_key=api_key)
    
    # 台本パース
    lines = parse_manzai_script(script_text)
    if not lines:
        raise ValueError("台本にセリフが見つかりません")
    
    print(f"📝 {len(lines)}件のセリフを検出")
    
    # 出力ディレクトリ作成
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # プロンプト生成
    full_prompt = prepare_tts_prompt(lines, tsukkomi_voice, boke_voice)
    
    # プロンプトを保存（デバッグ用）
    prompt_path = output_path / "prompt.txt"
    with open(prompt_path, "w", encoding="utf-8") as f:
        f.write(full_prompt)
    print(f"📄 プロンプト保存: {prompt_path}")
    
    # TTS生成（リトライ対応）
    max_retries = 5
    audio_data = None
    
    for attempt in range(max_retries):
        try:
            print(f"🎙 音声生成中... (試行 {attempt + 1}/{max_retries})")
            
            response = client.models.generate_content(
                model=DEFAULT_MODEL,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        multi_speaker_voice_config=types.MultiSpeakerVoiceConfig(
                            speaker_voice_configs=[
                                types.SpeakerVoiceConfig(
                                    speaker='A',
                                    voice_config=types.VoiceConfig(
                                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                            voice_name=tsukkomi_voice,
                                        )
                                    )
                                ),
                                types.SpeakerVoiceConfig(
                                    speaker='B',
                                    voice_config=types.VoiceConfig(
                                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                            voice_name=boke_voice,
                                        )
                                    )
                                ),
                            ]
                        )
                    )
                )
            )
            
            # 音声データ取得
            audio_data = response.candidates[0].content.parts[0].inline_data.data
            print(f"✅ 音声生成成功! ({len(audio_data)} bytes)")
            break
            
        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
                wait_time = 30 * (attempt + 1)  # 30, 60, 90, 120, 150秒
                print(f"⏳ レート制限。{wait_time}秒待機中... (リトライ {attempt + 1}/{max_retries})")
                time.sleep(wait_time)
            else:
                print(f"❌ エラー: {error_msg}")
                raise
    
    if audio_data is None:
        raise Exception("最大リトライ回数を超えました。しばらく待ってから再試行してください。")
    
    # WAVファイル保存
    wav_path = output_path / "manzai.wav"
    save_wav(audio_data, str(wav_path))
    print(f"✅ WAV保存: {wav_path}")
    
    # MP3変換
    mp3_path = output_path / "manzai.mp3"
    convert_to_mp3(str(wav_path), str(mp3_path))
    print(f"✅ MP3保存: {mp3_path}")
    
    # メタデータ作成
    metadata = {
        "title": extract_title(script_text),
        "total_lines": len(lines),
        "tsukkomi_voice": tsukkomi_voice,
        "boke_voice": boke_voice,
        "wav_file": str(wav_path),
        "mp3_file": str(mp3_path),
        "duration_seconds": len(audio_data) / (SAMPLE_RATE * 2),
        "lines": [asdict(line) for line in lines]
    }
    
    metadata_path = output_path / "metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
    print(f"📋 メタデータ保存: {metadata_path}")
    
    return metadata


def extract_title(script_text: str) -> str:
    """台本からタイトルを抽出"""
    match = re.search(r'#\s*漫才台本[「『]([^」』]+)[」』]', script_text)
    if match:
        return match.group(1)
    return "無題"


def save_wav(audio_data: bytes, output_path: str):
    """RAW PCMデータをWAVファイルとして保存"""
    with wave.open(output_path, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(audio_data)


def convert_to_mp3(wav_path: str, mp3_path: str):
    """WAVをMP3に変換（ffmpegを使用）"""
    try:
        subprocess.run([
            "ffmpeg", "-y", "-i", wav_path,
            "-codec:a", "libmp3lame", "-qscale:a", "2",
            mp3_path
        ], check=True, capture_output=True)
    except FileNotFoundError:
        print("⚠️ ffmpegが見つかりません。MP3変換をスキップします。")
    except subprocess.CalledProcessError as e:
        print(f"⚠️ MP3変換エラー: {e}")


# ===== セクション分割生成 =====

def group_lines_by_section(lines: list[ManzaiLine]) -> dict[str, list[ManzaiLine]]:
    """セリフをセクションごとにグループ化"""
    sections = {}
    for line in lines:
        if line.section not in sections:
            sections[line.section] = []
        sections[line.section].append(line)
    return sections


ACTING_DIRECTION_PROMPT = """あなたは「令和ロマン くるま」のような、漫才構造を熟知し、演者に限界突破した熱量を求める鬼の演技指導者です。
提供された漫才台本の各セリフに演技指導を付与してください。

# 絶対的な指令：リミッター解除
「聞き取りやすさ」よりも「漫才としての熱量」を優先してください。
ツッコミ（A）は、ボケの異常性に恐怖し、叫び、必死に抵抗する「被害者」です。
ボケ（B）は不気味なほど冷静で論理的です。

# テンションカーブ (台本全体の{total_lines}行中{start_line}〜{end_line}行目)
- 序盤 (0-30%): BPM 100 / Energy: Medium
- 中盤 (30-70%): BPM 130 / Energy: High (Irritated)
- 終盤 (70-99%): BPM 180 / Energy: MAXIMUM (Hysterical/Screaming)
- オチ (100%): Release / Sharp stop

# 出力形式
各セリフの直前に演技指導を1行で挿入してください。
指導形式: `Read aloud [Tone/Emotion], [Tempo/Action]`

ツッコミ用キーワード: screaming, voice cracking, veins popping, in sheer panic, cutting off the previous line
ボケ用キーワード: disturbingly calm, smug, ignoring the screaming, matter-of-factly
テンポ用キーワード: rapid-fire, no pause, overlapping

# 入力台本
{script}

# 出力（演技指導付き台本のみ、他の説明は不要）
"""


def generate_acting_directions_via_api(
    section_lines: list[ManzaiLine],
    section_name: str,
    client,
    total_lines: int = 0
) -> str:
    """Gemini APIで演技指導付き台本を生成"""
    
    # 台本テキストを構築
    script = ""
    for line in section_lines:
        script += f"{line.speaker}: {line.text}\n"
    
    # 進捗情報を計算
    start_line = section_lines[0].line_index + 1 if section_lines else 1
    end_line = section_lines[-1].line_index + 1 if section_lines else 1
    
    prompt = ACTING_DIRECTION_PROMPT.format(
        script=script,
        total_lines=total_lines or len(section_lines),
        start_line=start_line,
        end_line=end_line
    )
    
    try:
        response = client.models.generate_content(
            model="gemini-2.0-flash",  # テキスト生成用の高速モデル
            contents=prompt
        )
        return response.text
    except Exception as e:
        print(f"    ⚠️ 演技指導生成失敗: {e}")
        # フォールバック：シンプルな演技指導
        result = ""
        for line in section_lines:
            if line.speaker == "A":
                result += "Read aloud with increasing frustration, fast pace\n"
            else:
                result += "Read aloud matter-of-factly, calm and steady\n"
            result += f"{line.speaker}: {line.text}\n"
        return result


def generate_section_audio(
    section_lines: list[ManzaiLine],
    section_name: str,
    tsukkomi_voice: str,
    boke_voice: str,
    client,
    types_module,
    max_retries: int = 5,
    use_ai_direction: bool = True,
    total_lines: int = 0
) -> bytes:
    """1つのセクションの音声を生成"""
    import time
    
    if use_ai_direction:
        # Gemini APIで演技指導を生成
        print(f"    🎭 演技指導を生成中...")
        directed_script = generate_acting_directions_via_api(
            section_lines, section_name, client, total_lines
        )
        prompt = f"""## Global Style Instructions
A high-octane Japanese Manzai performance.
[Role A] is the Tsukkomi (straight man): Voice {tsukkomi_voice}
[Role B] is the Boke (funny man): Voice {boke_voice}
Priority: Energy and authenticity over perfect clarity.
Language: Japanese

## Annotated Script

{directed_script}
"""
    else:
        # シンプルなプロンプト（演技指導なし）
        prompt = "Read aloud in Japanese as a comedy duo (Manzai). A is the straight man (tsukkomi), B is the funny man (boke).\n\n"
        for line in section_lines:
            prompt += f"{line.speaker}: {line.text}\n"
    
    print(f"    📝 プロンプト長: {len(prompt)} 文字")
    audio_data = None
    last_error = None
    
    for attempt in range(max_retries):
        try:
            print(f"    🎤 生成試行 {attempt + 1}/{max_retries}...")
            response = client.models.generate_content(
                model=DEFAULT_MODEL,
                contents=prompt,
                config=types_module.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types_module.SpeechConfig(
                        multi_speaker_voice_config=types_module.MultiSpeakerVoiceConfig(
                            speaker_voice_configs=[
                                types_module.SpeakerVoiceConfig(
                                    speaker='A',
                                    voice_config=types_module.VoiceConfig(
                                        prebuilt_voice_config=types_module.PrebuiltVoiceConfig(voice_name=tsukkomi_voice)
                                    )
                                ),
                                types_module.SpeakerVoiceConfig(
                                    speaker='B',
                                    voice_config=types_module.VoiceConfig(
                                        prebuilt_voice_config=types_module.PrebuiltVoiceConfig(voice_name=boke_voice)
                                    )
                                ),
                            ]
                        )
                    )
                )
            )
            audio_data = response.candidates[0].content.parts[0].inline_data.data
            print(f"    ✅ 成功! ({len(audio_data)} bytes)")
            break
        except Exception as e:
            last_error = str(e)
            print(f"    ❌ エラー: {last_error[:300]}")
            if "429" in last_error or "RESOURCE_EXHAUSTED" in last_error:
                wait_time = 90 * (attempt + 1)
                print(f"    ⏳ レート制限。{wait_time}秒待機中... ({attempt + 1}/{max_retries})")
                time.sleep(wait_time)
            else:
                wait_time = 30
                print(f"    ⏳ {wait_time}秒待機してリトライ...")
                time.sleep(wait_time)
    
    if audio_data is None:
        raise Exception(f"セクション '{section_name}' の生成失敗: {last_error[:200] if last_error else '不明'}")
    return audio_data


def generate_manzai_audio_by_section(
    script_text: str,
    output_dir: str,
    tsukkomi_voice: str = DEFAULT_TSUKKOMI_VOICE,
    boke_voice: str = DEFAULT_BOKE_VOICE,
    api_key: str = None,
    section_delay: int = 30,
    progress_callback = None
) -> dict:
    """
    漫才台本をセクションごとに分割して音声を生成（レート制限対策）
    
    Args:
        script_text: 漫才台本のMarkdownテキスト
        output_dir: 出力ディレクトリ
        tsukkomi_voice: ツッコミのボイス名
        boke_voice: ボケのボイス名
        api_key: Google API キー
        section_delay: セクション間の待機時間（秒）
        progress_callback: 進捗コールバック (current, total, section_name)
    """
    import time
    from google import genai
    from google.genai import types
    
    if api_key is None:
        api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("APIキーが設定されていません")
    
    client = genai.Client(api_key=api_key)
    lines = parse_manzai_script(script_text)
    if not lines:
        raise ValueError("台本にセリフが見つかりません")
    
    print(f"📝 {len(lines)}件のセリフを検出")
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    sections = group_lines_by_section(lines)
    section_names = list(sections.keys())
    total_sections = len(section_names)
    print(f"📂 {total_sections}個のセクションを検出: {section_names}")
    
    section_audio_files = []
    combined_audio = b""
    
    for i, section_name in enumerate(section_names, start=1):
        section_lines = sections[section_name]
        print(f"\n🎙 セクション {i}/{total_sections}: 【{section_name}】 ({len(section_lines)}セリフ)")
        
        if progress_callback:
            progress_callback(i, total_sections, section_name)
        
        audio_data = generate_section_audio(
            section_lines, section_name, tsukkomi_voice, boke_voice,
            client, types, total_lines=len(lines)
        )
        
        section_filename = f"{i:02d}_{section_name}.wav"
        section_path = output_path / section_filename
        save_wav(audio_data, str(section_path))
        section_audio_files.append(section_filename)
        print(f"    ✅ 保存: {section_filename} ({len(audio_data)} bytes)")
        
        combined_audio += audio_data
        if i < total_sections:
            combined_audio += b'\x00\x00' * int(SAMPLE_RATE * 0.5)
            print(f"    ⏳ 次のセクションまで{section_delay}秒待機...")
            time.sleep(section_delay)
    
    combined_wav_path = output_path / "manzai.wav"
    save_wav(combined_audio, str(combined_wav_path))
    print(f"\n✅ 結合音声保存: {combined_wav_path}")
    
    mp3_path = output_path / "manzai.mp3"
    convert_to_mp3(str(combined_wav_path), str(mp3_path))
    
    metadata = {
        "title": extract_title(script_text),
        "total_lines": len(lines),
        "total_sections": total_sections,
        "section_names": section_names,
        "section_files": section_audio_files,
        "tsukkomi_voice": tsukkomi_voice,
        "boke_voice": boke_voice,
        "wav_file": str(combined_wav_path),
        "mp3_file": str(mp3_path),
        "duration_seconds": len(combined_audio) / (SAMPLE_RATE * 2),
        "lines": [asdict(line) for line in lines]
    }
    
    metadata_path = output_path / "metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
    print(f"📋 メタデータ保存: {metadata_path}")
    
    return metadata


# ===== CLI =====
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="ManzaiTTS - 漫才音声生成")
    parser.add_argument("script", help="漫才台本ファイル（Markdown）")
    parser.add_argument("-o", "--output", default="./output", help="出力ディレクトリ")
    parser.add_argument("--tsukkomi", default=DEFAULT_TSUKKOMI_VOICE, help="ツッコミのボイス")
    parser.add_argument("--boke", default=DEFAULT_BOKE_VOICE, help="ボケのボイス")
    parser.add_argument("--api-key", help="Google API キー")
    parser.add_argument("--by-section", action="store_true", help="セクションごとに分割生成")
    parser.add_argument("--delay", type=int, default=30, help="セクション間の待機時間（秒）")
    
    args = parser.parse_args()
    
    with open(args.script, "r", encoding="utf-8") as f:
        script_text = f.read()
    
    if args.by_section:
        result = generate_manzai_audio_by_section(
            script_text,
            args.output,
            args.tsukkomi,
            args.boke,
            args.api_key,
            args.delay
        )
    else:
        result = generate_manzai_audio(
            script_text,
            args.output,
            args.tsukkomi,
            args.boke,
            args.api_key
        )
    
    print(f"\n🎉 生成完了！")
    print(f"   タイトル: {result['title']}")
    print(f"   セリフ数: {result['total_lines']}")
    print(f"   長さ: {result['duration_seconds']:.1f}秒")
