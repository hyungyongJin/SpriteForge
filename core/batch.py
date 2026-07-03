"""일괄 큐잉: 작업 목록 파일 → 연속 생성 (서버 1회 기동, 끝나면 셧다운).

사용 예:
    python3 -m core.batch jobs.txt          # 줄당 subject 하나 (전부 기본 옵션)
    python3 -m core.batch jobs.json         # 작업별 옵션 지정

jobs.json 예:
[
  {"subject": "chibi knight, blue armor", "size": 32, "seed": 42},
  {"subject": "green slime", "single": true},
  {"subject": "green slime sheet", "ref": "outputs/green_slime_char.png", "size": 48}
]
지원 키: subject(필수), size, colors, grid, seed, checkpoint, raw_prompt,
        single, ref, ref_weight, pose, pose_strength
"""
import argparse
import json
import sys
import time
from pathlib import Path

from . import pipeline, server

OUTPUT_DIR = pipeline.OUTPUT_DIR

JOB_KEYS = {"subject", "size", "colors", "grid", "seed", "checkpoint",
            "raw_prompt", "single", "ref", "ref_weight", "pose",
            "pose_strength", "godot", "bg"}
DEFAULTS = {"size": 32, "colors": 32, "grid": None, "seed": None,
            "checkpoint": None, "raw_prompt": False, "single": False,
            "ref": None, "ref_weight": 0.4, "pose": None,
            "pose_strength": 0.7, "godot": False, "bg": "magenta"}


def load_jobs(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        jobs = json.loads(text)
        if not isinstance(jobs, list):
            sys.exit("jobs.json은 리스트여야 합니다")
        for i, job in enumerate(jobs):
            if "subject" not in job:
                sys.exit(f"작업 {i}: subject 누락")
            unknown = set(job) - JOB_KEYS
            if unknown:
                sys.exit(f"작업 {i}: 알 수 없는 키 {unknown} (지원: {sorted(JOB_KEYS)})")
        return jobs
    # 텍스트: 줄당 subject, '#' 주석·빈 줄 무시
    return [{"subject": line.strip()} for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")]


def run_batch(jobs_path: str, host: str = "http://127.0.0.1:8188") -> list[dict]:
    jobs = load_jobs(Path(jobs_path))
    print(f"=== 일괄 생성: {len(jobs)}건 ===")
    results = []
    started = time.time()
    try:
        for i, job in enumerate(jobs, 1):
            params = DEFAULTS | job
            print(f"\n--- [{i}/{len(jobs)}] {params['subject']}")
            try:
                out = pipeline.run(
                    params["subject"], params["size"], params["colors"],
                    params["grid"], params["seed"], params["checkpoint"],
                    params["raw_prompt"], host, params["single"],
                    params["ref"], params["ref_weight"], params["pose"],
                    params["pose_strength"], keep_alive=True,
                    godot=params["godot"], bg=params["bg"])
                results.append({"job": job, "ok": True, "output": str(out)})
            except Exception as e:  # 개별 실패는 기록하고 계속
                print(f"    실패: {e}")
                results.append({"job": job, "ok": False, "error": str(e)})
    finally:
        server.shutdown()

    ok = sum(r["ok"] for r in results)
    manifest = pipeline.output_dir() / f"batch_{time.strftime('%H%M%S')}.json"
    manifest.write_text(json.dumps(
        {"jobs_file": str(jobs_path), "ok": ok, "failed": len(results) - ok,
         "elapsed_sec": round(time.time() - started, 1), "results": results},
        ensure_ascii=False, indent=1))
    print(f"\n=== 완료: 성공 {ok} / 실패 {len(results) - ok} → {manifest}")
    return results


def main():
    ap = argparse.ArgumentParser(description="작업 목록 파일 → 일괄 생성")
    ap.add_argument("jobs_file", help=".txt(줄당 subject) 또는 .json(작업별 옵션)")
    ap.add_argument("--host", default="http://127.0.0.1:8188")
    a = ap.parse_args()
    results = run_batch(a.jobs_file, a.host)
    sys.exit(0 if all(r["ok"] for r in results) else 1)


if __name__ == "__main__":
    main()
