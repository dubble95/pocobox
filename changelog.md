# Changelog

PocoBox의 완료된 작업 기록입니다.

## 2026-12-06

- [x] [적용·배포, 최종 라이브 검증 미완료 2026-12-06] Squeezelite 빌드를 실기기 검증 커밋 `cc7ee7c0`(2.0.0-1612)으로 고정 — 매 배포마다 검토되지 않은 upstream HEAD를 clone해 덮어쓰는 문제를 제거. `git fetch --depth 1 origin <commit>` + `checkout --detach FETCH_HEAD` 방식은 개발 호스트에서 실제 fetch로 확인. 오프라인 235건 OK(skip 3), `sh -n` 통과, 커밋 `f06b26e` 푸시·배포 완료. 단 이번 배포는 기존 바이너리에 VISEXPORT가 있어 재빌드 조건이 실행되지 않았고, 배포 직후 실기기 재부팅 루프가 발생해 최종 라이브 E2E는 실패(타임아웃)했으므로 원인 규명을 TODO V00으로 남김.
- [x] [완료 2026-12-06] STT 컨테이너의 `sherpa-onnx`를 실기기 검증 버전이자 최신 안정 릴리스인 `2.0.3`으로 정확히 고정하고, Transducer 전용 한국어 공백 수정을 SenseVoice 수정으로 잘못 설명한 Dockerfile 주석을 바로잡음. 무제한 `>=2.0.2` 범위의 재빌드 드리프트를 제거했으며 런타임 버전은 전후 모두 2.0.3으로 동일. 커밋 `6c3e663`, 재빌드·재생성 후 STT/TTS 헬스 및 라이브 E2E 3/3 통과.
- [x] [완료 2026-12-06] 한국어 뮤지컬 제목 `오페라의 유령/오페라 유령`의 TIDAL 검색 실패 수정 — 두 한국어 질의가 실기기 dry-run에서 모두 결과 없음이던 것을 표준 영문 제목 `The Phantom of the Opera` 별칭으로 연결해 성공(`The Phantom Of The Opera`, 105.4ms)으로 전환. 회귀 테스트 1건 추가, 전체 235건 OK(skip 3), 명령 벤치마크 169/169, 라이브 E2E 3/3 통과. 커밋 `3b1b9f1` 푸시·배포·헬스 검증 완료.
- [x] [완료 2026-12-05] TODO-2026-12-05 (V02) `background_verifier` 무의미한 mismatch 경고 스팸 완화 — 기록·재판정이 모두 실패(`recorded ok=False`이고 재판정 `ok=False`, 예: `recorded=ignored_speech(ok=False) re=unknown(ok=False, conf=0.00)`)인 케이스는 12시간에 21건씩 WARNING으로 기록되지만 행동 교정이나 telemetry 결정에 활용되지 않음. 두쪽 모두 실패인 경우에 한해 DEBUG 수준으로 강등하는 최소 변경을 적용하고, 진짜 mismatch(성공/실패 불일치, 라벨 불일치 while ok)는 기존 WARNING을 유지하는 회귀 테스트를 추가할 것. telemetry의 `command_verification_mismatch` 기록 유지 여부는 변경 시 함께 검토. 배경: `docs/reports/pipeline-research-2026-12-05.md` §7. 위임 필요(별도 세션).
- [x] [완료 2026-12-05] 유튜브 화면 재생 컨트롤 복구 및 확장 — 4.5초 후 사라지는 상하단 컨트롤을 `컨트롤 보기` 버튼으로 다시 열 수 있게 하고, 이전/다음 영상·재생/일시정지뿐 아니라 유튜브 음량과 음성 명령 버튼을 추가함. 서버 주도 이전/다음 명령은 절대 큐 인덱스를 전달해 두 칸씩 이동하는 문제를 방지하고, 음성 명령 중 덕킹 후에는 사용자 설정 음량으로 복원함.
