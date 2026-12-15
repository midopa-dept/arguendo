"""복기용 글: 받아쓴 말을 문장별로, 멈춘 자리를 표시해서 보여 준다.

쓰는 법: python review.py out/<이름>      (그 폴더의 metrics.json 을 읽어 복기.md 를 쓴다)
표시:  ·  0.25–0.5초 멈춤   /  0.5–1초 멈춤   //(초)  1초 이상 멈춤   (?) 받아쓰기가 자신 없어 한 낱말
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def fmt_t(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def mark(length: float) -> str:
    if length >= 1.0:
        return f" //({length:.1f}초)"
    if length >= 0.5:
        return " /"
    return " ·"


def render(label: str, data: dict) -> str:
    words, sents, pauses = data["words"], data["sentences"], data["pauses"]
    m = data["metrics"]
    pause_after = {p["before_i"]: p["len"] for p in pauses}
    first = words[0]["s"] if words else 0.0
    last = words[-1]["e"] if words else 0.0
    lines = [
        f"# 복기: {label}", "",
        f"녹음 {m['audio_seconds']}초 가운데 말은 {fmt_t(first)}에 시작해 {fmt_t(last)}에 끝남. "
        f"1분에 {m['rate_overall_spm']}음절.", "",
        "표시: `·` 0.25–0.5초 멈춤, `/` 0.5–1초 멈춤, `//(초)` 1초 이상 멈춤, `(?)` 받아쓰기가 자신 없어 한 낱말.",
        "시각은 녹음 파일의 재생 시각과 같다. 받아쓰기는 한두 낱말 틀릴 수 있고 \"어, 음\" 같은 군말은 빠질 수 있다.", "",
    ]
    i = 0
    for n, s in enumerate(sents, 1):
        parts = []
        for _ in range(s["n_words"]):
            w = words[i]
            text = w["w"].strip() + ("(?)" if w.get("p", 1.0) < 0.5 else "")
            if i in pause_after and _ != s["n_words"] - 1:
                text += mark(pause_after[i])
            parts.append(text)
            i += 1
        tail = pause_after.get(i - 1)
        lines.append(f"**{n}. [{fmt_t(s['s'])}–{fmt_t(s['e'])}] {s['dur']}초 · {s['syll']}음절**")
        lines.append("")
        lines.append("> " + " ".join(parts))
        lines.append("")
        if tail is not None:
            lines.append(f"(다음 문장까지 {tail:.1f}초 쉼)")
            lines.append("")
    return "\n".join(lines) + "\n"


def main() -> None:
    outdir = Path(sys.argv[1])
    data = json.loads((outdir / "metrics.json").read_text())
    (outdir / "복기.md").write_text(render(outdir.name, data))
    print(outdir / "복기.md")


if __name__ == "__main__":
    main()
