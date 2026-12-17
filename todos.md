# TODO

## 2026-12-17 후속 실험

- TODO-2026-12-17 (D18): cloud HTTP 재시도 정책 paired 평가. `_http_json`의 고정 0.35초 1회 재시도를 `Retry-After` 준수·지수 백오프·총 대기 상한으로 바꾸는 후보를 429/503 응답 mock과 synthetic paired로 비교한다. 재시도 성공률·전체 p50/p95·quota 소모를 측정하고, 기본 사용자 요청의 최악 지연이 현재 상한을 넘지 않을 때만 적용한다. 그 전까지 현행 0.35초 재시도와 텍스트 전용 cloud fallback을 유지한다.
- TODO-2026-12-17 (D19): yt-dlp 2026.12.12 고정 업그레이드 평가. 공식 `yt-dlp_linux_aarch64`와 SHA-256을 사용하고 기존 client 순서(`tv_simply,webpage,android_sdkless,android_vr,ios_producer`)는 변경하지 않는다. 대표 20개 영상에서 resolve 성공률·HTTP 206·재생 시작 p50/p95·403/502 복구를 현행 2026.12.06과 paired 비교해 명백한 회귀가 없을 때만 pin과 해시를 갱신한다. 출처: https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12 (2026-12-17 확인).
- TODO-2026-12-17 (D20): 배포 의존성 재현성 고정. 검증된 현행 edge-tts 7.3.1 exact pin/wheel hash와 STT Docker `python:3.12-slim` digest·실기기에 이미 설치된 NumPy 버전/hashes를 별도 논리 커밋으로 검토한다. 최신 버전으로 임의 승격하지 않으며, 컨테이너 재빌드 후 SenseVoice dry-run·Supertonic 합성·STT/TTS 지연·RSS·health를 기존과 비교한다. digest 고정으로 보안 업데이트가 막히지 않도록 갱신 절차도 함께 기록한다.
- TODO-2026-12-17 (A16): WebRTC AudioProcessing 2.1 격리 A/B. Alpine v3.24/aarch64 공식 패키지를 별도 실험 환경에서만 빌드하고 현행 1.3 AEC3와 동일 음악·명령·무음 스트림으로 잔향 억제(dB), STT exact match, wake TP/FP, p50/p95, CPU/RSS를 비교한다. API breaking 변경과 native wrapper 재작성·운영 패키지 교체는 사전 승인 없이는 적용하지 않고, VISEXPORT·direct ALSA 경로는 유지한다. 출처: https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/raw/master/NEWS (2026-12-17 확인).
- TODO-2026-12-17 (S01): voice 서비스 원음 클립 파일 권한 강화. `UMask=0077`과 telemetry WAV/JSON 0600·디렉터리 0700 정규화를 적용하기 전 다른 UID의 읽기 워크플로를 확인한다. rolling recorder 기존 권한·localhost-only 다운로드·dashboard/health 200·클립 저장/순환을 회귀 검증한 뒤에만 적용한다. 출처: https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#UMask= (2026-12-17 확인).
- TODO-2026-12-17 (N01): NetworkManager `connection.auth-retries=0` 자동 재연결 후보. AP 재부팅/인증 드랍 20회와 잘못된 비밀번호 대조 실험으로 복구 시간·성공률·불필요한 재시도/wakeup을 측정하기 전까지 현행 Wi-Fi no-powersave 설정만 유지한다. 무한 재시도 위험이 있으므로 실측 없는 운영 변경은 금지한다. 출처: https://networkmanager.dev/api/latest/settings-connection.html (2026-12-17 확인).
- TODO-2026-12-17 (S02): LMS CLI 9090 LAN 노출 축소 검토. 저장소 클라이언트는 9000 JSON-RPC만 사용하지만 외부 CLI 사용자가 있을 수 있으므로 먼저 사용 여부를 확인한다. 사용자 승인 후에만 9090을 loopback으로 제한하고 LMS 9000·Squeezelite·TIDAL·dry-run을 검증한다. 승인 전에는 nftables와 Docker host networking을 변경하지 않는다.
- TODO-2026-12-17 (T01): Google Cloud Chirp 3 스트리밍 TTS 가능성 평가. 한국어 첫 음성 지연·품질을 현행 Supertonic/edge-tts와 synthetic paired로 비교하되 과금·자격 증명·gRPC/musl 호환성과 외부 텍스트 전송 동의가 선행되어야 한다. 사용자 선택과 비용 승인 없이는 현행 로컬 우선·내장 스피커 경로를 변경하지 않는다. 출처: https://cloud.google.com/text-to-speech/docs/create-audio-text-streaming (2026-12-17 확인).

