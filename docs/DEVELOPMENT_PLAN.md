# 영어 회화 마스터 AI 튜터 — 개발계획서 (Development Plan)

> 성인 ESL 학습자를 위한 음성 기반 적응형 영어 회화 AI 튜터 (웹/PWA)
> 작성일: 2026-05-25 · 버전: v1.0 · 관련 산출물: [`AGENTS.md`](./AGENTS.md), [`SKILLS.md`](./SKILLS.md)

---

## Context — 왜 이 문서가 필요한가

성인 ESL(영어를 제2외국어로 학습) 학습자가 **간단한 생활영어를 "완벽하게 마스터"** 하도록 돕는
교육용 AI 챗봇을 개발한다. `ref/tutor_research.md`(성남시 분당·판교 영어 사교육 시장 분석)에서
도출한 핵심 시사점은 다음과 같으며, 이것이 본 제품의 차별적 설계 근거가 된다.

| 시장 분석 발견 | 본 제품의 설계 원칙으로 전환 |
|---|---|
| **회화 불안(speech anxiety) 감소**가 성인 대상 프로그램의 최대 가치. 저부담·소그룹·친근한 환경이 강의식보다 자신감 형성에 효과적 | AI 파트너는 "무한히 인내심 있고 평가하지 않는" 1:1 대화 상대 → **정의적 여과(Affective Filter) 최소화**를 1순위 KPI로 |
| **개인화된 일일 학습 관리**(매일 단어 체크·발음 퀴즈)가 습관 형성에 결정적 | **간격 반복(SRS) + 일일 마이크로러닝 + 푸시 리마인더**를 핵심 루프로 |
| **1:1 맞춤형**이 대형 강의실이 못 푸는 개념적 난점을 해소 | 학습자 수준(CEFR)·오류 패턴에 **적응적(adaptive)** 으로 반응하는 멀티 에이전트 |
| 고비용 주입식(cramming) 프로그램은 ROI 비판, 문맥 중심 역량엔 비효율 | 암기가 아닌 **맥락 기반 과업 수행(task-based) + 실사용 전이** 중심 |
| 비용($37~110/시간)·접근성 장벽 | 24/7 접근 가능한 저비용 AI로 **접근성·반복량** 극대화 |

**확정된 방향:** 웹 우선(반응형 + PWA) · 음성 회화 중심(STT+TTS+발음 피드백) · 풀스코프 일괄 설계.

**의도하는 결과:** 5대 생활영어 도메인(① 자기소개·일상 ② 대학생활·수업 ③ 취미·관심사·교우 ④ 여행·상황 중심 ⑤ 진로·미래계획)을
CEFR A1→B1 수준에서 "막힘 없이 말할 수 있는" 상태(Can-Do 숙달)로 끌어올린다.

---

## 1. Executive Summary

- **제품 한 줄 정의:** 성인 ESL 학습자가 불안 없이 매일 말하며 생활영어를 숙달하는 **음성 기반 적응형 AI 회화 튜터(웹/PWA)**.
- **차별점:** ① 평가 불안 제거(정의적 여과 최소화) ② 발음·유창성·문법을 분리 진단하는 멀티 에이전트 ③ 망각곡선 기반 SRS로 "마스터"를 측정 가능하게 정의.
- **교육공학 근거:** Krashen(i+1·정의적 여과), Swain(출력 가설), Long(상호작용·recast), Vygotsky(ZPD·스캐폴딩), Knowles(성인학습론), Bloom(완전학습), CEFR/ACTFL(Can-Do), Ebbinghaus(간격 반복).
- **기술 골격:** React(웹/PWA) + 스트리밍 ASR(STT) + Neural TTS + **Azure Pronunciation Assessment**(음소 단위 발음 점수) + **Claude(Opus 4.7 / Sonnet 4.6 / Haiku 4.5) 멀티 에이전트 오케스트레이션**.
- **마스터 정의:** 도메인별 Can-Do 과업을 목표 정확도·유창성으로 SRS 간격을 넘겨 안정적으로 수행 → "완전학습(Mastery)" 충족.

---

## 2. 학습자 분석 & 페르소나

### 2.1 타깃 페르소나
1. **재취업·경력 직장인 (Primary)** — 30~50대, 글로벌 업무·해외출장·자기계발 동기. 시간 부족 → 마이크로러닝/모바일웹. 말하기 자신감 결여가 최대 장벽.
2. **대학(원)생 / 유학 준비생** — 20대, 수업·발표·캠퍼스 생활 영어 필요(도메인 ②). 정확성보다 실시간 발화 두려움 해소가 우선.
3. **시니어 평생학습자** — 여행·취미·관계 목적(도메인 ③④). 접근성(폰트·속도·반복)·심리적 안전감 중시.

