# 영어 회화 마스터 AI 튜터

성인 ESL 학습자를 위한 **음성 기반 적응형 영어 회화 AI 튜터** (웹/PWA).
설계 배경·이론·로드맵은 [`docs/DEVELOPMENT_PLAN.md`](docs/DEVELOPMENT_PLAN.md),
에이전트 설계는 [`docs/AGENTS.md`](docs/AGENTS.md), 스킬셋은 [`docs/SKILLS.md`](docs/SKILLS.md).

> **현재 상태: Phase 1 진행 중** — Phase 0(스캐폴딩·실시간 코어) 위에
> **비동기 심층 피드백 경로**를 활성화: Error Correction(Agent 3) + Pronunciation
> Coach(Agent 4)가 턴 응답 뒤에 비차단으로 실행되어 `feedback` 이벤트로 푸시됩니다.
> **Diagnostic(Agent 2)** 5-probe CEFR 배치 테스트(Opus 4.7), **도메인②(대학생활)**
> 시나리오 3종 추가. 실제 TTS/DB 프로바이더는 키·인프라가 준비되는 대로 연결합니다.

## 아키텍처 (Phase 0 구현 범위)

```
프론트(React/PWA) ──REST /api/conversation/turn──┐
                  ├──REST /api/conversation/hint ─┤ (ZPD 비계: 단어→구문→모범문장)
                  ├──REST /api/diagnostic/*      ─┤ (Agent 2: 5-probe CEFR 배치)
                  ├──REST /api/curriculum/next   ─┤ (Agent 5: 오늘의 추천 + G1~G4 가드)
                  ├──REST /api/srs/{count,due,review}┤ (Agent 6: FSRS, 일일 복습)
                  ├──REST /api/session/finish    ─┤ (Agent 10: 4축 루브릭, 숙달 판정)
                  └─WS  /ws/voice (audio)─────────┤
                                                 ▼
                              Orchestrator(Agent 0)
                               ├─ 실시간: Conversation Partner(Agent 1, Haiku)
                               │   ├─ respond_stream → reply.delta 청크 → TTS
                               │   ├─ 자동 히스토리 요약(>12턴)
                               │   ├─ Swain pushed-output nudge (짧은 발화 시)
                               │   └─ suggest_followup (ZPD 3단계 스캐폴드)
                               └─ 비동기: FeedbackRunner
                                    ├─ Error Correction(Agent 3, Sonnet)
                                    └─ Pronunciation Coach(Agent 4, 룰기반+LLM)

  ┌──── used_expressions ───→ SrsStore ───→ count_due ──→ Curriculum.G3 ──┐
  │                                                                          │
  │     ┌── 장면 마무리 ───→ Assessment(Agent 10, Opus) ──┐                  │
  │     │                                                  ↓                  │
  대화 turn                                          MasteryStore ──→ Curriculum.mastery
  │                                                                          │
  └─────────────────────── 다음 추천에 반영 ◀───────────────────────────────┘
                                                 ▼
                              Claude (Haiku/Sonnet/Opus 라우팅)
```

핵심 디렉터리:
- `backend/app/agents` — Orchestrator, Conversation Partner, **Error Correction**, **Pronunciation Coach**, **Diagnostic**
- `backend/app/diagnostic` — CEFR 배치 probe 뱅크 + 인메모리 세션 스토어(SQLAlchemy 교체 포인트)
- `backend/app/feedback` — FeedbackBundle 스키마 + 비차단 FeedbackRunner (Redis/Celery 교체 가능)
- `backend/app/llm` — Claude 클라이언트 + 모델 티어 라우팅 + 프롬프트 캐싱 + JSON 파싱 유틸
- `backend/app/voice` — STT / TTS / 발음평가 어댑터 + **한국어 L1 음소 KB**
- `backend/app/content` — 도메인①②(자기소개·대학생활) 시나리오 + 통합 registry
- `backend/app/api` — REST 텍스트 턴 + WebSocket 음성 턴 + 진단 배치 (`/api/diagnostic/*`)
- `db/schema.sql` — 데이터 스키마 (Postgres + pgvector)
- `frontend/` — Vite React PWA 회화 UI + **FeedbackPanel** (음성 녹음 + 브라우저 TTS 폴백)

## 빠른 시작