## 2026-12-15 후속 실험 (3차)

- TODO-2026-12-15 (D17): 로컬 SLM 호출어 접두사·아티스트 단독 발화 처리 재평가. 실기기 로그에서 `포코야 베토벤 음악.`이 로컬 SLM에서 `play_mix`로 오분류된 반면(규칙 파서는 `베토벤 음악 틀어줘`를 `play_search Beethoven`으로 정상 처리), `interpret_audio`가 로컬 SLM에 호출어가 포함된 원문 `transcript`를 그대로 전달하고 있다. 호출어 제거 텍스트 전달과 "아티스트/곡/장르 단독 발화는 `play_search`" 규칙·예시 보강 후보를 synthetic·실기기 paired로 비교해 정확도·지연·회귀를 측정하고, 통과할 때만 프롬프트/전달 텍스트를 변경한다. 그 전까지 현행 로컬 SLM 프롬프트와 폴백 순서를 유지한다.

## 2026-12-15 후속 실험 (2차)

- TODO-2026-12-15 (D16): Gemini 3.5 Flash-Lite 전환 재평가. 실기기에서 접근 가능함을 확인했고 synthetic 10건 paired 1차에서 정확도 7/10 동일·성공 응답 p50 1671ms vs 5622ms로 더 빨랐지만, 추가 2라운드에서 HTTP 503 오류가 6/22 vs 1/22로 더 잦았다. 운영 `_http_json`의 1회 재시도를 포함한 동일 조건 paired 반복(각 30건 이상)에서 정확도·오류율·p50/p95를 측정해 오류율 가드레일을 통과할 때만 `GEMINI_MODEL` 기본값과 `/etc/pocobox/voice.env`를 전환한다. 전환 시 `gemini-3.1-flash-lite` 폐지 일정(2027-05-07)과 비용·quota를 함께 확인하고 로컬 우선·텍스트 전용 fallback·구조화 JSON 검증을 유지한다.
- TODO-2026-12-15 (V26): 호출부호 확인 청크/게이트 튜닝 재평가. 실기기 wake clip replay에서 `confirm_chunks=1`은 중앙값 지연 이득이 없고(1800ms 동일) FP가 증가(14→19)해 기각했으며, 녹음 클립은 트리거 직전 2초 링 버퍼만 포함해 격리 재생 recall이 낮고 Vosk 상태 순서 의존성이 커 절대 지표로 부적합했다. 라이브 리스너와 동일한 연속 스트림 replay(긴 배경음 포함)와 24시간 telemetry의 quiet TV 오탐(7건)을 기준으로 confirm/gate 후보를 재실험한다. 그 전까지 운영 `VOICE_WAKE_CONFIRM_CHUNKS=2`·동적 게이트를 유지한다.

## 2026-12-15 후속 실험

