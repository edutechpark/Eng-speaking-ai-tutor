# 멀티 에이전트 상세 설계 (AGENTS.md)

> [`DEVELOPMENT_PLAN.md`](./DEVELOPMENT_PLAN.md)의 §6을 구현 수준으로 확장한 문서.
> 각 에이전트의 **역할 · 트리거 · 입력 · 출력(JSON 스키마) · 권장 모델 · 프롬프트 설계 지침 · 교육이론 근거**를 정의한다.

## 0. 설계 원칙

1. **단일 책임:** 한 에이전트는 하나의 교육적 기능만 담당한다. 거대 프롬프트 금지.
2. **실시간/비동기 분리:** 대화 흐름을 막는 작업(응답 생성)은 실시간 경로, 분석·교정·채점은 비동기 경로.
3. **구조화 출력:** 사람에게 보이는 발화 외 모든 산출은 JSON 스키마로 강제(`tool_use`/structured output).
4. **정의적 여과 우선:** 모든 학습자-대면 출력은 Motivation/Affective 정책의 톤 가드를 통과한다.
5. **상태는 외부에:** 에이전트는 무상태(stateless)에 가깝게 두고, 학습자 상태는 DB/Orchestrator가 보유 → 캐시 친화적.

## 1. 오케스트레이션 토폴로지

```
                         ┌─────────────────────────────┐
   학습자 음성 ──STT──▶  │      Orchestrator (0)        │
                         │  상태 로드 · 라우팅 · 합성   │
                         └──┬─────────────┬─────────────┘
              실시간 경로   │             │  비동기 경로 (큐)
        ┌──────────────────┘             └────────────────────────┐
        ▼                                                          ▼
  Conversation Partner(1) ──TTS──▶ 학습자          Error Correction(3)
        ▲                                            Pronunciation Coach(4)
        │  (난이도/다음활동)                          Learning Analytics(7)
  Curriculum/Path(5) ◀── Assessment(10) ◀──────────  Spaced Repetition(6)
                                                      Motivation/Affective(8)
  Diagnostic(2): 온보딩/주기적 배치   ·   Content Generator(9): 오프라인 배치
```

- **실시간 경로 예산:** STT 부분인식 + Orchestrator 라우팅 + Conversation Partner(Haiku) + 스트리밍 TTS ≤ 1.2s.
- **비동기 경로:** 턴 종료/세션 종료 시 큐로 위임, 결과는 피드백 카드·대시보드·SRS 큐로 반영.

---

## 2. 에이전트 명세

### Agent 0 — Orchestrator (오케스트레이터)
- **역할:** 매 턴 라우팅, 세션 상태 관리, 실시간/비동기 작업 분배, 에이전트 출력 합성, 안전 가드.
- **트리거:** 모든 사용자 턴.
- **입력:** `learner_profile`, `session_state`, `current_utterance(text+STT meta)`, `domain/scenario`.
- **출력:**
```json
{
  "route": ["conversation_partner"],
  "async_jobs": ["error_correction", "pronunciation_coach"],
  "session_update": { "turn": 7, "affective_flag": "ok" }
}
```
- **모델:** `claude-sonnet-4-6`.
- **프롬프트 지침:** 라우팅 규칙은 결정적(rule-first)으로 처리하고 모호할 때만 LLM 판단. 절대 학습자에게 직접 말하지 않음(합성만).

### Agent 1 — Conversation Partner (대화 파트너) ★실시간 핵심
- **역할:** 시나리오 배역을 연기하며 자연스러운 대화를 이어간다. CEFR+1 수준으로 발화(i+1), 침묵·짧은 발화 시 부드럽게 유도.
- **트리거:** 일반 대화 턴.
- **입력:** `utterance`, `scenario`, `learner_cefr`, `recent_turns(자동 요약)`, `affective_tone`, `stt_confidence`.
- **출력:**
  - 실시간 발화 텍스트 — **스트리밍**(`respond_stream`, async generator → WS `reply.delta`).
  - 비스트리밍 대안 `respond()` (REST 텍스트 턴용).
  - 온디맨드 ZPD 비계 카드 `suggest_followup()` — `level_1_word`/`level_2_phrase`/`level_3_model_sentence`/`ko_note`.
