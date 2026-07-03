# SpriteForge

프롬프트 (+참조 이미지, +포즈 스케치) → 스프라이트 시트 PNG 자동 생성 도구.
ComfyUI 서버는 생성할 때만 자동 기동되고 끝나면 자동 종료된다 (VRAM 반환).

## 요구 사항
- ComfyUI가 `~/ComfyUI`에 설치 (venv 포함), 체크포인트: pixelArtDiffusionXL_spriteShaper 등
- Python 패키지: `pillow numpy scipy gradio` (rembg는 현재 미사용)

## GUI

```bash
./spriteforge.sh          # 또는 python3 -m gui.app
```

실행하면 로컬 웹서버(http://127.0.0.1:7860)가 뜨고 기본 브라우저 창이
자동으로 열린다 (Gradio는 웹 UI — 별도 창이 아니라 브라우저 탭).
자동으로 안 열리면 주소를 직접 열면 된다. WSL에서 Windows 브라우저
자동 실행을 원하면 `sudo apt install wslu` (wslview) 설치.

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

## Godot 익스포트

```bash
python3 -m core.pipeline "chibi knight" --godot          # 시트와 함께 .tres 생성
python3 -m core.godot_export outputs/fox_32px.png \
    --anims idle_front,idle_back,idle_right,idle_left --fps 6
```

시트 1장 + AtlasTexture 참조 구조의 SpriteFrames(.tres)가 PNG 옆에 생성된다.
PNG와 .tres를 Godot 프로젝트의 `assets/sprites/`(변경: `--res-dir`)에 복사하면
AnimatedSprite2D에서 바로 사용 가능. 행 하나가 애니메이션 하나(빈 셀 자동 제외),
이름 미지정 시 row_0, row_1…. GUI에서는 "Godot .tres도 생성" 체크박스.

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
