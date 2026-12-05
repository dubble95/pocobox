# TODO

- [x] [완료 2026-12-05] TODO-2026-12-05 (V02) `background_verifier` 무의미한 mismatch 경고 스팸 완화 — 기록·재판정이 모두 실패(`recorded ok=False`이고 재판정 `ok=False`, 예: `recorded=ignored_speech(ok=False) re=unknown(ok=False, conf=0.00)`)인 케이스는 12시간에 21건씩 WARNING으로 기록되지만 행동 교정이나 telemetry 결정에 활용되지 않음. 두쪽 모두 실패인 경우에 한해 DEBUG 수준으로 강등하는 최소 변경을 적용하고, 진짜 mismatch(성공/실패 불일치, 라벨 불일치 while ok)는 기존 WARNING을 유지하는 회귀 테스트를 추가할 것. telemetry의 `command_verification_mismatch` 기록 유지 여부는 변경 시 함께 검토. 배경: `docs/reports/pipeline-research-2026-12-05.md` §7. 위임 필요(별도 세션).
