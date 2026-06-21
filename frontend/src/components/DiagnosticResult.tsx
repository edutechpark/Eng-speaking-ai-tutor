import { CEFREstimate } from "../api/diagnostic";

const SKILL_LABELS_KO: Record<string, string> = {
  vocab: "어휘",
  grammar: "문법",
  fluency: "유창성",
  pronunciation: "발음",
};

const CEFR_DESC_KO: Record<string, string> = {
  A1: "기초 — 익숙한 일상 표현",
  A2: "기초 — 간단한 정보 교환",
  B1: "중급 — 익숙한 주제로 자신 있게 대화",
  B2: "중상급 — 자연스러운 토론 가능",
  C1: "상급 — 유연하고 효과적인 표현",
  C2: "최상급 — 거의 원어민 수준",
};

export default function DiagnosticResult({
  estimate, onContinue, onRetake,
}: {
  estimate: CEFREstimate;
  onContinue: () => void;
  onRetake: () => void;
}) {
  return (
    <div className="mx-auto max-w-xl space-y-4 p-4">
      <header>
        <p className="text-xs uppercase tracking-wide text-sky-600">진단 결과</p>
        <h1 className="text-3xl font-bold text-sky-700">
          전반: {estimate.cefr_overall}
        </h1>
        <p className="text-sm text-gray-500">
          {CEFR_DESC_KO[estimate.cefr_overall] ?? ""}
        </p>
      </header>

      <section>
        <p className="mb-1 text-sm font-medium text-gray-700">스킬별 추정</p>
        <div className="grid grid-cols-4 gap-2 text-center">
          {Object.entries(estimate.skills).map(([k, v]) => (
            <div key={k} className="rounded-lg border bg-white p-2">
              <p className="text-xs text-gray-500">{SKILL_LABELS_KO[k] ?? k}</p>
              <p className="text-lg font-semibold text-sky-700">{v}</p>
            </div>
          ))}
        </div>
      </section>

      {estimate.strengths.length > 0 && (
        <section>
          <p className="text-sm font-medium text-emerald-700">강점</p>
          <ul className="ml-4 list-disc text-sm text-gray-700">
            {estimate.strengths.map((s, i) => <li key={i}>{s}</li>)}
          </ul>
        </section>
      )}

      {estimate.weaknesses.length > 0 && (
        <section>
          <p className="text-sm font-medium text-amber-700">앞으로 다듬을 부분</p>
          <ul className="ml-4 list-disc text-sm text-gray-700">
            {estimate.weaknesses.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        </section>
      )}

      {estimate.rationale_ko && (
        <p className="rounded-lg border border-sky-100 bg-sky-50/60 p-3 text-sm text-gray-700">
          💬 {estimate.rationale_ko}
        </p>
      )}

      <div className="flex items-center gap-2 pt-2">
        <button
          onClick={onContinue}
          className="flex-1 rounded-full bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700"
        >
          이 수준으로 대화 시작하기
        </button>
        <button
          onClick={onRetake}
          className="rounded-full border px-4 py-2 text-sm text-gray-600 hover:bg-gray-50"
        >
          다시 진단
        </button>
      </div>
    </div>
  );
}
