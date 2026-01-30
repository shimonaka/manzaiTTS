/**
 * ManzaiTTS - フロントエンドアプリケーション
 */

// 要素参照
const scriptInput = document.getElementById('script-input');
const previewBtn = document.getElementById('preview-btn');
const lineCount = document.getElementById('line-count');
const tsukkomiVoice = document.getElementById('tsukkomi-voice');
const bokeVoice = document.getElementById('boke-voice');
const tsukkomiDesc = document.getElementById('tsukkomi-desc');
const bokeDesc = document.getElementById('boke-desc');
const generateBtn = document.getElementById('generate-btn');
const resultSection = document.getElementById('result-section');
const statusOverlay = document.getElementById('status-overlay');
const statusMessage = document.getElementById('status-message');

// ボイスの説明
let voiceDescriptions = {};

// 初期化
document.addEventListener('DOMContentLoaded', async () => {
    await loadVoices();
    setupEventListeners();
});

/**
 * ボイス一覧を取得してセレクトボックスに設定
 */
async function loadVoices() {
    try {
        const response = await fetch('/api/voices');
        const data = await response.json();

        voiceDescriptions = data.recommendations || {};

        // セレクトボックスにオプションを追加
        data.voices.forEach(voice => {
            const optionA = document.createElement('option');
            optionA.value = voice;
            optionA.textContent = voice;
            if (voice === data.defaults.tsukkomi) optionA.selected = true;
            tsukkomiVoice.appendChild(optionA);

            const optionB = document.createElement('option');
            optionB.value = voice;
            optionB.textContent = voice;
            if (voice === data.defaults.boke) optionB.selected = true;
            bokeVoice.appendChild(optionB);
        });

        // 初期説明を設定
        updateVoiceDescription();
    } catch (error) {
        console.error('ボイス読み込みエラー:', error);
    }
}

/**
 * ボイス説明を更新
 */
function updateVoiceDescription() {
    tsukkomiDesc.textContent = voiceDescriptions[tsukkomiVoice.value] || '';
    bokeDesc.textContent = voiceDescriptions[bokeVoice.value] || '';
}

/**
 * イベントリスナーを設定
 */
function setupEventListeners() {
    // ボイス選択変更
    tsukkomiVoice.addEventListener('change', updateVoiceDescription);
    bokeVoice.addEventListener('change', updateVoiceDescription);

    // プレビューボタン
    previewBtn.addEventListener('click', previewScript);

    // 生成ボタン
    generateBtn.addEventListener('click', generateAudio);

    // 台本入力時にリアルタイムでカウント
    scriptInput.addEventListener('input', () => {
        const lines = countDialogueLines(scriptInput.value);
        lineCount.textContent = lines > 0 ? `${lines}件のセリフを検出` : '';
    });
}

/**
 * 台本のセリフ数をカウント
 */
function countDialogueLines(text) {
    const pattern = /\*\*[AB](?:（[^）]*）)?:\*\*/g;
    const matches = text.match(pattern);
    return matches ? matches.length : 0;
}

/**
 * 台本をプレビュー
 */
async function previewScript() {
    const script = scriptInput.value.trim();
    if (!script) {
        alert('台本を入力してください');
        return;
    }

    try {
        const response = await fetch('/api/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ script })
        });

        const data = await response.json();

        if (data.success) {
            lineCount.textContent = `✅ ${data.total_lines}件のセリフを検出`;
        } else {
            lineCount.textContent = `❌ エラー: ${data.error}`;
        }
    } catch (error) {
        lineCount.textContent = `❌ エラー: ${error.message}`;
    }
}

/**
 * 音声生成を開始
 */
async function generateAudio() {
    const script = scriptInput.value.trim();
    if (!script) {
        alert('台本を入力してください');
        return;
    }

    // UIを更新
    showStatus('生成を開始しています...');
    generateBtn.disabled = true;
    resultSection.classList.add('hidden');

    try {
        // 生成リクエスト
        const response = await fetch('/api/generate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                script,
                tsukkomi_voice: tsukkomiVoice.value,
                boke_voice: bokeVoice.value
            })
        });

        const data = await response.json();

        if (data.status === 'processing') {
            // ポーリングで状態を確認
            pollStatus(data.job_id);
        } else {
            throw new Error(data.message || '生成開始に失敗しました');
        }
    } catch (error) {
        hideStatus();
        generateBtn.disabled = false;
        alert(`エラー: ${error.message}`);
    }
}

/**
 * ジョブの状態をポーリング
 */
async function pollStatus(jobId) {
    const maxAttempts = 1800; // 最大30分（セクション分割生成対応）
    let attempts = 0;

    const poll = async () => {
        attempts++;

        try {
            const response = await fetch(`/api/status/${jobId}`);
            const data = await response.json();

            updateStatus(data.message);

            if (data.status === 'completed') {
                hideStatus();
                generateBtn.disabled = false;
                showResult(data.result);
            } else if (data.status === 'error') {
                hideStatus();
                generateBtn.disabled = false;
                alert(`エラー: ${data.message}`);
            } else if (attempts < maxAttempts) {
                setTimeout(poll, 1000);
            } else {
                hideStatus();
                generateBtn.disabled = false;
                alert('タイムアウト: 生成に時間がかかりすぎています');
            }
        } catch (error) {
            hideStatus();
            generateBtn.disabled = false;
            alert(`エラー: ${error.message}`);
        }
    };

    poll();
}

/**
 * ステータスオーバーレイを表示
 */
function showStatus(message) {
    statusMessage.textContent = message;
    statusOverlay.classList.remove('hidden');
}

/**
 * ステータスを更新
 */
function updateStatus(message) {
    statusMessage.textContent = message;
}

/**
 * ステータスオーバーレイを非表示
 */
function hideStatus() {
    statusOverlay.classList.add('hidden');
}

/**
 * 結果を表示
 */
function showResult(result) {
    document.getElementById('result-title').textContent = result.title;
    document.getElementById('result-lines').textContent = result.total_lines;
    document.getElementById('result-duration').textContent = result.duration_seconds.toFixed(1);

    const downloadWav = document.getElementById('download-wav');
    const downloadMp3 = document.getElementById('download-mp3');
    const audioPreview = document.getElementById('audio-preview');

    downloadWav.href = result.wav_url;
    downloadMp3.href = result.mp3_url;
    audioPreview.src = result.wav_url;

    resultSection.classList.remove('hidden');

    // スクロール
    resultSection.scrollIntoView({ behavior: 'smooth' });
}
