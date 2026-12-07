# TODO

- [ ] TODO-2026-12-06 (V07) LMS `stable` 버그픽스 이미지 다이제스트 갱신 A/B — 실행 이미지는 2026-10-24 생성 `sha256:a8709ab…`이고 원격 stable은 `sha256:260891c…`이며, stable(9.1 버그픽스) 브랜치에는 TLS 1.3 연결 지연 수정 `ceb85d66`이 포함돼 있다. [수정 커밋](https://github.com/LMS-Community/slimserver/commit/ceb85d6622dcbf115de37d8fbd5c5e4663953fe2), [공식 이미지 문서](https://hub.docker.com/r/lmscommunity/lyrionmusicserver). **dev/9.2가 아닌 stable 범위만** 검토하고, 현재 다이제스트를 보존해 롤백 가능하게 한 뒤 TIDAL 검색 성공률·재생 시작 p50/p95·인증 갱신·Squeezelite 연결을 비교할 것. TLS 지연 개선은 아직 미측정이므로 효과를 단정하지 말 것. `network_mode: host`와 방화벽/DNS 제약은 유지하고, V06 플러그인 변경과는 분리해서 실험할 것.
- [ ] TODO-2026-12-07 (V08) Firefox ESR 153.7.0 → 153.8.0 보안 패치 실기기 검증 — 실기기 설치본은 `firefox-esr-153.7.0-r0`이고 공식 최신 ESR은 153.8.0(2026-11-24)이다. [Firefox 153.8.0 릴리스 노트](https://www.firefox.com/en-US/firefox/153.8.0/releasenotes/)와 [MFSA2026-133](https://www.mozilla.org/security/advisories/mfsa2026-133/)은 high 등급의 권한 상승·sandbox escape·use-after-free 수정을 포함한다. **V00 재부팅 원인 규명 전에는 패키지 변경과 배포를 하지 말 것.** 이후 같은 ESR 계열 패치만 적용하고 kiosk 자동 기동, `/display` Now Playing/SSE, `/dashboard`, 터치·회전, Firefox/cage 재시작 루프를 검증할 것. 카메라·마이크·telemetry 정책 변경이나 major 버전 업그레이드는 포함하지 않는다. 현재 Alpine 3.24.4 저장소에 153.8.0 패키지가 없으면 임의 외부 바이너리로 교체하지 말고 보류 사유를 기록할 것.

## 2026-12-06 실행 보류 사유

- V00: 여러 차례 확인했으나 `pocobox.local` mDNS 이름 해석과 SSH 접속이 실패하고 HTTP health도 타임아웃되어, 요청한 이전 부팅 저널·커널 로그·failed units·전원/배터리 상태를 수집할 수 없음. 원인을 단정하지 않으며 기기 안정화 전 배포 금지를 유지.
- V00 추적(2026-12-06 22:xx): 기기는 11:05 부팅 이후 3시간 이상 안정적으로 동작 중이며 failed unit 없음. 이전 부팅 커널 로그에는 ADSP/AFE 오류(`SLIMBUS_1_TX`, `AFE enable for port 0x4003 failed`)와 Wi-Fi 키 제거 실패가 반복 기록됨. 또한 LMS TIDAL 플러그인 파일 전체가 0바이트로 손상(12-03 20:22)된 것을 확인해 1.10.0으로 복원하고 배포 가드를 추가함. 다만 **반복 재부팅 자체의 원인은 아직 확정하지 못했으므로** 전원/배터리·커널·watchdog 추가 관찰은 유지.
- V05: 실기기 44.1kHz VISEXPORT 기준 계측과 음악 재생 중 AEC3 잔여 에코·웨이크 TP/FP·CPU/RSS A/B가 필수인데 기기 연결 불가. 미측정 상태에서 리샘플러를 교체하지 않고 코드·설정을 변경하지 않음.
- V06: 기기 인증 유지·검색·CD 재생/seek·DASH 폴 fallback·direct ALSA 비교가 불가능하며 V00 배포 금지가 유효하므로 플러그인 버전을 변경하지 않음. V07과 동시 실험도 하지 않음.
- V07: 실기기 현재 이미지 기준선 및 회귀 비교를 수집할 수 없고 V00 배포 금지가 유효하므로 stable 다이제스트를 변경하지 않음. V06과 분리된 후속 실험으로 유지.
