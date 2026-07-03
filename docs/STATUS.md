# SpriteForge STATUS

## 목표
프롬프트 + 참조이미지(선택) + 포즈 스케치(선택) → 스프라이트 시트가 나오는 GUI 도구.
사용자가 Claude 없이 수동으로 뽑을 수 있어야 함 (토큰 절약 + 에셋 선제작 워크플로).

## 파이프라인 설계
```
프롬프트 (+IPAdapter 참조 / +scribble 스케치)
 → ComfyUI API(8188): 1024px 단일 이미지에 4방향 시트 생성 (이미지 내 일관성 활용)
 → 배경 제거 (rembg)
 → 그리드 자동 분할 + 중심 정렬   ← 핵심 신규 개발분 (파일럿 A의 미해결 과제)
 → 다운스케일 + 팔레트 양자화 (PIL, 목표 규격은 실행 시 지정: 32x32 등)
 → 시트 조립 + 미리보기 → PNG (+옵션: Godot .tres — ProjectD tools/sprite_pipeline.py 이식)
```

## 현재 상태
- 단계: MVP ② 완료 (2026-07-03) — `python3 -m core.pipeline "<subject>" --size 32`
- **배경 제거는 크로마키 방식 채택** (rembg 대체): 프롬프트에 flat magenta background 지시 → 테두리 최빈색 추정 + tol=40 + 가장자리 flood-fill. rembg는 단색 배경 시트에서 전체를 배경으로 오판(알파 127px 실측) → `remove_background_rembg`로 남겨두고 미사용
- 스프라이트 자동 검출: 알파 연결성분 + 팽창(merge_dist=0.006) 병합 → 행 우선 정렬. 7/7 검출 성공. 균등 분할은 `--grid 2x2` 폴백
- 알려진 한계: 원본에서 서로 맞닿게 그려진 캐릭터는 1개로 병합됨 (분리 불가, 빈도 낮음)
- ComfyUI 캐시 함정: 동일 seed 재실행 시 outputs 빔 → filename_prefix 타임스탬프로 무효화 처리함
- MVP ③ 완료 (2026-07-03): 2단계 워크플로 검증 — `--single`(정면 idle 참조 생성) → `--ref <경로>`(IPAdapter 정체성 주입 시트)
  - **ref_weight 기본 0.4 (linear)**: 0.7은 참조의 단일 캐릭터 구도가 시트 구도를 덮어씀(1덩어리). 0.4에서 6포즈 전부 정체성 유지 확인(슬라임+마법사모자). start_at 0.25나 style transfer는 포즈 수는 늘지만 정체성 일관성 저하
  - IPAdapterAdvanced + ip-adapter_sdxl.bin + ViT-bigG 조합 동작 확인
- MVP ④ 완료 (2026-07-03): `--pose <스케치> [--pose-strength 0.7]` — ProMax union ControlNet(scribble 타입) 동작 확인. --ref와 동시 사용 가능
  - 합성 스케치(팔 든 치비)로 검증: 포즈 준수 확인, 정체성(--ref 병용)도 유지
  - **사용 지침: 스케치 비율이 실루엣을 지배** — 뚱뚱한 캐릭터는 스케치도 뚱뚱하게 그릴 것
- 검증 (2026-07-03): **원화 참조 → 픽셀 시트 변환 가능** — 1단계 Illustrious-XL(`--single --raw-prompt --checkpoint Illustrious-XL-v0.1.safetensors`)로 일러스트 캐릭터 생성 → 2단계 --ref로 픽셀 시트. 정체성(빨간 후드망토·갈색머리·부츠) 이전 확인
  - 부작용: 참조가 캐릭터 설정화풍이면 시트에 의상 파츠(후드·부츠 단품)가 별도 스프라이트로 섞임 → 네거티브에 "clothing parts, item chart" 추가 또는 GUI에서 셀 선택 삭제로 대응 예정
- ComfyUI 서버 수명주기 자동화 (2026-07-03): 파이프라인이 자동 기동 → 생성 → 자동 종료 (RAM/VRAM 반환). `core/server.py`, 연속 작업은 `--keep-alive`. 콜드스타트·종료 경로 모두 실측 검증
- Aseprite 연계: MCP 아님, 앱 구매 — 시트 PNG를 열어 수동 터치업 (파이프라인 밖, 기존 합의 유지)
- Gradio GUI 완성 (2026-07-03): `python3 -m gui.app` (7860) — 1단계 스타일 선택(도트/일러스트), 2단계 시트+셀 선별 재조립(배율 재계산), 서버 종료 버튼+atexit
- 품질 개선 1차 (2026-07-03, 사용자 지시 "품질 우선"):
  - `cells_to_sprites`: 전 셀 동일 배율(상대 크기 유지) + 바닥 중앙 정렬(발 고정) — 게임 프레임 일관성
  - 다운스케일 BOX(프리멀티플라이드 알파, 투명픽셀 배경색 혼입 방지) — NEAREST 대비 얇은 선 보존 실측 우위
  - 출력 PNG 옆 재현용 메타 JSON(시드·프롬프트·전체 파라미터), CLI에 시드 출력
  - 네거티브에 의상 파츠 단품 방지 문구, 소품 조각은 최근접 스프라이트에 귀속, 행 정렬 중앙값 기준
