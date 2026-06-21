# 스킬셋 도출 & 구현 노트 (SKILLS.md)

> [`DEVELOPMENT_PLAN.md`](./DEVELOPMENT_PLAN.md) §7을 구현 체크리스트로 확장.
> 4계층(A~D)으로 분류하고, 각 스킬의 **목적 · 사용 에이전트 · 구현 노트 · 권장 도구**를 정리한다.
> 체크박스는 구현 진척 추적용.

---

## A. Claude / LLM 연동 스킬

| 스킬 | 목적 | 사용 에이전트 | 권장 도구/구현 노트 |
|---|---|---|---|
| ☐ Tool Use(함수 호출) | 외부 시스템 호출(발음점수·SRS·숙달) | 0,3,4,6,10 | Anthropic SDK `tools`. 함수는 멱등성·타임아웃 처리 |
| ☐ Structured Output | 스키마 강제 추출 | 2,3,4,5,10 | `ErrorReport`/`CEFREstimate`/`PronunciationFeedback`/`MasteryVerdict`/`NextActivity` JSON 스키마. 검증 실패 시 재시도 |
| ☐ Prompt Caching | 시스템·교안·프로필 캐시 → 비용/지연↓ | 전체 | 캐시 블록 분리: ①에이전트 시스템 프롬프트 ②도메인 교안/표현팩 ③학습자 장기 프로필 |
| ☐ 모델 라우팅 | 작업별 비용/품질 최적화 | 0(라우터) | Haiku 4.5(실시간)·Sonnet 4.6(균형)·Opus 4.7(심층) |
| ☐ 멀티 에이전트 오케스트레이션 | 역할 분리·협업 | 0 | Claude Agent SDK subagent 또는 LangGraph 상태머신 |
| ☐ 컨텍스트 관리 | 장기 세션 토큰 절감 | 0,1 | 롤링 윈도우 + 대화 요약, 최근 N턴만 원문 유지 |
| ☐ 가드레일/안전 | 톤·주제·인젝션 방지 | 전체 | 시스템/사용자 경계, 콘텐츠 필터, 톤 가드(Agent 8) |
| ☐ LLM-as-judge eval | 채점 일관성 검증 | 10 | 골든셋 회귀, 모델 업그레이드 게이트 |
| ☐ 스트리밍 응답 | 저지연 체감 | 1 | 토큰 스트리밍 → TTS 청크 재생 파이프 |

## B. 음성 · 언어처리 스킬

| 스킬 | 목적 | 사용 에이전트 | 권장 도구/구현 노트 |
|---|---|---|---|
| ☐ 스트리밍 STT(ASR) | 실시간 음성→텍스트 | 입력 파이프 | Deepgram/Azure Speech/Whisper. **비원어민 악센트 강건성** 벤치마크 필수, 부분 인식으로 지연↓ |
| ☐ 발음 평가 | 음소·단어·운율 점수 | 4 | **Azure Pronunciation Assessment**(정확도·유창성·완성도·운율, phoneme-level) |
| ☐ Neural TTS | 텍스트→음성 응답 | 출력 파이프 | Azure Neural/ElevenLabs/Google. 스트리밍·속도조절(초급 느린발화)·보이스 선택 |
| ☐ 음소/발음 사전 | L1(한국어) 빈출 오류 룰 | 4 | ARPAbet/IPA 매핑, /r-l/·/f-p/·/θ-s/·/v-b/·어말자음·강세 룰, 미니멀 페어 DB |
| ☐ VAD·바지인 | 발화 구간·끼어들기 | 입력 파이프 | Web Audio API + VAD, barge-in으로 자연스러운 턴테이킹 |
| ☐ CEFR 텍스트 난이도 측정 | i+1 발화 조절 | 1,5 | 어휘 빈도(예: CEFR-J/EVP) + 문장 복잡도 지표 |

## C. 교육공학 · 학습설계 스킬