### 2.2 성인학습자(Andragogy, Knowles) 설계 함의
- **자기주도성**: 학습자가 도메인/목표를 직접 선택, 진척을 스스로 본다 → 대시보드·목표 설정.
- **경험 활용**: 학습자의 실제 직무·여행 경험을 대화 소재로 끌어와 개인화.
- **문제·과업 중심**: "출장지 호텔 체크인"처럼 즉시 쓸 수 있는 과업으로 구성(task-based).
- **내재적 동기·관련성**: 점수가 아닌 "오늘 말한 것을 내일 현장에서 쓸 수 있다"는 전이를 강조.

---

## 3. 교육공학 설계 프레임워크 (이론 → 제품 적용)

| 이론/프레임워크 | 핵심 개념 | 제품 구현 |
|---|---|---|
| **Krashen — 입력 가설(i+1)** | 현재보다 약간 높은 이해가능 입력 | 에이전트가 학습자 CEFR+1 수준으로 발화 난이도 자동 조절 |
| **Krashen — 정의적 여과** | 불안↓ → 습득↑ | 비평가적 톤, 오류 즉시 지적 대신 자연스러운 recast, "안전지대" UX |
| **Swain — 출력 가설** | 말하기를 통한 학습(pushed output) | 매 세션 최소 발화량 목표, 침묵 시 부드러운 유도 |
| **Long — 상호작용 가설** | 의미 협상·recast 피드백 | 오류 교정 에이전트가 명시/암시 피드백을 수준별 선택 |
| **Vygotsky — ZPD/스캐폴딩** | 근접발달영역 내 비계 | 힌트 단계화(단어→구문→모범답안), 점진적 비계 제거(fading) |
| **Knowles — 성인학습론** | 자기주도·경험·문제중심 | 학습자 주도 목표·실생활 시나리오·개인 맥락 반영 |
| **Bloom — 완전학습(Mastery)** | 다음 단계 전 숙달 요구 | Can-Do별 숙달 게이트(목표 정확도+SRS 안정화) |
| **CEFR / ACTFL** | Can-Do 능력 기술 | 도메인×레벨을 Can-Do 문장으로 정의·측정 |
| **Ebbinghaus / 간격 반복(SRS)** | 망각곡선·분산 학습 | FSRS 알고리즘으로 표현·어휘 복습 스케줄링 |
| **ADDIE / Backward Design** | 목표→평가→설계 역방향 | 각 도메인은 "도달 목표(Can-Do)→평가 루브릭→활동" 순으로 설계 |
| **Mayer — 멀티미디어 학습** | 인지부하 관리 | 음성+최소 텍스트, 한 화면 한 과업, 모달리티 원칙 |

---

## 4. 5대 학습 도메인 설계 (Backward Design)

각 도메인은 **CEFR A1→B1**, 3~5개 시나리오, Can-Do 목표, 핵심 표현팩, 평가 루브릭으로 구성.

| # | 도메인 | 대표 시나리오 | Can-Do 목표(예시) | 핵심 언어요소 |
|---|---|---|---|---|
| ① | 자기소개·일상 표현 | 첫 만남, 하루 일과, 날씨/안부, 쇼핑 | "내 직업·취미·일과를 3~4문장으로 소개할 수 있다" | be동사·현재시제·빈도부사·기초 wh-질문 |
| ② | 대학생활·수업 | 수강신청 상담, 발표 Q&A, 교수 면담, 조별과제 | "수업 중 질문하고 의견을 정중히 말할 수 있다" | 정중 요청·의견표현·미래/조동사·학술 어휘 |
| ③ | 취미·관심사·교우 | 취미 소개, 약속 잡기, 영화/음악 토크, 갈등 조율 | "관심사로 5턴 이상 대화를 이어갈 수 있다" | like/prefer·과거시제·이유설명·맞장구 |
| ④ | 여행·상황 중심 | 공항/호텔/식당/길찾기/응급 | "체크인·주문·문제상황을 해결할 수 있다" | 요청/불평·전치사·수량·문제해결 화행 |
| ⑤ | 진로·미래계획 | 면접, 자기소개서 구두화, 목표 설명, 네트워킹 | "경력 목표와 강점을 1분간 말할 수 있다" | 미래시제·조건문·강조·전문 어휘 |

**도메인 간 시퀀싱:** 나선형 교육과정(spiral) — ①에서 익힌 표현을 ②~⑤에서 맥락을 바꿔 재등장(전이·SRS 강화).