> **시스템 한눈**: [`PROJECT_STATUS.md`](PROJECT_STATUS.md) — 11 에이전트·5 도메인·인프라·테스트·다음 단계를 한 페이지에.
>
> **단일 명령으로 모든 것**: `make check` 가 CI(`.github/workflows/ci.yml`)와 동일한 4개 게이트
> (lint · unit · eval-replay · py_compile)를 로컬에서 돌립니다. `make help`로 전체 메뉴.
> 프로덕션은 `make docker-build && make docker-up` 두 줄. 기여 가이드는
> [`CONTRIBUTING.md`](CONTRIBUTING.md), 배포 가이드는 [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md),
> 보안 정책은 [`SECURITY.md`](SECURITY.md).

### 1) 검증 — 의존성 없이 코어 로직 테스트
시스템 Python(3.9+)만 있으면 외부 패키지 설치 없이 대화 오케스트레이션을 검증합니다.
```bash
cd backend
python3 -m unittest -v        # 280 tests (245 + 35 backend-gated skipped locally):
                              # • 실시간 라우팅·캐싱·i+1·STT 신뢰도 (4)
                              # • Error Correction (파싱/캡/불안게이트/펜스) (4)
                              # • Pronunciation Coach (L1 음소KB) + 러너 동시성 + JSON util (5)
                              # • Diagnostic (DEEP 티어/파싱/CEFR 강제/펜스/garbage) (5)
                              # • Placement/시나리오 레지스트리(5도메인·진입레벨·id 유일) (6)
                              # • Agent 1: streaming/요약/Swain nudge/scaffold hint (9)
                              # • Agent 5 (Curriculum): BALANCED/G1~G4 가드/cold start/mastery store (9)
                              # • Agent 6 (SRS): 스케줄러/스토어/에이전트/Curriculum 통합 (15)
                              # • Agent 10 (Assessment): 임계 게이트/DEEP/보수적 폴백/Curriculum 루프 #2 (12)
                              # • Agent 7 (Analytics): aggregator/store/agent 폴백·LLM (14)
                              # • Agent 8 (Motivation): 6-상태 매핑·톤 어휘 정합·LLM 폴백·푸시 카피 (18)
                              # • Agent 9 (Content Gen): 검증/agent 보수적/loader·정적우선 충돌·승인 게이트 (16)
                              # • Eval 프레임워크 + 골든 12케이스 (의미적 회귀 잡기) (17)
                              # • 음성 프로바이더: 팩토리 폴백·생성 가드·short-circuit·Azure JSON 매핑 (19)
                              # • Security: 헤더·body cap·sliding-window·에러 envelope·prod env gate (25)
                              # • Push: 구독 store/sender/410 cleanup/VAPID 가드 (12)
                              # • Storage: 5 stores × 2 백엔드 계약 (Mastery·Push·Placement·SRS·Analytics) (40)
                              # • Auth: JWT codec (HS256, stdlib) + 매직 링크 서비스 + dep 헬퍼 (16)
                              # • Email: 템플릿(token+클릭링크)·Console/SMTP 어댑터·팩토리 폴백 (9)
                              # • Migrations: 초기 스키마 + 모델↔마이그레이션 drift 검증 (4)
                              # • Cohort metrics: 5종 KPI 순수함수 + iter_all 스토어 (15)
                              # • Health: /readyz DB ping + 프로바이더 silent-fallback 검증 (6)
                              # • Integration: TestClient — auth/CORS/headers/envelope (CI only, 11)
```

### Content generation CLI (Agent 9)
```bash
cd backend
# 1) Generate a batch (writes JSON to app/content/generated/, approved=false)
python -m scripts.contentgen generate --domain 4 --cefr A2 --count 3

# 2) Review pending batches
python -m scripts.contentgen list

# 3) After human review, approve — registry auto-loads on next start
python -m scripts.contentgen approve d4_a2_20260603T120000.json
```

### 인증 (매직 링크 + JWT)

기본은 인증 disabled — `current_learner_id` dep이 항상 `"anon"` 반환 → 기존 데모 그대로 동작.
멀티 학습자가 필요할 때:

```bash
# 1) JWT 시크릿 생성, .env에 설정
python -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(64))"

# 2) 매직 링크 요청 — dev 모드는 응답에 토큰 노출
curl -s -X POST localhost:8000/api/auth/request-magic-link \
  -H 'Content-Type: application/json' \
  -d '{"email":"jisoo@example.com"}'
# {"sent":true,"dev_token":"abc...xyz"}

# 3) verify로 JWT 교환
curl -s -X POST localhost:8000/api/auth/verify \
  -H 'Content-Type: application/json' \
  -d '{"token":"abc...xyz"}'
# {"jwt":"eyJ...","learner":{"id":"...","email":"jisoo@example.com"}}

# 4) 이후 모든 요청에 Authorization 헤더
curl -s localhost:8000/api/auth/me -H 'Authorization: Bearer eyJ...'
curl -s localhost:8000/api/srs/count -H 'Authorization: Bearer eyJ...'
```