- **모델:** `claude-haiku-4-5` (저지연). `complete_stream` → TTS 즉시 재생.
- **프롬프트 지침:**
  - 배역 일관성 유지, 한 번에 1~2문장(인지부하 관리).
  - 오류를 **즉시 명시 교정하지 않음** — 자연스러운 recast(예: 학습자 "I go yesterday" → "Oh, you *went* yesterday? Where did you go?").
  - 학습자보다 약간 높은 어휘 1~2개를 의도적으로 노출(i+1).
  - 평가·점수 언급 금지(정의적 여과).
  - **Swain pushed output:** 학습자 발화 ≤ `SHORT_UTTERANCE_WORD_THRESHOLD` 단어면 시스템 프롬프트에 *"open-ended"* 유도 라인 주입(동적 블록).
- **컨텍스트 관리:** `HISTORY_SUMMARIZE_AT`(12턴) 초과 시 오래된 턴을 Haiku로 1문장 요약 → `(previously: ...)` 어시스턴트 노트로 압축, 최근 `HISTORY_KEEP_LAST`(6턴) 원문 유지.
- **캐싱:** 페르소나/시나리오 블록만 `cache=True`(에페메랄). 학습자 상태·nudge는 비캐시.
- **구현:** `backend/app/agents/conversation_partner.py`.
- **근거:** Krashen(입력·정의적여과), Swain(출력 유도), Vygotsky(ZPD 단계화·fading).

### Agent 2 — Diagnostic / Placement (진단·배치)
- **역할:** 온보딩 및 주기적 CEFR 진단. 말하기 4축(어휘·문법·유창성·발음) 추정.
- **트리거:** 첫 사용, 일정 주기, 레벨 점프 의심 시.
- **입력:** 진단용 과업 발화 세트, 발음 점수.
- **출력:**
```json
{
  "cefr_overall": "A2",
  "skills": { "vocab": "A2", "grammar": "A1", "fluency": "A2", "pronunciation": "B1" },
  "strengths": ["...”], "weaknesses": ["과거시제", "관사"]
}
```
- **모델:** `claude-opus-4-7` (정확도 우선, 비실시간).
- **프롬프트 지침:** ACTFL/CEFR 기술자에 근거해 보수적으로 판정, 근거 인용. 단일 발화로 과대평가 금지.

### Agent 3 — Error Correction (오류 교정) ★비동기
- **역할:** 발화에서 문법·어휘·화행 오류를 탐지하고, 학습자 수준·정서 상태에 맞춰 명시/암시 피드백 전략을 결정.
- **트리거:** 턴 종료(비동기).
- **입력:** `utterance`, `context`, `learner_cefr`, `affective_state`, `error_history`.
- **출력 (`ErrorReport`):**
```json
{
  "errors": [
    { "span": "I go yesterday", "type": "tense",
      "correction": "I went yesterday",
      "explanation_ko": "과거의 일은 과거시제 went 를 씁니다.",
      "feedback_mode": "implicit_recast", "severity": "high" }
  ],
  "praise": "시간 표현을 정확히 썼어요!",
  "show_now": false
}
```
- **모델:** `claude-sonnet-4-6`.
- **프롬프트 지침:**
  - **선택과 집중:** 한 턴에 교정 1~2개(가장 의사소통을 방해하는 것). 과잉 교정 금지.
  - 불안 신호가 높으면 `show_now=false`로 세션 요약에만 반영.
  - 항상 칭찬 1개 동반(자기결정성·유능감).
- **근거:** Long(상호작용·recast), 정의적 여과.