---

## 5. 시스템 아키텍처 (Web-first / PWA / 음성)

```
[브라우저 / PWA]  React + TS + Tailwind, Web Audio API, Service Worker(오프라인 복습)
        │  (음성 인/아웃, WebSocket 스트리밍)
        ▼
[BFF / API Gateway]  Node(NestJS) or Python(FastAPI) — 인증, 세션, 레이트리밋
        │
        ├── [STT 서비스]  스트리밍 ASR (Deepgram / Azure Speech / Whisper)
        ├── [발음평가]    Azure Pronunciation Assessment (음소·단어·운율 점수)
        ├── [TTS 서비스]  Neural TTS (Azure / ElevenLabs / Google) — 스트리밍 재생
        │
        ▼
[Agent Orchestrator]  Claude 기반 멀티 에이전트 (LangGraph 또는 Claude Agent SDK)
        │  tool use · structured output · prompt caching
        ▼
[Claude API]  Opus 4.7 / Sonnet 4.6 / Haiku 4.5 (작업별 라우팅)
        │
        ▼
[데이터 계층]  Postgres(학습자·세션·숙달) + pgvector(표현/RAG) + Redis(세션캐시) + 객체스토리지(오디오)
        + 학습분석 이벤트 스트림
```

**음성 대화 데이터 흐름(한 턴):**
1. 마이크 → 스트리밍 STT → 부분/최종 텍스트
2. (병렬) Azure 발음평가 → 음소·유창성·운율 점수
3. Orchestrator가 학습자 프로필+대화 맥락으로 Claude 호출 → 응답 생성 + 오류 진단(structured)
4. 응답 텍스트 → TTS 스트리밍 재생, 피드백은 비차단(non-blocking) UI로 표시
5. 이벤트(발화·오류·점수) → 학습분석 + SRS 큐 적재

**지연(latency) 목표:** 음성 턴 왕복 체감 < **1.2초** (부분 STT + Haiku 빠른 응답 + 스트리밍 TTS). 심층 피드백은 비동기.

---

## 6. 멀티 에이전트 설계 (요약)

> 단일 거대 프롬프트가 아닌 **역할 분리형 멀티 에이전트**. 각 에이전트는 명확한 책임·입출력·도구를 가지며,
> Orchestrator가 라우팅한다. **상세 설계는 [`AGENTS.md`](./AGENTS.md) 참조.**

| # | 에이전트 | 책임 | 권장 모델 | 교육이론 근거 |
|---|---|---|---|---|
| 0 | **Orchestrator** | 턴 라우팅, 상태 관리, 에이전트 조합, 안전장치 | Sonnet 4.6 | — |
| 1 | **Conversation Partner** | 시나리오 롤플레이, i+1 난이도 발화, 대화 지속 | Haiku 4.5 | Krashen 입력·정의적여과 |
| 2 | **Diagnostic/Placement** | CEFR 레벨 진단, 강약점 프로파일링 | Opus 4.7 | CEFR/ACTFL |
| 3 | **Error Correction** | 문법·어휘·화행 오류 탐지, 명시/암시 피드백 결정 | Sonnet 4.6 | Long 상호작용·recast |
| 4 | **Pronunciation Coach** | 음소·강세·운율 분석 해석 → 코칭 | Haiku 4.5 | 명시적 발음 교수 |
| 5 | **Curriculum/Path** | 도메인 시퀀싱, 다음 활동 추천, 난이도 적응 | Sonnet 4.6 | Backward Design·ZPD |
| 6 | **Spaced Repetition** | 표현·어휘 복습 스케줄(FSRS), 일일 복습 큐 | 알고리즘+Haiku | Ebbinghaus·완전학습 |
| 7 | **Learning Analytics** | 진척·숙달·동기 지표 집계, 인사이트 | Sonnet 4.6 | 형성평가 |
| 8 | **Motivation/Affective** | 불안 감지·격려, 습관 리마인더, 톤 조절 | Haiku 4.5 | 정의적여과·자기결정성(SDT) |
| 9 | **Content Generator** | 시나리오·대화·드릴·표현팩 생성(배치) | Opus 4.7 | ADDIE 개발단계 |
| 10 | **Assessment/Rubric** | Can-Do 숙달 판정, 루브릭 채점 | Opus 4.7 | Bloom 완전학습 |

