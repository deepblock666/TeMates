"""本地录音：同时录麦克风（我）+ 系统声音（会议对方）。

Teams 没有开放给个人账号的“静默入会录音”接口，个人场景的通用做法是
本地捕获：把 Teams 的扬声器输出到虚拟声卡，再由 TeMates 同时录两路。
- Windows：VB-CABLE / VoiceMeeter，或 WASAPI loopback 设备
- macOS：BlackHole（把 Teams 输出设为 BlackHole，再用多输出设备监听）
录音前请取得参会者同意，并遵守公司与当地法规。
"""
from __future__ import annotations

import time
import wave
from pathlib import Path


def _import_audio():
    try:
        import numpy
        import sounddevice
    except ImportError as exc:
        raise RuntimeError("未安装录音依赖，请执行：pip install 'temates[record]'") from exc
    return sounddevice, numpy


def list_devices() -> str:
    sd, _ = _import_audio()
    return str(sd.query_devices())


def record(
    output: str | Path,
    mic_device: int | str | None = None,
    system_device: int | str | None = None,
    duration: float | None = None,
    samplerate: int = 16000,
) -> Path:
    """录音到 WAV。给了 system_device 时输出双声道：左=我，右=会议对方。"""
    sd, np = _import_audio()
    mic_frames: list = []
    sys_frames: list = []

    def make_cb(store):
        def cb(indata, frames, time_info, status):  # noqa: ANN001
            if status:
                print(f"[TeMates] 录音状态：{status}")
            store.append(indata.copy())

        return cb

    streams = [
        sd.InputStream(
            device=mic_device, channels=1, samplerate=samplerate,
            dtype="int16", callback=make_cb(mic_frames),
        )
    ]
    if system_device is not None:
        streams.append(
            sd.InputStream(
                device=system_device, channels=1, samplerate=samplerate,
                dtype="int16", callback=make_cb(sys_frames),
            )
        )
    print("[TeMates] 录音中…按 Ctrl+C 停止。" + (f"（{duration:.0f} 秒后自动停止）" if duration else ""))
    started = time.time()
    try:
        for stream in streams:
            stream.start()
        while duration is None or time.time() - started < duration:
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\n[TeMates] 停止录音。")
    finally:
        for stream in streams:
            stream.stop()
            stream.close()

    mic = np.concatenate(mic_frames) if mic_frames else np.zeros((0, 1), dtype="int16")
    if system_device is not None:
        sys_audio = np.concatenate(sys_frames) if sys_frames else np.zeros((0, 1), dtype="int16")
        length = max(len(mic), len(sys_audio))
        stereo = np.zeros((length, 2), dtype="int16")
        stereo[: len(mic), 0] = mic[:, 0]
        stereo[: len(sys_audio), 1] = sys_audio[:, 0]
        data, channels = stereo.tobytes(), 2
    else:
        data, channels = mic.tobytes(), 1

    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(data)
    print(f"[TeMates] 已保存 {out}（{len(data) / 2 / channels / samplerate:.1f} 秒）")
    return out