### Agent 4 — Pronunciation Coach (발음 코치)
- **역할:** Azure Pronunciation Assessment의 음소·단어·운율 점수를 해석해 한국어 화자 맞춤 코칭/드릴 생성.
- **트리거:** 발음 점수 수신 시(비동기).
- **입력:** `pronunciation_scores(phoneme-level)`, `target_text`, `l1=ko`.
- **출력 (`PronunciationFeedback`):**
```json
{
  "weak_phonemes": ["/r/", "/θ/"],
  "word_focus": [{ "word": "really", "score": 42, "tip_ko": "혀끝을 입천장에 닿지 않게..." }],
  "minimal_pairs_drill": ["rice/lice", "think/sink"],
  "prosody_note": "문장 끝을 내려서 평서문 억양을..."
}
```
- **모델:** `claude-haiku-4-5`.
- **프롬프트 지침:** 한국어 L1 빈출 오류 룰(/r-l/, /f-p/, /θ-s/, /v-b/, 어말 자음, 강세)을 우선 진단. 추상적 설명 대신 구체적 조음 팁 + 미니멀 페어 드릴.
- **근거:** 명시적 발음 교수, 대조분석.

### Agent 5 — Curriculum / Path (커리큘럼·학습경로)
- **역할:** 5개 도메인을 학습자 목표·숙달 상태에 따라 시퀀싱하고 다음 활동을 추천. 난이도를 ZPD 내로 적응.
- **트리거:** 세션 시작, 활동 전환 시 (`POST /api/curriculum/next`).
- **입력:** `LearningState` — `learner_cefr`, `goal`, `mastery[]`, `recent_performance`, `due_srs_count`, `completed_scenario_ids`.
- **출력 (`NextActivity`):**
```json
{
  "domain": 4, "scenario_id": "d4_hotel_checkin", "target_cefr": "A2",
  "rationale_ko": "여행 도메인 첫 진입, 안전한 A2.",
  "include_srs_review": true, "estimated_minutes": 7
}
```
- **모델:** `claude-sonnet-4-6` (BALANCED), `temperature=0.2`.
- **프롬프트 지침:** 나선형 재등장(이전 도메인 표현 의도적 재노출), 한 세션 1과업 + SRS 복습. 과도한 난이도 점프 금지.
- **서버측 가드(LLM 출력과 무관하게 강제):**
  - **G1.** `scenario_id`가 화이트리스트(`AVAILABLE_SCENARIOS`)에 없으면 결정적 폴백(`_safe_default`).
  - **G2.** `target_cefr`가 학습자 CEFR로부터 1단계 초과면 거부 + 폴백 (A1→B1 점프 차단).
  - **G3.** `due_srs_count >= SRS_DUE_FORCE`(5)면 `include_srs_review=True` 강제.
  - **G4.** Cold start(이력 없음): 학습자 CEFR과 동일한 도메인 최저번호 시나리오 자동 선택.
- **구현:** `backend/app/agents/curriculum.py`, `backend/app/curriculum/{schema,store}.py`, `backend/app/api/curriculum.py`.
- **근거:** Backward Design, ZPD, 나선형 교육과정.

### Agent 6 — Spaced Repetition (간격 반복)
- **역할:** 표현·어휘 복습 일정 관리. **단순화 FSRS 알고리즘(코드)** 이 스케줄을 계산하고, LLM은 복습 문항(맥락 변형) 생성만.
- **트리거:**
  - 세션 종료 — API 레이어가 `Orchestrator.used_expressions`를 `SrsAgent.enqueue_used`로 적재 (멱등: 재사용은 스케줄 리셋하지 않음).
  - 일일 복습 — `GET /api/srs/due` (학습자 진입 시 헤더 배지 `🔁 복습 N개`).