**실시간 경로 vs 비동기 경로**
- **실시간(저지연):** Orchestrator → Conversation Partner(Haiku) → TTS. 발음/오류는 경량 신호만.
- **비동기(턴/세션 종료):** Error Correction·Pronunciation·Analytics·SRS·Assessment가 심층 처리 → 피드백 카드/대시보드 갱신.

---

## 7. 스킬셋 도출 (요약)

> "스킬셋"을 4계층으로 도출. **상세 체크리스트·구현 노트는 [`SKILLS.md`](./SKILLS.md) 참조.**

- **A. Claude/LLM 연동:** Tool Use, Structured Output, Prompt Caching, 모델 라우팅, 멀티 에이전트 오케스트레이션, 컨텍스트 관리, 가드레일, LLM-as-judge.
- **B. 음성·언어처리:** 스트리밍 STT, 발음 평가(Azure), Neural TTS, 음소/발음 사전, VAD·바지인, CEFR 텍스트 난이도 측정.
- **C. 교육공학·학습설계:** CEFR/ACTFL Can-Do 매핑, 루브릭 설계, 간격 반복(FSRS), 스캐폴딩 단계화, 진단·형성평가, TBLT 과업 설계, 인지부하 UX.
- **D. 플랫폼·엔지니어링:** React/PWA 프론트, FastAPI/NestJS 백엔드, Postgres+pgvector·Redis, DevOps·관측성, 보안·컴플라이언스, LLM/음성 테스트.

---

## 8. Claude 통합 아키텍처 상세

- **모델 라우팅 정책**
  - `claude-haiku-4-5` — 실시간 대화 응답, 발음 코치 코멘트, 동기 알림(낮은 지연·저비용).
  - `claude-sonnet-4-6` — 오류 교정, 커리큘럼 추천, 분석 요약(균형).
  - `claude-opus-4-7` — 배치 콘텐츠 생성, CEFR 진단, 루브릭 숙달 판정(최고 품질, 비실시간).
- **Prompt Caching:** ① 에이전트별 시스템 프롬프트 ② 도메인 교안/표현팩 ③ 학습자 장기 프로필 → 캐시 블록으로 분리.
- **Structured Output 스키마(예):** `ErrorReport`, `CEFREstimate`, `PronunciationFeedback`, `MasteryVerdict`, `NextActivity`.
- **Tool 정의(예):** `get_pronunciation_score()`, `enqueue_srs(items)`, `get_due_items()`, `record_mastery()`, `fetch_learner_profile()`.
- **관측성:** 모든 LLM 호출에 trace_id·토큰·지연·비용 로깅, eval 회귀 세트로 품질 모니터링.

---

## 9. 데이터 모델 (핵심 엔티티)

- `learner` (id, CEFR_overall, 스킬별점수, 목표, 정의적상태 추정, 연속학습일)
- `domain` / `scenario` / `cando` / `expression_pack`
- `session` (도메인, 시나리오, 발화수, 점수 요약, 오디오 ref)
- `utterance` (텍스트, STT신뢰도, 발음점수, 오류 ref)
- `error_event` (유형, 교정, 피드백전략)
- `srs_item` (expression, 안정성/난이도, due_at) — FSRS 상태
- `mastery_record` (cando, 점수, 숙달여부, 판정일)
- `analytics_event` (이벤트 스트림)

---

## 10. 평가 · 학습분석 ("마스터" 측정)

- **숙달(Mastery) 게이트:** Can-Do 과업을 목표 루브릭 점수 이상 + SRS 안정성 임계 통과 + 서로 다른 맥락 2회 이상 성공 → "마스터".
- **학습자 대시보드:** 도메인별 진척 막대, 레벨, 연속일, 취약 음소/문법 Top, 유창성 추이.
- **KPI:** ① 7일/30일 리텐션 ② 일 평균 발화 시간 ③ 도메인 숙달률 ④ 발음·유창성 향상 폭 ⑤ 자기보고 불안 감소(정서 설문).
- **A/B 실험 훅:** 피드백 전략(명시 vs 암시), 비계 강도, 알림 카피.

---

## 11. 개발 로드맵 (풀스코프, 단계별)

> 풀스코프 일괄 설계지만, 위험 관리를 위해 **빌드 순서**는 단계화한다.

