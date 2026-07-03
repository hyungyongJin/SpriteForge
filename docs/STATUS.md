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
- 단계: MVP ① 관통 완료 (2026-07-03) — `python3 -m core.pipeline "<subject>" --size 32`
- 확인된 사실: 프롬프트로 "2x2 grid" 지시해도 모델이 불규칙 다포즈 시트를 냄 → 균등 분할이 캐릭터를 자름. **MVP ②(그리드 자동 검출·정렬)가 곧바로 필수**
- 개선 메모: 양자화가 셀별 개별 팔레트(시트 전체 색수 32 초과) → 시트 공유 팔레트로 변경 필요. 출력 파일명에 쉼표 들어감
- 다음: MVP ② — 바운딩박스 기반 캐릭터 검출 → 균일 셀 정렬 (연결 성분 분석, rembg 알파 활용)

## 검증된 사전 지식 (ProjectD에서 이관, 2026-07-02 파일럿)
- pixelArtDiffusionXL_spriteShaper txt2img 4방향 단일시트: 성공. 이미지 내 일관성 양호, 13s/배치(1024x512 x2, 4070 Ti)
- 남은 과제였던 것: 그리드 정렬 불균일(→ 이 도구의 핵심 개발분), 기존 캐릭터 정체성 매칭(→ IPAdapter)
- OpenPose는 치비·동물에 불안정 → scribble/lineart 채택
- LTX(영상)로 턴어라운드 만들지 말 것 — 일관성 붕괴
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
- [ ] ② 그리드 자동 정렬 고도화 (바운딩박스 검출 → 중심 정렬 → 균일 셀)
- [ ] ③ IPAdapter 참조 이미지 슬롯
- [ ] ④ scribble 포즈 스케치 슬롯
### 이후
- [ ] Gradio GUI (코어 안정화 후)
- [ ] 일괄 큐잉 (프롬프트 목록 → 배치 생성)
- [ ] Godot .tres 익스포트 (sprite_pipeline.py 이식)
- [ ] 타일셋·아이콘 모드 (확장)