**이메일 프로바이더** (`EMAIL_PROVIDER`):
- `console` (기본, dev) — 매직 링크를 서버 로그에만 출력. `EXPOSE_MAGIC_LINK_TOKEN=true`와 함께
  쓰면 API 응답 + 로그 모두 토큰 노출 → 0-인프라 개발.
- `smtp` — stdlib `smtplib`로 발송. Gmail/Postmark/Mailgun/SendGrid 등 호환.
  ```
  EMAIL_PROVIDER=smtp
  EMAIL_FROM=오늘의 영어 <noreply@yourdomain.com>
  APP_BASE_URL=https://app.yourdomain.com    # 클릭 가능한 매직 링크 base
  SMTP_HOST=smtp.postmarkapp.com  SMTP_PORT=587
  SMTP_USER=...  SMTP_PASSWORD=...
  ```
  이메일에는 **클릭 링크 + 코드** 둘 다 포함. 클릭 시 `?login_token=…` 쿼리로 앱이 열리고
  LoginView가 자동으로 토큰을 입력해줌(`App.tsx`가 query에서 한 번 읽고 URL 정리).

프로덕션 startup 검증:
- `EXPOSE_MAGIC_LINK_TOKEN=false` 강제 (토큰은 이메일로만 전달)
- `EMAIL_PROVIDER=console` 금지 (전달 실패할 위험)
- `EMAIL_PROVIDER=smtp` 이면 `SMTP_HOST` + `EMAIL_FROM` 필수

### 일일 푸시 알림 (Agent 8 → 학습자 디바이스)

```bash
# 1) VAPID 키 한 번 생성 (서버 재시작 안 해도 됨, .env에 한 번만 넣으면 됨)
pip install py-vapid
python -c "from py_vapid import Vapid01; v=Vapid01(); v.generate_keys(); \
           print('PUBLIC =', v.public_key_to_string()); \
           print('PRIVATE=', v.private_key_to_string())"

# 2) .env에 VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY / VAPID_SUBJECT 설정
# 3) backend에 푸시 SDK 설치
cd backend && pip install -e ".[push]"

# 4) 학습자가 ScenarioPicker의 "매일 한 줄 알림 받을까요?" 카드에서 켜기
#    → /api/push/subscribe로 endpoint+keys 영속

# 5) 매일 cron으로 발송
0 23 * * *  cd /srv/tutor/backend && python -m scripts.push_daily
# 또는 dry-run으로 미리 확인:
python -m scripts.push_daily --dry-run
```

키 미설정 시 프론트엔드의 PushPrompt가 자동으로 숨겨지고, `scripts.push_daily`는 no-op으로 종료
(앱은 정상 동작).

### 베타 검증 (DEVELOPMENT_PLAN §10 KPI)

```bash
# 코호트 수준 스냅샷 — 활성 학습자·리텐션·시간·도메인 마스터리율·자기보고 자신감
make metrics
# JSON 한 줄 (cron + 슬랙 웹훅 등에 파이프)
make metrics-json | jq
```