- TODO-2026-12-15 (D13): OpenAI fallback 모델 마이그레이션. `gpt-4o-mini`는 2027-01-14, `gpt-4o-mini-transcribe`는 2027-02-26 폐지 예정이므로 `gpt-6-luna` 및 `gpt-transcribe`/`gpt-live-transcribe`로 사전 전환을 계획·검증한다. 공식 deprecations 문서: https://developers.openai.com/api/docs/deprecations (2026-12-15 확인). 로컬 우선·텍스트 전용 cloud fallback 정책은 유지하고, 전환 후 음성 명령 회귀와 `/health`·`/ready`·dry-run을 재검증한다. — 2026-12-15 공식 transcription 가이드에서 `gpt-transcribe`/`gpt-live-transcribe`는 기존 단수 `language` 대신 복수 `languages`를 사용하고, 모델 ID만 바꿔도 기능이 보존되지 않는다는 점을 확인했다. 실기기 `OPENAI_API_KEY`는 비어 있어 후보 모델 접근성·응답 스키마·한/영 명령 품질·지연·비용 paired 검증이 불가능하므로 **blocked**로 보류한다. API 자격 증명 확보 후 `gpt-6-luna` Chat Completions JSON 모드와 `gpt-transcribe` 파일 업로드 파라미터를 코드에서 대응하고 대표 명령 A/B를 통과하기 전까지 현행 모델 기본값과 로컬 우선 정책을 변경하지 않는다.
- TODO-2026-12-15 (D14): postmarketOS v26.12(Alpine 3.25) 경로 및 Firefox ESR 백포트 갱신 계획. Alpine v3.24·v3.25 모두 firefox-esr 153.8.0-r0만 제공해 ESR 153.9(high impact)가 차단된 상태이므로, pmOS v26.12 마이그레이션 시 ESR 153.9 이상 확보 여부·kiosk 호환성·자동 복구를 함께 검증한다. — 2026-12-15 공식 Alpine 패키지 페이지와 실기기 `apk policy`를 재확인했으나 v3.24·v3.25 모두 153.8.0-r0이므로 **blocked/deferred**다. v26.06→v26.12 전체 OS 업그레이드는 이번 실행의 대규모 변경 금지 범위에 해당하고 ESR 보안 패치도 해결하지 못하므로 저장소·OS·패키지를 변경하지 않는다. 공식 v3.25에 ESR 153.9 이상이 들어오고 별도 검증된 부팅 복원 경로가 확보된 뒤 kiosk `/display`·`/dashboard`·SSE·터치/회전·Firefox/cage 자동 복구와 서비스 회귀를 함께 검증한다.

## 2026-12-14 후속 실험


## 2026-12-08 후속 실험


## 2026-12-11 후속 실험

- TODO-2026-12-11 (V22): sherpa-onnx **다음 릴리스(2.0.5 이상)**가 나오면 ① Supertonic 비유한 duration/파형 길이 가드(PR #4258)와 ② FireRedVAD(PR #4467)를 격리 컨테이너로 paired A/B한다. 현재 운영 2.0.4에는 미포함이며, STT/TTS 회귀·지연·RSS를 측정해 Supertonic 가드만 효과가 있으면 그것만, FireRedVAD는 별도 VAD 실험으로 분리한다. SenseVoice 모델·언어·cpuset은 고정 유지. — 2026-12-11 GitHub Releases와 PyPI의 최신 버전이 모두 2.0.4임을 재확인했다. PR #4258·#4467과 후속 FireRedVAD C++ runtime(PR #4476)은 master에만 있고 2.0.5 이상 안정 릴리스가 없으므로 **blocked**: 미출시 master를 대신 빌드하지 않고 격리 paired A/B도 실행하지 않았다. 실기기 운영 컨테이너는 sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`을 그대로 유지하며, 다음 안정 릴리스가 나오면 원래 실험을 재개한다. — 2026-12-15 PyPI 최신 2.0.4와 GitHub v2.0.4(2026-12-09)를 재확인했고 PR #4258/#4467/#4476은 병합됐지만 v2.0.5+ 안정 릴리스는 여전히 없다. **blocked 유지**: master 빌드·미검증 모델 교체 없이 현행 컨테이너를 유지한다.

## 2026-12-09 후속 실험

- TODO-2026-12-09 (D10): Firefox ESR 153.9.0 보안 패치를 **Alpine v3.24/aarch64 공식 패키지로만** 업데이트. Mozilla `mfsa2026-138`은 high impact 수정 다수를 포함하지만, 2026-12-09 기준 공식 v3.24 패키지와 기기 `apk policy` 모두 153.8.0-r0만 제공해 **blocked**다. v3.25 저장소 혼용·수동 tarball 설치·OS 전체 업그레이드는 금지한다. 공식 v3.24에 153.9.0-r0 이상이 배포되면 동일 ESR 패키지만 업데이트하고 kiosk 자동 기동, `/display` Now Playing·SSE, `/dashboard`, 터치/회전, Firefox/cage 자동 복구를 검증한다. — 2026-12-15 공식 패키지 페이지와 실기기 `apk policy`를 재확인했으나 v3.24/aarch64는 여전히 153.8.0-r0만 제공해 **blocked**다. v3.25도 동일 버전이라 대체 경로가 없으며 저장소 혼합·수동 설치·OS 업그레이드는 적용하지 않았다.