- **입력:** 표현 이력(`SrsStore`), `Rating` ∈ {AGAIN, HARD, GOOD, EASY}.
- **출력:**
  - `due_items` — `[(SrsItem, context_variation_en), ...]` 맥락 변형 카드와 함께
  - `next_review_in_days` (review 후)
- **모델:** 스케줄=결정적 알고리즘(`app/srs/scheduler.py`), 문항 변형=`claude-haiku-4-5` (REALTIME) — LLM 미주입 시 결정적 스텁.
- **스케줄 동작:**
  - 사용 시점 enqueue: stability=1d, difficulty=0.3, 다음 복습=내일.
  - GOOD ×2.5, EASY ×4.0, HARD ×1.2, AGAIN ×0.2 (difficulty로 댐핑).
  - 경계: MIN=0.5d, MAX=365d, difficulty ∈ [0, 1].
- **닫힌 루프:** 대화 → `used_expressions` 감지 → SrsStore 적재 → `count_due` → Curriculum.G3 자동 발동(due≥5 시 복습 강제).
- **프롬프트 지침:** 같은 표현을 다른 맥락으로 출제(전이 촉진), 단순 반복 암기 지양.
- **구현:** `backend/app/agents/srs.py`, `backend/app/srs/{schema,scheduler,store}.py`, `backend/app/api/srs.py`.
- **근거:** Ebbinghaus 망각곡선, 완전학습, FSRS 알고리즘 계열.

### Agent 7 — Learning Analytics (학습 분석)
- **역할:** 이벤트 로그를 집계해 진척·연속학습일·세션 시간·약점 Top을 산출, ONE 한국어 인사이트 문장 합성.
- **트리거:** `GET /api/analytics/dashboard?learner_id=anon&cefr=A2` — Picker 헤더 `📊 진척` 진입 시.
- **입력 (4 소스 합성):**
  - `AnalyticsStore` 이벤트 로그 (turn_completed / session_finished / srs_review / placement_done / hint_requested)
  - `MasteryStore` (Agent 10 판정)
  - `SrsAgent.count_due` (Agent 6)
  - `LearnerProfile.cefr_overall` (Agent 2)
- **출력 (`DashboardSnapshot`):** cefr_overall · streak_days · sessions_last_7d · minutes_last_7d · avg_score_last_7d · srs_due_today · weak_areas[] · mastery_by_domain[] · **insight_ko** (한 줄)
- **모델:** 집계 = 순수 Python(`app/analytics/aggregator.py`), 인사이트 = `claude-sonnet-4-6` (BALANCED). LLM 미주입·실패 시 결정적 폴백.
- **공정 streak**: 오늘 또는 어제 기점 카운트 후 큰 값 반환 — 오늘 한 번 빠졌다고 연속이 0으로 무너지지 않음(habit-fair).
- **프롬프트 지침:** 성취 강조 우선, ONE 구체적 숫자 + ONE 다음 단계만, 50자 이내, 이모지·따옴표 금지.
- **구현:** `backend/app/agents/analytics.py`, `backend/app/analytics/{schema,store,aggregator}.py`, `backend/app/api/analytics.py`.
- **근거:** 형성평가, 자기결정성(유능감 가시화), Mayer 인지부하 (한 화면·한 인사이트).

### Agent 8 — Motivation / Affective (동기·정서 코치)
- **역할:** Analytics 활동 시그널을 정서 상태(6종)로 분류하고, 시스템 전체의 **affective_tone 단일 출처**가 됨. 격려·푸시 카피·CTA 라벨 생성.
- **트리거:** `GET /api/motivation/today` — 학습자가 Picker 화면 진입 시.
- **입력 (`ActivitySignals`):** streak_days · sessions_last_7d · avg_score_last_7d · srs_due_today · days_since_last_activity.
- **6개 상태 결정 트리(`signals.classify`, 순수 함수):**
  1. SRS due ≥ 10 → **OVERWHELMED** (백로그가 곧 활동 증거, first_day 우선 차단)
  2. 활동 0 + streak 0 → days_since≥7 면 **COMEBACK**, 아니면 **FIRST_DAY**
  3. 세션≥2 + avg_score<50 → **OVERWHELMED** (점수 기반)
  4. streak≥1 + 오늘 미활동 → **STREAK_AT_RISK**
  5. streak≥3 + avg_score≥80 → **CONFIDENT**
  6. streak≥3 → **MOMENTUM**
  7. else → **STREAK_BUILDING**
