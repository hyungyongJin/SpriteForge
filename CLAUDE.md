# SpriteForge 프로젝트 설정

스프라이트 시트 자동 생성 GUI 도구 — 다음 게임 프로젝트의 에셋 선제작을 위한 선행 프로젝트.
프롬프트 (+참조이미지 선택, +포즈 스케치 선택) → ComfyUI → 후처리 → 스프라이트 시트.

### 세션 시작 흐름 (이것만 한다)
1. `docs/STATUS.md` 읽기 — 유일한 필수 파일
2. `git status --short` — 미커밋 있으면 즉시 커밋 (diff 내용 읽기 금지)
3. 보고 수신 → STATUS.md 업데이트

### 토큰 절약 (★ 엄수 — ProjectD 교훈)
- **이미지 Read는 최후 수단** — 크기·투명도·색수·그리드 정렬은 Python 수치 검증으로
- 여러 이미지는 컨택트 시트 1장으로 합쳐 확인, 확인 전 512px 이하 축소
- 수정→확인 루프 금지: 수정을 모아 최종 1회만 시각 확인
- ComfyUI 생성은 개별 MCP 호출 대신 **스크립트 일괄 큐잉** (도구 자체가 API 직접 호출)
- 탐색적 파일 읽기 금지 — 지시에 명시된 파일만
- 큰 작업 완료 후 `/clear`, 진행 중 `/compact`

### 설계 고정 사항 (변경 시 사용자 합의 필요)
- **GUI: Gradio** (얇게), **코어: 파이썬 CLI 겸용** — GUI 없이도 일괄 실행 가능해야 함
- **OpenPose 제외** — 치비/동물 체형에 불안정. 포즈 입력은 ProMax ControlNet의 scribble/lineart
- **참조 이미지 = IPAdapter** (ip-adapter_sdxl.bin + ViT-bigG 설치돼 있음, /models API에 안 잡혀도 존재함)
- **Aseprite는 파이프라인에서 제외** — 수동 터치업 전용. 양자화·다운스케일은 PIL
- 픽셀아트는 1024px 생성 후 다운스케일 + 팔레트 양자화
- ComfyUI: localhost:8188, 체크포인트 pixelArtDiffusionXL_spriteShaper(1순위)·2D_Pixel_Sprites·Illustrious-XL

### 모델 선택 기준
| 작업 유형 | 모델 |
|---------|------|
| 문서 작성·리서치·경량 분석 | **Haiku** |
| 코딩·디버깅·구현 | **Sonnet** |
| 아키텍처 결정·복잡한 설계 검토 | **Opus** |