- **Phase 0 — 기반(2~3주):** 레포·CI/CD·인증·DB 스키마, Claude/STT/TTS 연동 스파이크, 관측성.
- **Phase 1 — 음성 대화 코어(3~4주):** Orchestrator + Conversation Partner + STT/TTS 스트리밍, 도메인① 시나리오, 저지연 루프.
- **Phase 2 — 진단·발음·교정(3~4주):** Diagnostic 배치 테스트, Azure 발음평가 연동 + Pronunciation Coach, Error Correction 비동기 피드백.
- **Phase 3 — 적응·기억(3~4주):** Curriculum/Path, FSRS 기반 SRS + 일일 복습, 도메인②③ 추가.
- **Phase 4 — 평가·분석·동기(3주):** Assessment/Rubric 숙달 판정, Analytics 대시보드, Motivation 알림(PWA 푸시), 도메인④⑤.
- **Phase 5 — 콘텐츠 양산·다듬기(2~3주):** Content Generator로 시나리오/표현팩 확장, 접근성·성능·비용 튜닝, 베타.
- **Phase 6 — 베타·검증:** 실사용 학습자 대상 학습성과·리텐션·불안감소 검증, eval 회귀 안정화.

(병렬화 가능: 콘텐츠 생성·교육설계 트랙은 Phase 1부터 선행)

---

## 12. 기술 스택 (권장)

- **Frontend:** React + TypeScript, Tailwind, Vite, PWA(Service Worker), Web Audio API, WebSocket.
- **Backend:** Python FastAPI(또는 NestJS), WebSocket 게이트웨이, 비동기 작업 큐(Celery/RQ 또는 BullMQ).
- **AI/Agents:** Claude API(Opus 4.7/Sonnet 4.6/Haiku 4.5) + Claude Agent SDK 또는 LangGraph.
- **음성:** STT=Deepgram/Azure Speech, 발음평가=Azure Pronunciation Assessment, TTS=Azure Neural/ElevenLabs.
- **데이터:** Postgres + pgvector, Redis, S3 호환 스토리지.
- **인프라:** 컨테이너 + IaC, LLM 관측성(비용/지연 추적).

---

## 13. 비기능 요구사항

- **성능:** 음성 턴 체감 < 1.2s, 심층 피드백 비동기.
- **개인정보/보안:** 음성 데이터 동의·보존정책, PIPA/GDPR, 전송·저장 암호화. **성인 대상**(미성년 K-12 사교육 규제·MoE 등록 이슈 회피 — research 규제 섹션 반영).
- **접근성:** WCAG 2.1 AA, 발화 속도/자막/폰트 조절(시니어 학습자).
- **비용:** 모델 라우팅 + 프롬프트 캐싱 + 실시간 경량 모델로 단위 세션 비용 관리, 사용량 기반 가드.
- **신뢰성:** STT/TTS/LLM 장애 시 폴백(텍스트 모드), 재시도·서킷브레이커.

---

## 14. 리스크 & 대응

| 리스크 | 영향 | 대응 |
|---|---|---|
| 비원어민 악센트 STT 정확도 저하 | 오인식→잘못된 피드백 | 악센트 강건 ASR 벤치마크, 신뢰도 임계 시 재발화 유도 |
| 음성 왕복 지연 | 몰입·자신감 저해 | 부분 STT+Haiku+스트리밍 TTS, 심층 피드백 비동기 분리 |
| 과도한 오류 지적 → 불안 상승 | 정의적 여과 ↑ | Error Correction 톤·빈도 정책, 명시/암시 선택, 정서 코치 게이트 |
| LLM 출력 변동성 | 채점·피드백 신뢰성 | structured output + eval 회귀 + LLM-as-judge 검증 |
| LLM/음성 비용 | 운영비 | 라우팅·캐싱·세션 예산 모니터링 |
| 규제(미성년 사교육) | 법적 리스크 | 성인 대상 한정, 음성·개인정보 동의 체계 |

---

## 15. 산출물 & 다음 단계

**산출물:**
1. `docs/DEVELOPMENT_PLAN.md` — 본 개발계획서 전문.
2. [`docs/AGENTS.md`](./AGENTS.md) — 11개 에이전트의 역할·I/O 스키마·프롬프트 설계 가이드(상세).
3. [`docs/SKILLS.md`](./SKILLS.md) — A~D 4계층 스킬셋 체크리스트 + 각 스킬 구현 노트.

**구현 첫 착수점(Phase 0):** 레포 스캐폴딩 + Claude/STT/TTS 연동 스파이크 + DB 스키마 + 도메인① 시나리오 1종으로 음성 1턴 왕복 PoC.

### 검증(Verification) 방법
- 문서 산출물 3종이 생성되고, 에이전트 11종·스킬 4계층·5도메인·로드맵이 모두 포함되었는지 점검.
- (구현 단계 진입 시) 도메인① 음성 1턴 PoC로 STT→Claude→TTS 왕복 지연 < 1.2s, 발음점수 수신, 오류 카드 비동기 생성 확인.
