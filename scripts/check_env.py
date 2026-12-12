"""Check local tools, Python packages, and companion AI skills for travel-beat-sync-video."""
import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path


def check_cmd(name: str) -> bool:
    return shutil.which(name) is not None


def check_py(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def find_skill_dirs() -> list[Path]:
    home = Path.home()
    candidates = [
        home / ".agents" / "skills",
        home / ".codex" / "skills",
        home / ".claude" / "skills",
        home / ".gemini" / "antigravity" / "skills",
    ]
    # Also scan T3 Code Antigravity skills if present
    t3_ag = home / ".t3" / "userdata" / "providers" / "antigravity"
    if t3_ag.exists():
        for p in t3_ag.glob("*/config/skills"):
            candidates.append(p)
    return [c for c in candidates if c.exists()]


def has_skill(skill_name: str, dirs: list[Path]) -> bool:
    return any((d / skill_name / "SKILL.md").exists() for d in dirs)


def main():
    p = argparse.ArgumentParser(description="Verify travel-beat-sync-video environment and companion skills.")
    p.add_argument("--json", action="store_true", help="Output JSON for AI agent consumption")
    args = p.parse_args()

    skill_dirs = find_skill_dirs()
    result = {
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "python_ok": sys.version_info >= (3, 11),
        "cli": {
            "ffmpeg": check_cmd("ffmpeg"),
            "ffprobe": check_cmd("ffprobe"),
            "yt-dlp": check_cmd("yt-dlp"),
            "node": check_cmd("node"),
            "npx": check_cmd("npx"),
            "hyperframes": check_cmd("hyperframes"),
            "remotion": check_cmd("remotion"),
        },
        "python_packages": {
            "librosa": check_py("librosa"),
            "numpy": check_py("numpy"),
            "scipy": check_py("scipy"),
            "PIL (pillow)": check_py("PIL"),
            "cv2 (opencv-python)": check_py("cv2"),
            "scenedetect": check_py("scenedetect"),
            "faster_whisper": check_py("faster_whisper"),
            "whisper (openai-whisper)": check_py("whisper"),
            "ultralytics (AI glow VFX)": check_py("ultralytics"),
            "torch": check_py("torch"),
        },
        "companion_skills": {
            "travel-beat-sync-video": has_skill("travel-beat-sync-video", skill_dirs),
            "hyperframes": has_skill("hyperframes", skill_dirs),
            "remotion-best-practices": has_skill("remotion-best-practices", skill_dirs),
        },
        "detected_skill_dirs": [str(d) for d in skill_dirs],
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    print("=== travel-beat-sync-video 環境與配套技能檢測 ===")
    print(f"Python: {result['python']} ({'OK' if result['python_ok'] else 'NEED >= 3.11'})")
    print("\n[1] 系統與 CLI 工具")
    for k, ok in result["cli"].items():
        print(f"  {'[OK]' if ok else '[MISSING]'} {k}")
    print("\n[2] Python 套件")
    for k, ok in result["python_packages"].items():
        print(f"  {'[OK]' if ok else '[MISSING]'} {k}")
    print("\n[3] AI Agent 技能目錄與配套 Skills")
    for k, ok in result["companion_skills"].items():
        print(f"  {'[OK]' if ok else '[MISSING]'} {k}")

    missing_py = []
    if not result["python_packages"]["librosa"]:
        missing_py.append("librosa")
    if not result["python_packages"]["cv2 (opencv-python)"]:
        missing_py.append("opencv-python")
    if not result["python_packages"]["PIL (pillow)"]:
        missing_py.append("pillow")
    if not result["python_packages"]["scenedetect"]:
        missing_py.append("scenedetect[opencv]")
    if not (result["python_packages"]["faster_whisper"] or result["python_packages"]["whisper (openai-whisper)"]):
        missing_py.append("faster-whisper")
    if not result["python_packages"]["ultralytics (AI glow VFX)"]:
        missing_py.append("ultralytics")
    if not result["cli"]["yt-dlp"]:
        missing_py.append("yt-dlp")

    print("\n[建議補裝指令]")
    if missing_py:
        print("  pip install " + " ".join(missing_py))
    if not result["cli"]["ffmpeg"]:
        print("  winget install Gyan.FFmpeg   # macOS: brew install ffmpeg")
    if not result["companion_skills"]["hyperframes"]:
        print("  npm install -g hyperframes && npx skills add heygen-com/hyperframes")
    if not result["companion_skills"]["remotion-best-practices"]:
        print("  npm install -g @remotion/cli && npx skills add remotion-dev/skills")
    if not missing_py and result["cli"]["ffmpeg"] and all(result["companion_skills"].values()):
        print("  全部必備與進階元件皆已就緒！")


if __name__ == "__main__":
    main()
