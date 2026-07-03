# SpriteForge

프롬프트 (+참조 이미지, +포즈 스케치) → 스프라이트 시트 PNG 자동 생성 도구.
ComfyUI 서버는 생성할 때만 자동 기동되고 끝나면 자동 종료된다 (VRAM 반환).

## 요구 사항
- ComfyUI가 `~/ComfyUI`에 설치 (venv 포함), 체크포인트: pixelArtDiffusionXL_spriteShaper 등
- Python 패키지: `pillow numpy scipy gradio` (rembg는 현재 미사용)

## GUI

```bash
python3 -m gui.app        # http://127.0.0.1:7860
```

1. **1단계 탭**: 스타일(도트/일러스트) 선택 → 캐릭터 묘사 입력 → 참조 캐릭터 생성
2. **2단계 탭**: 참조 경로가 자동 입력됨 → (선택) 포즈 스케치 업로드 → 시트 생성
   → 잘못 검출된 셀은 체크 해제 후 "재조립" → PNG 다운로드
3. 작업 끝나면 "서버 종료" 버튼 (GUI 닫아도 자동 종료됨)

## CLI

```bash
# 시트 바로 생성
python3 -m core.pipeline "chibi knight, blue armor" --size 32

# 2단계 워크플로: 참조 캐릭터 → 정체성 유지 시트
python3 -m core.pipeline "green slime with wizard hat" --single --seed 7
python3 -m core.pipeline "green slime with wizard hat" --ref outputs/green_slime_with_wizard_char.png

# 포즈 스케치 지정 (참조와 동시 사용 가능)
python3 -m core.pipeline "chibi knight" --pose sketch.png --ref ref.png
```

주요 옵션: `--size 32|48|64…` `--colors 32` `--seed N` `--ref-weight 0.4`
`--pose-strength 0.7` `--grid 2x2`(자동 검출 대신 균등 분할) `--keep-alive`(서버 유지)
`--checkpoint <파일명>` `--raw-prompt`(프롬프트 틀 미적용)

## 일괄 생성

```bash
python3 -m core.batch jobs.txt    # 줄당 subject 하나
python3 -m core.batch jobs.json   # 작업별 옵션 (core/batch.py 상단 참고)
```

서버는 한 번만 기동해 전 작업을 처리하고 종료. 개별 실패는 건너뛰고
`outputs/batch_*.json` 매니페스트에 성공/실패가 기록된다.

## 알아두면 좋은 것
- 모든 출력 PNG 옆에 재현용 메타 JSON(시드·프롬프트·파라미터)이 저장된다.
  마음에 든 결과는 그 시드로 재생성·변형 가능.
- 포즈 스케치는 **캐릭터 체형대로** 그릴 것 — 스케치 비율이 실루엣을 지배한다.
- 참조 강도(ref-weight)는 0.4 기본. 정체성을 더 조이려면 0.5, 포즈 다양성은 0.3.
- 스프라이트는 전 셀 동일 배율 + 바닥 정렬 — 게임 프레임 전환 시 크기가 튀지 않는다.
- 터치업은 Aseprite에서 시트 PNG를 직접 열어서 (양자화된 팔레트 유지 권장).