- 남은 품질 항목: 맞닿은 캐릭터 분리(워터셰드 등 — 빈도 낮아 보류), 샘플러 세팅 비교, despill(현 방식 시각 검증상 불필요)
- 일괄 큐잉 완료 (2026-07-03): `python3 -m core.batch jobs.txt|json` — 서버 1회 기동 연속 처리, 개별 실패 격리, batch_*.json 매니페스트. 참조 체이닝(1번 작업 출력 → 2번 ref) 실측 검증
- README.md 작성 (Claude 없이 단독 사용 가이드)
- Godot .tres 익스포트 완료 (2026-07-03): `core/godot_export.py` — ProjectD 이식+개선(프레임별 PNG 대신 시트 1장+AtlasTexture region). CLI `--godot`/단독 실행, batch `"godot": true`, GUI 체크박스. 행=애니메이션, 빈 셀 제외
- GUI 실행 편의: `./spriteforge.sh` 런처 + inbrowser 자동 열림 (Gradio=브라우저 UI, WSL은 wslu 설치 시 자동)
- 로드맵 MVP+이후 항목 전체 완료 — 남은 확장: 타일셋·아이콘 모드
- 크로마키 충돌 2건 해결 (2026-07-03, 엘프 메이지 실사용 보고):
  - **color bleed**: 배경색 프롬프트가 옷에도 번짐(마젠타 배경→마젠타 로브) → `negative_for_bg()`로 "{bg} clothing..." 동적 네거티브. 키 색 선택 가능(magenta/green, CLI --bg, GUI 라디오, batch "bg")
  - **페인터리 침식**: tol_loose=120이 부드러운 명암을 타고 캐릭터 내부 제거(21%→6%) → `remove_background_auto()`: 결과 비정상(불투명<8%)이면 50으로 자동 폴백
  - 반실사 원화는 "배경 유지" 스타일로 전환(캐릭터 선택창 용도, 사용자 결정) — 크로마키 미적용, atmospheric 배경
- 2단계 배경 붕괴 사건 해결 (2026-07-03, 마법사 실사용 보고 — 시트 침식+일관성 저하):
  - 원인 3중: ① 묘사 칸에 템플릿 문구 오염(single character vs 2x2 grid 충돌) → `clean_subject()` 자동 정화 ② 투명 참조 PNG를 LoadImage가 검정으로 깔아 IPAdapter가 어두운 배경 유도 → `flatten_ref()` 키 색 합성 ③ **IPAdapter가 붙으면 배경색 지시가 참조 팔레트에 밀림** — 어두운 옷 캐릭터는 magenta 지시가 회색으로 나옴. 근본 대응: 키 색을 캐릭터 팔레트와 대비되게 선택
  - `pick_bg()`: 참조 색 분포 분석해 키 색 자동 선택(GUI 기본 "auto") — 어두운·보라 계열 옷 → green (실측: magenta 8.5% 침식 vs green 43% 정상, 6포즈 일관성 확보)

## 검증된 사전 지식 (ProjectD에서 이관, 2026-07-02 파일럿)
- pixelArtDiffusionXL_spriteShaper txt2img 4방향 단일시트: 성공. 이미지 내 일관성 양호, 13s/배치(1024x512 x2, 4070 Ti)
- 남은 과제였던 것: 그리드 정렬 불균일(→ 이 도구의 핵심 개발분), 기존 캐릭터 정체성 매칭(→ IPAdapter)
- OpenPose는 치비·동물에 불안정 → scribble/lineart 채택
- Flux Kontext(이미지 편집)는 fp8 ~17GB로 4070 Ti 12GB에 빡빡 — MVP에서 제외, 필요 시 재검토

## 코드 구조 (변경 시 갱신)
```
core/   # 파이프라인 코어 (CLI 겸용)
gui/    # Gradio 앱
outputs/ # 생성 결과 (gitignore)
```

## 로드맵
### MVP
- [x] ① 프롬프트 → 시트 PNG 관통 (ComfyUI API 큐잉 + rembg + 단순 그리드 분할 + 다운스케일·양자화) — 2026-07-03
- [x] ② 그리드 자동 정렬 고도화 (크로마키 배경 제거 + 연결성분 검출 → 중심 정렬 → 균일 셀) — 2026-07-03
- [x] ③ IPAdapter 참조 이미지 슬롯 (--single → --ref 2단계 워크플로) — 2026-07-03
- [x] ④ scribble 포즈 스케치 슬롯 (--pose, ProMax union ControlNet) — 2026-07-03
### 이후
- [x] Gradio GUI (코어 안정화 후) — 2026-07-03
- [x] 일괄 큐잉 (프롬프트 목록 → 배치 생성) — 2026-07-03
- [x] Godot .tres 익스포트 (sprite_pipeline.py 이식) — 2026-07-03
- [ ] 타일셋·아이콘 모드 (확장)