- **상태→톤 매핑(`TONE_BY_STATE`):** FIRST_DAY/OVERWHELMED/COMEBACK → `anxious`(부드러움), CONFIDENT → `confident`(도전), 나머지 → `ok`. LearnerProfile.affective_tone 어휘와 정확히 일치 → ConversationPartner의 시스템 프롬프트 동적 블록·ErrorCorrection의 show_now 게이트에 자동 흘러감.
- **출력 (`MotivationCard`):** state · tone · encouragement_ko (구체적 숫자 인용) · push_copy · cta_label_ko.
- **모델:** 분류는 결정적 알고리즘, 격려 카피 폴리시는 `claude-haiku-4-5` (REALTIME) optional — 미주입·실패 시 결정적 템플릿 사용. 모든 상태에 빈칸 없는 카피 보장.
- **프론트 통합:** ScenarioPicker가 진입 시 fetch → `saveAffectiveTone(card.tone)` 영속 → ConversationView·SrsReview가 `loadAffectiveTone()`으로 읽어 모든 API 호출에 동기화.
- **프롬프트 지침:** 진정성 있는 구체적 칭찬(숫자 인용), 압박 금지, 자율성 존중("~해보는 건 어때요?"). 푸시 카피는 짧고 긍정적.
- **구현:** `backend/app/agents/motivation.py`, `backend/app/affective/{schema,signals}.py`, `backend/app/api/motivation.py`.
- **근거:** 정의적 여과(Krashen), 자기결정성 이론(자율성·유능감·관계성), Habit formation.

### Agent 9 — Content Generator (콘텐츠 생성) — 오프라인 배치
- **역할:** 도메인×CEFR별 시나리오를 Backward Design으로 생성(런타임 아님). 인적 검수 후 자동 등록.
- **트리거:**
  - CLI: `python -m scripts.contentgen generate --domain 4 --cefr A2 --count 3`
  - REST(admin): `POST /api/admin/contentgen/generate` — 응답으로만 반환(자동 영속 X).
- **입력 (`ContentRequest`):** domain · cefr_target · count · can_do_hint · id_prefix.
- **출력 (`GeneratedBatch`):** `generated_at_iso`, `request`, `scenarios[]`, `approved`(기본 false), `rationale_en`. JSON 파일로 `app/content/generated/{filename}.json` 저장.
- **모델:** `claude-opus-4-7` (DEEP), `temperature=0.5` — 품질 > 지연.
- **Human-in-the-loop 게이트:** 파일의 `approved` 플래그가 검수 경계. `registry`는 `approved=true` 파일만 자동 로드. CLI `approve <filename>`로 플립.
- **정적 우선 충돌 정책:** 동일 id가 정적 카탈로그(`domainN_*.py`)에 이미 있으면 생성본은 무시됨 — 인적 작성 콘텐츠가 항상 우선.
- **보수적 검증(생성 단계 자동 폐기):** 각 시나리오는 `validate_scenario` 통과 필수 — id prefix `dN_` 일치, CEFR 정합, `key_expressions≥4`, 필수 필드 비어 있지 않음. 깨진 시나리오는 배치에서 자동 드롭(절대 raise 안 함).
- **프롬프트 지침:** Backward Design(Can-Do → 역할/장면 → 핵심표현 → opening_line), 실생활 전이, 문화 중립/포용. 제목·Can-Do는 한국어, 그 외는 영어.
- **구현:** `backend/app/agents/content_generator.py`, `backend/app/contentgen/schema.py`, `backend/app/content/generated_loader.py`, `backend/app/api/contentgen.py`, `backend/scripts/contentgen.py`.
- **근거:** ADDIE 개발 단계, Backward Design (Wiggins & McTighe).