학습자에겐 5세션마다 1-5 척도 정서 설문(`AffectiveSurvey` 모달)이 자동으로 떠서
샘플이 모입니다. 운영 셋업 전체 절차는 [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

### LLM 회귀 eval (모델 업그레이드 게이트)
```bash
cd backend
python -m scripts.eval list                       # 12 골든 케이스 (4개 핵심 에이전트)
python -m scripts.eval run                        # 기본: replay 모드 (오프라인, 결정적)
python -m scripts.eval run --agent curriculum     # 에이전트별
python -m scripts.eval run --tag regression       # 태그별
python -m scripts.eval run --live                 # ANTHROPIC_API_KEY 있으면 실 LLM 호출
# Exit code = 실패 케이스 수 (0 = OK). CI 게이트로 사용.
```

### 실 음성 프로바이더 연결 (선택)

기본은 stub 어댑터(텍스트 회화 + 브라우저 SpeechSynthesis 폴백)로 동작합니다. 실 STT/TTS/발음
평가가 필요할 때:

```bash
cd backend
pip install -e ".[voice]"        # deepgram-sdk · elevenlabs · azure-cognitiveservices-speech
```

`.env`에 키를 채우고 프로바이더를 전환:
```
STT_PROVIDER=deepgram         DEEPGRAM_API_KEY=...
TTS_PROVIDER=elevenlabs       ELEVENLABS_API_KEY=...
PRONUNCIATION_PROVIDER=azure  AZURE_SPEECH_KEY=...  AZURE_SPEECH_REGION=koreacentral
```

확인: `curl localhost:8000/healthz` — `*_active` 필드가 `StubXxx`가 아닌 실 어댑터 클래스명으로 바뀌어야 정상.
키 누락 시 자동으로 stub으로 폴백하므로 앱이 죽지 않습니다(로그에 경고 1줄).

### 영속성 백엔드 (선택)

기본은 `STORAGE_BACKEND=memory` — 6개 스토어가 인메모리, 재시작 시 상태 소실.
영속성이 필요할 때:

```bash
# 단일 호스트(개발/소규모) — 추가 설치 없음, stdlib sqlite3 사용
STORAGE_BACKEND=sqlite \
  DATABASE_URL=sqlite:///./tutor.db \
  uvicorn app.main:app --reload

# 프로덕션 (docker compose의 Postgres 사용)
make infra-up
STORAGE_BACKEND=postgres \
  DATABASE_URL=postgresql://tutor:tutor@localhost:5432/tutor \
  uvicorn app.main:app --reload
```

현재 **5개 store 모두 영속 가능**: Mastery · Push · Placement · SRS · Analytics. 모든 store가
동일한 `STORAGE_BACKEND` 환경변수로 일제히 백엔드 전환 — 같은 계약 mixin이 양 백엔드를 동등하게
검증합니다 (`tests/test_storage.py`).

### 2) 백엔드 실행 (권장 Python 3.10+)
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp ../.env.example ../.env      # ANTHROPIC_API_KEY 채우기 (STT/TTS는 stub로 둬도 동작)
uvicorn app.main:app --reload   # http://localhost:8000/docs
```
빠른 확인:
```bash
curl -s localhost:8000/healthz
curl -s localhost:8000/api/conversation/scenarios | jq .         # 도메인 ①②
curl -s localhost:8000/api/conversation/turn -H 'Content-Type: application/json' \
  -d '{"scenario_id":"d1_first_meeting","user_text":"Hi, my name is Jisoo. Nice to meet you."}'

# CEFR 배치 테스트 (5-probe → Opus 4.7 추정)
SID=$(curl -s -X POST localhost:8000/api/diagnostic/start | jq -r .session_id)
curl -s -X POST localhost:8000/api/diagnostic/respond -H 'Content-Type: application/json' \
  -d "{\"session_id\":\"$SID\",\"probe_id\":\"p1_intro\",\"text\":\"I'm Jisoo, an analyst.\"}"
```

### 3) 인프라 (Postgres + Redis)
```bash
docker compose -f infra/docker-compose.yml up -d   # 스키마 자동 적용
```

### 4) 프론트엔드 (Node 18+)
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (api/ws는 8000으로 프록시)
```

## 환경에 따른 동작
- `ANTHROPIC_API_KEY` 미설정: `/healthz`는 `anthropic_key_set:false`. 대화 호출 시 인증 오류.
- STT/TTS/발음 `*_PROVIDER=stub`(기본): 키 없이 파이프라인 전체가 흐릅니다. TTS는 빈 오디오를
  반환하고 프론트가 브라우저 `SpeechSynthesis`로 음성을 재생합니다.

## 다음 단계 (Phase 2)
- 실제 TTS(ElevenLabs/Azure) 스트리밍 연결, 음성 턴 왕복 < 1.2s 목표 측정
- Diagnostic 결과를 학습자 프로필에 영속화(Postgres) → Conversation Partner의 i+1 적응에 자동 반영
- FeedbackRunner를 인-프로세스 → Redis/Celery 분산 큐로 교체 (`app/feedback/runner.py`)
- InMemoryPlacementStore → SQLAlchemy 기반 영속 스토어 (`app/diagnostic/store.py`)
- Curriculum/Path(Agent 5) — 도메인 시퀀싱·다음 활동 추천 (Diagnostic 결과 소비)
- 도메인 ③④⑤ 시나리오 확장 + 첫 베타 사용자 학습성과 측정
