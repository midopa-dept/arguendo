"""면접 답변 녹음(또는 영상) 하나를 받아 전달(말하기) 측정값을 낸다.

쓰는 법:
    uv run python analyze.py <녹음 파일> [--label 이름] [--frames 8]

내는 것 (out/<이름>/):
    transcript.txt   받아쓴 글(문장마다 시작 시각)
    report.md        측정값 요약(사람이 읽는 것)
    metrics.json     측정값 전체
    frames/*.jpg     영상이면 고르게 뽑은 장면(시선·자세를 눈으로 보려고)

재는 것: 전체 속도·조음 속도(음절/분), 멈춤(길이·자리), 문장 길이, 군말·흐리는 말,
음높이(중앙값·변화 폭), 소리 크기 변화, 문장 끝이 가라앉는 정도.
못 재는 것: 발음의 정확성, 시선·표정(장면 사진을 사람이 본다), 내용의 논리.

멈춤은 받아쓰기의 낱말 시각이 아니라 소리(말소리 검출기)로 잰다. 낱말 시각은 조용한 구간
둘레에서 1–2초씩 어긋나는 것을 시험 녹음으로 확인했다. 멈춤 앞뒤 낱말은 한 낱말쯤 어긋날 수 있다.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
import time
from pathlib import Path

import av
import numpy as np

# 받아쓰기 모델. 이름을 주면 처음 돌릴 때 내려받고, 폴더 경로를 주면 그 폴더에서 읽는다.
MODEL = os.environ.get("ARGUENDO_WHISPER_MODEL", "large-v3-turbo")
SR = 16000
MIN_PAUSE = 0.25

# 받아쓰기가 군말을 덜 빼먹도록 주는 앞말. 내용 낱말은 넣지 않는다.
INITIAL_PROMPT = "어, 음, 그, 저, 그러니까, 뭐랄까, 이제, 약간. 면접 답변을 들리는 그대로 받아 적습니다."

FILLERS = ["어", "음", "아", "그", "저", "저기", "뭐", "이제", "약간", "그냥", "막", "좀", "그러니까", "뭐랄까", "어떤"]
HEDGES = [
    "사실상", "것 같습니다", "것 같아요", "것 같은데", "라고 할 수 있겠습니다", "할 수 있겠습니다",
    "에 가깝습니다", "라고 생각합니다", "다고 생각합니다", "지 않을까", "일 수도", "어느 정도", "기본적으로",
    "일종의", "나름",
]


def load_audio(path: Path) -> np.ndarray:
    """소리를 16kHz 한 채널 float32 로 읽는다(영상 파일이면 소리 줄기만)."""
    container = av.open(str(path))
    stream = next(s for s in container.streams if s.type == "audio")
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SR)
    chunks = []
    for frame in container.decode(stream):
        for out in resampler.resample(frame):
            chunks.append(out.to_ndarray().reshape(-1))
    for out in resampler.resample(None) or []:
        chunks.append(out.to_ndarray().reshape(-1))
    container.close()
    if not chunks:
        raise SystemExit("소리 줄기를 읽지 못했습니다.")
    return np.concatenate(chunks).astype(np.float32)


def extract_frames(path: Path, outdir: Path, n: int) -> list[str]:
    """영상이면 고르게 n 장을 뽑는다. 소리만 있는 파일이면 빈 목록."""
    container = av.open(str(path))
    vstreams = [s for s in container.streams if s.type == "video"]
    if not vstreams or n <= 0:
        container.close()
        return []
    stream = vstreams[0]
    dur = float(container.duration or 0) / 1_000_000
    if dur <= 0:
        container.close()
        return []
    outdir.mkdir(parents=True, exist_ok=True)
    saved = []
    for i in range(n):
        t = dur * (i + 0.5) / n
        try:
            container.seek(int(t * 1_000_000))
            frame = next(container.decode(stream))
        except (StopIteration, av.error.FFmpegError):
            continue
        img = frame.to_image()
        img.thumbnail((1280, 1280))
        name = outdir / f"frame-{i + 1:02d}-{int(t):04d}s.jpg"
        img.save(name, quality=85)
        saved.append(str(name))
    container.close()
    return saved


def syllables(text: str) -> int:
    """한글 음절 수. 숫자·영문은 글자 수의 절반쯤으로 어림한다."""
    hangul = len(re.findall(r"[가-힣]", text))
    other = len(re.findall(r"[A-Za-z0-9]", text))
    return hangul + math.ceil(other / 2)


def speech_chunks(audio: np.ndarray) -> tuple[list[tuple[float, float]], dict]:
    """말소리가 있는 구간(초). 사이의 빈 곳이 멈춤이다.

    경계는 소리 크기로 잡는다(말소리 수준보다 25dB 낮으면 조용한 것으로 본다. 유창성 연구에서 흔히 쓰는 선).
    말소리 검출기는 '이 소리가 말인가'를 가리는 데만 쓴다. 검출기 혼자서는 문장 첫 낱말을 놓쳐
    멈춤을 0.6–0.8초 길게 잰다는 것을 시험 녹음으로 확인했다. 숨소리·잡음만 있는 구간은 멈춤에 넣는다.
    """
    import parselmouth
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    vad = [(t["start"] / SR, t["end"] / SR)
           for t in get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=100, speech_pad_ms=0))]
    snd = parselmouth.Sound(audio.astype(np.float64), sampling_frequency=SR)
    inten = snd.to_intensity(time_step=0.01, minimum_pitch=100)
    db, t = inten.values[0], inten.xs()
    in_vad = np.zeros(len(t), dtype=bool)
    for s, e in vad:
        in_vad |= (t >= s) & (t <= e)
    if in_vad.sum() < 20:
        return [], {}
    ref = float(np.percentile(db[in_vad], 90))
    floor = float(np.percentile(db, 5))
    thr = ref - 25
    noisy = floor > thr - 3
    if noisy:
        thr = floor + 6
    loud = db >= thr
    runs, i, n = [], 0, len(t)
    while i < n:
        if loud[i]:
            j = i
            while j < n and loud[j]:
                j += 1
            if t[j - 1] - t[i] >= 0.06:
                runs.append((float(t[i]), float(t[j - 1])))
            i = j
        else:
            i += 1
    # 말소리 검출기와 겹치는 구간만 말로 친다(숨소리·딸깍 소리 제외).
    kept = [r for r in runs if any(r[0] <= e + 0.15 and r[1] >= s - 0.15 for s, e in vad)]
    merged: list[tuple[float, float]] = []
    for s, e in kept:
        if merged and s - merged[-1][1] < MIN_PAUSE:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    info = {"speech_level_db": round(ref, 1), "noise_floor_db": round(floor, 1), "snr_db": round(ref - floor, 1),
            "noisy_recording": bool(noisy)}
    return merged, info


def transcribe(audio: np.ndarray):
    from faster_whisper import WhisperModel

    model = WhisperModel(MODEL, device="cpu", compute_type="int8", local_files_only=Path(MODEL).is_dir())
    segments, info = model.transcribe(
        audio,
        language="ko",
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300},
        condition_on_previous_text=False,
        initial_prompt=INITIAL_PROMPT,
        beam_size=5,
    )
    words = []
    for seg in segments:
        for w in seg.words or []:
            token = w.word.strip()
            if token:
                words.append({"w": token, "s": float(w.start), "e": float(w.end), "p": float(w.probability)})
    return words, info


def split_sentences(words: list[dict], pauses: list[dict]) -> list[dict]:
    """낱말 줄을 문장으로 묶는다. 마침표·물음표가 붙은 낱말에서 끊고, 1.5초 넘는 멈춤에서도 끊는다."""
    long_after = {p["before_i"] for p in pauses if p["len"] >= 1.5}
    sents, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        ends = bool(re.search(r"[.?!]$", w["w"]))
        last = i + 1 == len(words)
        if ends or last or i in long_after:
            text = " ".join(x["w"] for x in cur)
            sents.append({"text": text, "s": cur[0]["s"], "e": cur[-1]["e"], "n_words": len(cur), "syll": syllables(text)})
            cur = []
    return sents


def find_pauses(chunks: list[tuple[float, float]], words: list[dict]) -> list[dict]:
    pauses = []
    mids = [(w["s"] + w["e"]) / 2 for w in words]
    for (a_s, a_e), (b_s, b_e) in zip(chunks, chunks[1:]):
        length = b_s - a_e
        if length < MIN_PAUSE:
            continue
        mid = (a_e + b_s) / 2
        before_i = max((i for i, m in enumerate(mids) if m < mid), default=0)
        after_i = min(before_i + 1, len(words) - 1)
        bw = words[before_i]["w"]
        pauses.append({"at": round(a_e, 2), "len": round(length, 2), "before": bw, "after": words[after_i]["w"],
                       "before_i": before_i, "mid_sentence": not bool(re.search(r"[.?!]$", bw))})
    return pauses


def pitch_and_loudness(audio: np.ndarray, sents: list[dict], chunks: list[tuple[float, float]]) -> dict:
    import parselmouth

    snd = parselmouth.Sound(audio.astype(np.float64), sampling_frequency=SR)
    pitch = snd.to_pitch(time_step=0.01, pitch_floor=70, pitch_ceiling=400)
    f0 = pitch.selected_array["frequency"]
    times = pitch.xs()
    voiced = f0 > 0
    if voiced.sum() < 50:
        return {"note": "목소리가 잡힌 구간이 너무 짧아 음높이를 재지 못했습니다."}
    out: dict = {}
    v = f0[voiced]
    med = float(np.median(v))
    semis = 12 * np.log2(v / med)
    out["f0_median_hz"] = round(med, 1)
    out["f0_p10_hz"] = round(float(np.percentile(v, 10)), 1)
    out["f0_p90_hz"] = round(float(np.percentile(v, 90)), 1)
    out["f0_sd_semitones"] = round(float(np.std(semis)), 2)
    out["f0_range_p10_p90_semitones"] = round(float(np.percentile(semis, 90) - np.percentile(semis, 10)), 2)

    intensity = snd.to_intensity(time_step=0.01, minimum_pitch=70)
    db = intensity.values[0]
    it = intensity.xs()
    in_speech = np.zeros(len(it), dtype=bool)
    for s, e in chunks:
        in_speech |= (it >= s) & (it <= e)
    if in_speech.sum() > 20:
        out["loudness_sd_db"] = round(float(np.std(db[in_speech])), 2)

    # 문장 끝이 가라앉는 정도: 문장 안 말소리 구간의 마지막 0.6초와 문장 전체를 견준다.
    drops_db, drops_st, rises, faded = [], [], 0, []
    for s in sents:
        if s["e"] - s["s"] < 2.0:
            continue
        idx = np.where(in_speech & (it >= s["s"]) & (it <= s["e"] + 0.3))[0]
        if len(idx) < 120:
            continue
        tail = idx[-60:]
        d_db = float(np.mean(db[tail]) - np.mean(db[idx]))
        drops_db.append(d_db)
        if d_db < -6:
            faded.append(s["text"][-18:])
        t0, t1 = it[tail[0]], it[tail[-1]]
        pw = voiced & (times >= s["s"]) & (times <= s["e"] + 0.3)
        pt = voiced & (times >= t0) & (times <= t1)
        if pw.sum() >= 20 and pt.sum() >= 8:
            d = float(12 * np.log2(np.median(f0[pt]) / np.median(f0[pw])))
            drops_st.append(d)
            if d > 1.5:
                rises += 1
    if drops_db:
        out["sentence_end_loudness_change_db_mean"] = round(statistics.mean(drops_db), 2)
        out["sentence_end_faded_count"] = len(faded)
        out["sentence_end_faded_examples"] = faded[:6]
    if drops_st:
        out["sentence_end_pitch_change_semitones_mean"] = round(statistics.mean(drops_st), 2)
        out["sentence_end_rising_count"] = rises
    out["sentences_measured_for_endings"] = len(drops_db)
    return out


def count_terms(text: str, terms: list[str], whole_word: bool) -> dict:
    found = {}
    for t in terms:
        if whole_word:
            n = len(re.findall(rf"(?<![가-힣]){re.escape(t)}(?![가-힣])", text))
        else:
            n = text.count(t)
        if n:
            found[t] = n
    return found


def first_20s_ratio(words: list[dict], chunks: list[tuple[float, float]], syll: int, span: float) -> float | None:
    """처음 20초의 속도 ÷ 전체 속도. 긴장하면 처음에 빨라지는지 본다. 1분이 안 되는 녹음은 재지 않는다."""
    if span < 60:
        return None
    start = chunks[0][0]
    early = sum(syllables(w["w"]) for w in words if (w["s"] + w["e"]) / 2 <= start + 20)
    return round((early / 20) / (syll / span), 2)


def fmt_t(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--label", default=None)
    ap.add_argument("--frames", type=int, default=8)
    args = ap.parse_args()

    src = Path(args.path)
    if not src.exists():
        raise SystemExit(f"파일이 없습니다: {src}")
    label = args.label or src.stem
    outdir = Path(__file__).parent / "out" / label
    outdir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    audio = load_audio(src)
    total = len(audio) / SR
    frames = extract_frames(src, outdir / "frames", args.frames)
    chunks, rec_info = speech_chunks(audio)
    words, _info = transcribe(audio)
    if not words or not chunks:
        raise SystemExit("말소리를 받아쓰지 못했습니다.")

    pauses = find_pauses(chunks, words)
    sents = split_sentences(words, pauses)

    span = chunks[-1][1] - chunks[0][0]
    pause_total = sum(p["len"] for p in pauses)
    phonation = max(span - pause_total, 1e-6)
    full_text = " ".join(w["w"] for w in words)
    syll = syllables(full_text)

    sent_rates = []
    for s in sents:
        d = max(s["e"] - s["s"], 1e-6)
        s["dur"] = round(d, 2)
        s["rate_spm"] = round(s["syll"] / d * 60) if d >= 1.5 else None
        if s["rate_spm"]:
            sent_rates.append(s["rate_spm"])

    fillers = count_terms(full_text, FILLERS, whole_word=True)
    hedges = count_terms(full_text, HEDGES, whole_word=False)
    low_conf = [w for w in words if w["p"] < 0.5]

    def n_between(lo: float, hi: float) -> int:
        return sum(1 for p in pauses if lo <= p["len"] < hi)

    metrics = {
        "file": src.name,
        "audio_seconds": round(total, 1),
        "speech_seconds": round(span, 1),
        "syllables": syll,
        "words": len(words),
        "rate_overall_spm": round(syll / span * 60),
        "rate_articulation_spm": round(syll / phonation * 60),
        "pause_ratio": round(pause_total / span, 3),
        "pauses_025_05": n_between(MIN_PAUSE, 0.5),
        "pauses_05_10": n_between(0.5, 1.0),
        "pauses_10_20": n_between(1.0, 2.0),
        "pauses_over_20": n_between(2.0, 1e9),
        "pause_longest": max((p["len"] for p in pauses), default=0),
        "mid_sentence_pauses_over_10": sum(1 for p in pauses if p["len"] >= 1.0 and p["mid_sentence"]),
        "sentences": len(sents),
        "sentence_syllables_mean": round(statistics.mean(s["syll"] for s in sents), 1),
        "sentence_syllables_max": max(s["syll"] for s in sents),
        "sentences_over_80_syllables": sum(1 for s in sents if s["syll"] > 80),
        "sentence_rate_spm_min": min(sent_rates) if sent_rates else None,
        "sentence_rate_spm_max": max(sent_rates) if sent_rates else None,
        "fillers": fillers,
        "fillers_per_min": round(sum(fillers.values()) / span * 60, 1),
        "hedges": hedges,
        "low_confidence_words": len(low_conf),
        "voice": pitch_and_loudness(audio, sents, chunks),
        "recording": rec_info,
        "first_20s_rate_ratio": first_20s_ratio(words, chunks, syll, span),
        "frames": frames,
        "elapsed_seconds": round(time.time() - t0, 1),
    }

    (outdir / "metrics.json").write_text(
        json.dumps({"metrics": metrics, "sentences": sents, "pauses": pauses, "speech_chunks": chunks, "words": words},
                   ensure_ascii=False, indent=1))
    (outdir / "transcript.txt").write_text("\n".join(f"[{fmt_t(s['s'])}] {s['text']}" for s in sents) + "\n")

    v = metrics["voice"]
    lines = [
        f"# 말하기 측정: {label}", "",
        f"- 녹음 길이 {metrics['audio_seconds']}초, 말한 구간 {metrics['speech_seconds']}초, {syll}음절, 문장 {len(sents)}개",
        f"- 전체 속도 {metrics['rate_overall_spm']}음절/분, 멈춤을 뺀 속도 {metrics['rate_articulation_spm']}음절/분",
        f"- 멈춤 비율 {metrics['pause_ratio'] * 100:.0f}%. 0.25–0.5초 {metrics['pauses_025_05']}번, 0.5–1초 {metrics['pauses_05_10']}번,"
        f" 1–2초 {metrics['pauses_10_20']}번, 2초 이상 {metrics['pauses_over_20']}번, 가장 긴 멈춤 {metrics['pause_longest']}초"
        f" (문장 중간의 1초 이상 {metrics['mid_sentence_pauses_over_10']}번)",
        f"- 문장 길이 평균 {metrics['sentence_syllables_mean']}음절, 가장 긴 문장 {metrics['sentence_syllables_max']}음절, 80음절 넘는 문장 {metrics['sentences_over_80_syllables']}개",
        f"- 문장별 속도 {metrics['sentence_rate_spm_min']}–{metrics['sentence_rate_spm_max']}음절/분,"
        f" 처음 20초 속도 ÷ 전체 속도 {metrics['first_20s_rate_ratio']}",
        f"- 녹음 상태: 말소리와 바닥 잡음의 차이 {rec_info.get('snr_db')}dB" + (" (잡음이 많아 멈춤 측정이 덜 정확함)" if rec_info.get("noisy_recording") else ""),
        f"- 군말 {fillers or '없음(받아쓰기가 빼먹었을 수 있음)'} · 분당 {metrics['fillers_per_min']}번",
        f"- 흐리는 말 {hedges or '없음'}",
        f"- 받아쓰기가 자신 없어 한 낱말 {len(low_conf)}개: {' '.join(w['w'] for w in low_conf[:20])}",
    ]
    if "f0_median_hz" in v:
        lines += [
            f"- 음높이 중앙값 {v['f0_median_hz']}Hz (10–90% 구간 {v['f0_p10_hz']}–{v['f0_p90_hz']}Hz), 변화 폭 표준편차 {v['f0_sd_semitones']}반음, 10–90% 폭 {v['f0_range_p10_p90_semitones']}반음",
            f"- 소리 크기 변화 표준편차 {v.get('loudness_sd_db')}dB",
            f"- 문장 끝: 크기 변화 평균 {v.get('sentence_end_loudness_change_db_mean')}dB, 끝이 6dB 넘게 가라앉은 문장 {v.get('sentence_end_faded_count')}개 {v.get('sentence_end_faded_examples') or ''},"
            f" 끝 음높이 변화 평균 {v.get('sentence_end_pitch_change_semitones_mean')}반음, 끝을 올린 문장 {v.get('sentence_end_rising_count')}개"
            f" (잰 문장 {v.get('sentences_measured_for_endings')}개)",
        ]
    else:
        lines.append(f"- 음높이: {v.get('note')}")
    lines += ["", "## 긴 멈춤(0.7초 이상)", ""]
    long_gaps = [p for p in pauses if p["len"] >= 0.7]
    lines += [f"- {fmt_t(p['at'])} {p['len']}초 — \"{p['before']}\" 뒤, \"{p['after']}\" 앞" + (" (문장 중간)" if p["mid_sentence"] else "")
              for p in long_gaps] or ["- 없음"]
    lines += ["", "## 문장별", "", "| 시작 | 길이(초) | 음절 | 속도(음절/분) | 문장 |", "|---|---|---|---|---|"]
    lines += [f"| {fmt_t(s['s'])} | {s['dur']} | {s['syll']} | {s['rate_spm'] or '-'} | {s['text']} |" for s in sents]
    if frames:
        lines += ["", "## 장면 사진", ""] + [f"- {f}" for f in frames]
    (outdir / "report.md").write_text("\n".join(lines) + "\n")
    from review import render  # 복기용 글(멈춘 자리를 표시한 받아쓰기)
    (outdir / "복기.md").write_text(
        render(label, {"metrics": metrics, "sentences": sents, "pauses": pauses, "words": words}))
    print(outdir / "report.md")
    print(json.dumps({k: metrics[k] for k in ("audio_seconds", "rate_overall_spm", "rate_articulation_spm", "pause_ratio",
                                               "sentences", "elapsed_seconds")}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
