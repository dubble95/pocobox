# PocoBox 파이프라인 증분 점검 리포트 — 2026-12-17 (야간)

## 1. 요약

- 같은 날 오전 실행(`pipeline-research-2026-12-17.md`, 채택 3건·보류 8건)에 이은 증분 점검이다. 워크트리가 `origin/main`보다 2커밋 뒤처져 있어 clean 상태에서 fast-forward.sync 후(`0e28771`→`b30d5c7`) 기준선을 다시 측정했다.
- **적용한 코드 변경 없음**: 이번 실행에서 적용할 명백한 개선이 없음을 확인하고 보고한다. 기기는 이미 `b30d5c7`을 실행 중이므로 배포가 필요하지 않았다(문서 변경만 커밋).
- 오전 실행 이후 main에 반영된 `18ff223`(호출어 접두사 제거·단독 음악 명사 파싱, D17 대응)과 `b30d5c7`(긴 로컬 TTS 문장 청크 스트리밍)이 존재하며, D17은 본 실행에서 실기기 검증 후 todos.md→changelog.md로 이관했다.
- 새 후속 TODO 2건 등록: V27(ignored_speech→명령 재해석 오탐 조사), M01(pocobox-stt 메모리 증가 조사).

## 2. 기준선 (baseline `b30d5c7`, clean worktree)

| 명령/측정 | 환경 | 결과 |
| --- | --- | --- |
| 오프라인 단위 테스트 | 로컬 `.venv` | 359건 OK(skip 3) |
| 의도 데이터셋 benchmark | 로컬 | 187/187 (100.0%), 1.526ms/cmd |
| 라이브 E2E | 실기기 | 3/3 OK |
| `/health` | 실기기 | ok, local_stt/local_slm available, provider gemini(`gemini-3.1-flash-lite`), UI 289 |
| 서비스 상태 | 실기기 | voice·squeezelite·dac-autoplay·pulseaudio active, failed unit 0, uptime 3일 23시간, load 1.32, 가용 RAM 1.9GB |
| 컨테이너 | 실기기 | pocobox-stt Up 8h, pocobox-lms Up 4일 |

## 3. 관찰과 판정

| 관찰 | 측정 | 판정 |
| --- | --- | --- |
| Verification mismatch WARNING 24h 28건 | 전부 `ignored_speech(ok=False)→명령(ok=True, conf 0.90)`. telemetry 최근 2000건 중 1832건(91.6%)은 `ignored_speech→unknown` 양쪽 ok=False의 라벨 어휘 차이, 165건은 ignored→cmd. 재해석 텍스트가 ambient 대화·노래 가사(`카레랑 뭐랑 하나된 게낫네요`→`play_mix` 등) | **보류 V27**: 실제 false negative인지 오탐인지 clip별 조사를 선행. 기존 테스트가 집계·경고 동작을 명시적으로 고정(양쪽 실패 DEBUG 격하·telemetry 유지·ignored→cmd WARNING 유지)하므로 단일 실행자 변경 대상이 아님 |
| pocobox-stt RSS | 가동 8시간 시점 1.30GB(문서 ~385MB, D20 재빌드 직후 672MB) | **보류 M01**: 추이 측정·업스트림 조사 후 판단. 컨테이너 재생성은 원인 확인 후에만 |
| telemetry 저장소 | `voice_telemetry.jsonl` 4.4MB + 회전분 10MB, 회전 정상 | 현행 유지 |
| upstream 릴리스 | sherpa-onnx v2.0.4(2026-12-09) 그대로 → V22 계속 blocked. yt-dlp 2026.12.12 그대로 → D19는 오전에 paired 기각 완료. edge-tts 7.4.2(2026-11-30)는 현행 pin 7.3.1(D20 hash 고정)과 충돌 없이 승격 후보이나 hash 재고정 검증 필요 | 신규 없음 / 기존 보류 유지 |
| D17 후속 동작 | 실기기 dry-run: `포코야 베토벤 음악.`→`play_search`(Beethoven, artist), `포코야 재즈 음악`→`play_search`(Jazz, playlist) | **완료 확인**: changelog로 이관 |
| voice 24h 오류 journal | `-p err` 0건, mismatch 외 이상 없음 | 이상 없음 |

## 4. 적용 변경

없음. "이번 실행에서는 적용할 명백한 개선이 없음"으로 판정했다. 문서(todos.md/changelog.md/본 리포트)만 커밋한다.

## 5. 한계

- STT RSS 2회 표본(8시간 시점)만으로 증가 추이를 단정하지 않았다.
- mismatch 오탐 165건의 clip별 재검토는 수행하지 않았다(V27에서 수행).
- 오전 실행과 중복되는 upstream 조사는/releases 확인 범위로 한정했다.

## 6. 출처 (2026-12-17 확인)

- sherpa-onnx 릴리스: https://github.com/k2-fsa/sherpa-onnx/releases (latest v2.0.4)
- yt-dlp 릴리스: https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12
- edge-tts 릴리스: https://github.com/rany2/edge-tts/releases/tag/v7.4.2

## 7. 재현 명령

```sh
.venv/bin/python -m unittest discover -s tests -p "test_*.py"
.venv/bin/python tests/run_voice_benchmark.py
POCOBOX_LIVE=1 .venv/bin/python -m unittest tests.test_live_pocobox_e2e -v
ssh pocobox 'grep -c "Verification mismatch" <(journalctl -u pocobox-voice --since "24 hours ago" --no-pager)'
```