### Agent 10 — Assessment / Rubric (평가·루브릭)
- **역할:** Can-Do 과업 수행을 4축 루브릭으로 채점하고 숙달 여부를 판정.
- **트리거:** Can-Do 과업 완료 시 — `POST /api/session/finish` (학습자가 ConversationView의 `✅ 마무리` 버튼을 누름).
- **입력:** `SessionPerformance` — scenario_id, cefr_target, can_do, turns(텍스트+선택적 pronunciation_avg), used_expressions, prior_mastery_attempts.
- **출력 (`MasteryVerdict`):**
```json
{ "scenario_id": "d1_first_meeting", "cefr_target": "A1",
  "scores": { "task": 4, "accuracy": 3, "fluency": 4, "pronunciation": 3 },
  "mastered": true, "missing": [], "rationale_ko": "...", "next_check_after_days": 3 }
```
- **모델:** `claude-opus-4-7` (DEEP), `temperature=0.1` — 채점은 정확도·일관성 우선.
- **서버측 임계 게이트(LLM 출력 위에 강제):** `is_mastery(scores)` —
  - `task >= TASK_MASTERY_MIN(=4)` AND
  - 나머지 모든 축 ≥ `PASSING_AXIS_SCORE(=3)`.
  - LLM이 후한 평가를 해도 task<4면 자동 거부. Bloom 완전학습.
- **닫힌 루프:** 판정 → MasteryStore upsert → 다음 `/api/curriculum/next` 호출 시 서버측 enrichment가 자동 주입 → Curriculum의 `mastery` 입력이 채워짐 (Agent 5 닫힌 루프 #2).
- **프롬프트 지침:** 보수적, 학습자 발화 한 구절 인용, "missing"은 구체·실행가능(예: "관사 사용 일관성" > "문법").
- **안전 폴백:** 빈 세션 / LLM JSON 파싱 실패 → 즉시 안전 기본값(모든 축 1, mastered=False) — LLM 토큰도 소비 않음.
- **구현:** `backend/app/agents/assessment.py`, `backend/app/assessment/{schema}.py`, `backend/app/api/assessment.py`.
- **근거:** Bloom 완전학습, ACTFL Can-Do 4-point rubric.

---

## 3. 공통 정책

- **안전 가드:** 모든 학습자-대면 출력은 톤 가드(Agent 8 정책) + 콘텐츠 안전 필터를 통과. 프롬프트 인젝션 방지(시스템/사용자 경계 명확화).
- **언어 정책:** 설명은 학습자 수준에 따라 한국어 비계 허용(A1~A2 다수), 발화 연습은 영어. 레벨 상승 시 한국어 비계 점진 제거(fading).
- **관측성:** 에이전트별 `trace_id`, 토큰, 지연, 비용 로깅. 출력 스키마 검증 실패 시 재시도/폴백.
- **eval:** 에이전트별 골든셋(입력→기대출력)으로 회귀 테스트, 모델 버전 업 시 필수 통과.
  구현: `backend/app/eval/`. 핵심 4개 에이전트(Diagnostic/Curriculum/Assessment/Error
  Correction)에 12개 골든 케이스, 6종 assertion(in_set/present/length/equals/matches/predicate).
  - **replay 모드(기본):** 저장된 LLM 출력으로 파서·게이트·폴백 end-to-end 검증. 결정적·오프라인.
  - **live 모드:** `ANTHROPIC_API_KEY` 있을 때 실 LLM 호출, 모델 업그레이드 회귀 감지.
  - CLI: `python -m scripts.eval run [--agent X] [--tag Y] [--live]`. Exit code = 실패 케이스 수.