| 스킬 | 목적 | 사용 에이전트 | 권장 도구/구현 노트 |
|---|---|---|---|
| ☐ CEFR/ACTFL Can-Do 매핑 | 도메인×레벨 능력 정의 | 2,5,10 | 5도메인 × A1~B1 Can-Do 문장표, 측정 가능하게 |
| ☐ 루브릭 설계 | 다축 채점 | 10 | 과업달성·정확성·유창성·발음·상호작용 4~5축, 4점 척도 |
| ☐ 간격 반복(FSRS/SM-2) | 복습 스케줄 | 6 | FSRS 권장(SM-2 대비 적응적). 표현 단위 상태 추적 |
| ☐ 스캐폴딩 단계화 | 비계 제공·제거 | 1,5 | 힌트 단계: 단어→구문→모범답안, 숙달 시 fading |
| ☐ 진단·형성평가 설계 | 배치·세션 평가 | 2,7,10 | 온보딩 배치 테스트 + 세션별 형성평가 루프 |
| ☐ TBLT 과업 설계 | 실생활 전이 | 9 | 과업 중심(목표 산출물 명시), 맥락 변형으로 전이 |
| ☐ 인지부하·UX 학습설계 | 부하 관리 | UI/1 | 한 화면 한 과업, 음성+최소 텍스트(모달리티 원칙) |
| ☐ 정의적 여과 설계 | 불안↓ | 8, UI | 비평가 톤, 안전지대 UX, 진척의 긍정 프레이밍 |

## D. 플랫폼 · 엔지니어링 스킬

| 스킬 | 목적 | 권장 도구/구현 노트 |
|---|---|---|
| ☐ 프론트엔드(웹/PWA) | 반응형·오프라인 복습 | React+TS, Tailwind, Vite, Service Worker, Web Audio API, WebSocket, WCAG 2.1 AA |
| ☐ 백엔드/게이트웨이 | 세션·음성 스트림 중계 | FastAPI(또는 NestJS), WebSocket 게이트웨이, 인증(OAuth/이메일), 레이트리밋 |
| ☐ 비동기 작업 큐 | 교정·분석·SRS 위임 | Celery/RQ(Python) 또는 BullMQ(Node) |
| ☐ 데이터 계층 | 학습자·표현·분석 저장 | Postgres + pgvector(표현/RAG), Redis(세션캐시), S3 호환(오디오) |
| ☐ DevOps·관측성 | 배포·LLM 추적 | 컨테이너+IaC, CI/CD, LLM 호출/지연/비용 트레이싱, 대시보드 |
| ☐ 보안·컴플라이언스 | 개인정보·음성데이터 | PIPA/GDPR, 음성 보존·동의, 전송/저장 암호화, **성인 대상**(미성년 사교육 규제 회피) |
| ☐ 테스트 | 품질 회귀 | LLM eval 골든셋, 음성 파이프라인 통합 테스트, E2E(음성 1턴 PoC) |
| ☐ 비용 가드 | 운영비 관리 | 모델 라우팅+캐싱+세션 예산, 사용량 알림 |

---

## 스킬 → 에이전트 매핑 요약

| 에이전트 | 핵심 의존 스킬 |
|---|---|
| 0 Orchestrator | 모델 라우팅, 멀티에이전트 오케스트레이션, 컨텍스트 관리, 가드레일 |
| 1 Conversation Partner | 스트리밍 응답, CEFR 난이도 측정, 스캐폴딩, TTS |
| 2 Diagnostic | Structured Output, CEFR Can-Do 매핑, 진단평가 설계 |
| 3 Error Correction | Structured Output, 루브릭, 정의적 여과 설계 |
| 4 Pronunciation Coach | 발음 평가, 음소 사전, Tool Use |
| 5 Curriculum/Path | Can-Do 매핑, 스캐폴딩, CEFR 난이도 측정 |
| 6 Spaced Repetition | FSRS, Tool Use, TBLT 맥락 변형 |
| 7 Learning Analytics | 형성평가, 데이터 계층, 관측성 |
| 8 Motivation/Affective | 정의적 여과 설계, 푸시(PWA), 톤 가드 |
| 9 Content Generator | TBLT 과업 설계, 루브릭, Backward Design |
| 10 Assessment/Rubric | 루브릭, LLM-as-judge eval, 완전학습 게이트 |

---

## 구현 우선순위 (로드맵 연계)

- **Phase 0~1 (코어):** A(Tool Use·Structured·Caching·라우팅·오케스트레이션·스트리밍), B(STT·TTS·VAD), D(프론트/백/데이터/관측성).
- **Phase 2 (진단·발음·교정):** B(발음평가·음소사전), C(Can-Do·루브릭·진단평가), A(LLM-as-judge).
- **Phase 3 (적응·기억):** C(FSRS·스캐폴딩·난이도측정), A(컨텍스트 관리).
- **Phase 4~5 (평가·동기·콘텐츠):** C(TBLT·정의적여과), 동기/푸시, 콘텐츠 생성 배치.
