# TeMates

像腾讯会议纪要一样，为 **Microsoft Teams** 会议做记录：录音 → 转写（带时间戳与说话人）→ 智能纪要（摘要 / 决议 / 待办 / 风险）→ 导出 Markdown、Word、TXT、JSON、SRT。

## 为什么是本地捕获

Teams 没有向个人账号开放“机器人静默入会录音”的接口（企业版需租户管理员批准 + Azure Bot + Microsoft Graph Communications API）。TeMates 走个人可落地的两条路：

1. **本地双路录音**：同时录你的麦克风（左声道）和会议系统声音（右声道），转写时自动区分“我 / 会议对方”。
2. **导入 Teams 逐字稿**：会议组织者下载的转录文件（`.vtt` / `.docx`）自带说话人姓名，直接生成纪要，效果最准。

> 录音前请取得参会者同意，并遵守公司规定与当地法规。

## 安装

```bash
git clone https://github.com/deepblock666/TeMates.git
cd TeMates
pip install -e .            # 核心：导入逐字稿生成纪要 + Web 界面（零依赖）
pip install -e ".[all]"     # 完整：本地录音 + 离线转写（faster-whisper）
```

要求 Python ≥ 3.10。

## 快速开始

### 方式一：导入 Teams 逐字稿（推荐）

Teams 会议结束后：会议聊天 → 转录 → 下载（`.docx` 或 `.vtt`），然后：

```bash
temates minutes 会议转录.vtt --title "周一项目例会"
# 输出到 output/：周一项目例会-纪要.md / .docx / .txt / .json + 逐字稿.srt
```

先用自带示例试一遍：

```bash
temates minutes examples/sample-transcript.vtt --title "上线同步会"
```

### 方式二：本地录音 + 转写

先装虚拟声卡，把 Teams 的声音引出来：

- **Windows**：装 [VB-CABLE](https://vb-audio.com/Cable/)，Teams 设置 → 设备 → 扬声器选 `CABLE Input`；自己监听可用 Windows 的“侦听此设备”或 VoiceMeeter。
- **macOS**：装 [BlackHole](https://existential.audio/blackhole/)，在“音频 MIDI 设置”建多输出设备（耳机 + BlackHole），Teams 扬声器选该多输出设备。

```bash
temates devices                       # 查看设备编号
temates record --mic 1 --system 3 --title "周一项目例会" --then-minutes
# Ctrl+C 停止录音，随后自动转写并生成纪要
```

也可以分开跑：

```bash
temates record --mic 1 --system 3 -o recordings/meeting.wav
temates minutes recordings/meeting.wav --split-channels --title "周一项目例会"
temates transcribe recordings/meeting.wav --split-channels -o meeting.srt
```

### 方式三：Web 界面

```bash
temates serve        # 打开 http://127.0.0.1:8765
```

粘贴或导入逐字稿，一键生成并下载纪要。

## 智能纪要引擎

| 引擎 | 配置 | 说明 |
| --- | --- | --- |
| 大模型（推荐） | `TEMATES_LLM_API_KEY` + `TEMATES_LLM_BASE_URL` + `TEMATES_LLM_MODEL` | 任意 OpenAI 兼容接口（OpenAI / DeepSeek / 通义千问等）；长会议自动分段压缩再汇总 |
| 本地 Ollama | `TEMATES_OLLAMA_MODEL=qwen2.5:7b` | 完全离线 |
| 本地抽取（兜底） | 无需配置 | 词频打分摘要 + 规则抽取决议/待办/风险，无 Key 也能出纪要 |

复制 `.env.example` 为 `.env` 参考变量名（在 shell 里 `export` 即可）。大模型调用失败时自动降级到本地抽取，不会丢纪要。

## 转写引擎

| 引擎 | 用法 | 说明 |
| --- | --- | --- |
| faster-whisper（默认） | `--engine local --model small` | 离线、免费；`tiny/base/small/medium/large-v3`，中文建议 `small` 起步，GPU 自动加速 |
| OpenAI 兼容接口 | `--engine openai` + `OPENAI_API_KEY` | 云端转写，速度快 |

`--language zh` 为默认中文，`--language auto` 自动识别。

## 纪要长什么样

```markdown
# 周一项目例会 · 会议纪要
- 日期 / 时长 / 参会人
## 智能摘要
## 议题与要点
## 会议决议
## 待办事项（事项 | 负责人 | 截止时间）
## 风险与阻塞
## 待确认问题
## 关键词
## 逐字稿（[时间] 说话人：内容）
```

## 开发

```bash
python -m unittest discover -s tests -v
```

结构：`parsers`（逐字稿导入）· `record`（双路录音）· `transcribe`（转写）· `summarize`（纪要生成）· `export`（多格式导出）· `web`（本地界面）· `cli`（命令行）。

## 路线图

- [ ] 说话人分离（pyannote diarization）：单路录音也能分清多人
- [ ] 实时转写字幕（边开会边出字）
- [ ] 企业版 Teams Bot（Graph Communications API，需租户管理员批准）
- [ ] 纪要一键发 Teams 频道 / 邮件

## License

MIT
