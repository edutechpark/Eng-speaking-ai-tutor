import { MasteryVerdict } from "../api/assessment";

const AXIS_LABELS: Record<string, string> = {
  task: "과업 완수",
  accuracy: "정확성",
  fluency: "유창성",
  pronunciation: "발음",
};

function ScoreBar({ score }: { score: number }) {
  const pct = (score / 4) * 100;
  const color =
    score >= 4 ? "bg-emerald-500"
      : score >= 3 ? "bg-sky-500"
      : score >= 2 ? "bg-amber-500"
      : "bg-red-400";
  return (
    <div className="h-1.5 w-full rounded-full bg-gray-100">
      <div className={`h-1.5 rounded-full ${color}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

/**
 * Post-session mastery card. Honors Bloom mastery learning:
 *   - "mastered" badge ONLY when the server-side gate passed
 *     (task >= 4 AND every other axis >= 3).
 *   - When not mastered, surface the LLM-extracted "missing" items as
 *     concrete next steps — no vague "더 연습하세요" platitudes.
 */
export default function MasteryModal({
  verdict, onContinue,
}: { verdict: MasteryVerdict; onContinue: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-xl">
        <div className="text-center">
          {verdict.mastered ? (
            <>
              <p className="text-3xl">🎉</p>
              <p className="mt-1 text-lg font-bold text-emerald-700">마스터!</p>
              <p className="text-sm text-gray-500">이 장면을 자신 있게 수행했어요.</p>
            </>
          ) : (
            <>
              <p className="text-3xl">💪</p>
              <p className="mt-1 text-lg font-bold text-sky-700">좋은 시도였어요</p>
              <p className="text-sm text-gray-500">조금만 더 다듬으면 마스터입니다.</p>
            </>
          )}
        </div>

        <div className="mt-4 space-y-2">
          {Object.entries(verdict.scores).map(([axis, score]) => (
            <div key={axis}>
              <div className="flex justify-between text-xs">
                <span className="text-gray-600">{AXIS_LABELS[axis] ?? axis}</span>
                <span className="font-medium text-gray-800">{score} / 4</span>
              </div>
              <ScoreBar score={score} />
            </div>
          ))}
        </div>

        {verdict.missing.length > 0 && (
          <div className="mt-4 rounded-lg bg-amber-50 p-3">
            <p className="text-xs font-medium text-amber-800">앞으로 다듬을 부분</p>
            <ul className="ml-4 mt-1 list-disc text-sm text-gray-700">
              {verdict.missing.map((m, i) => <li key={i}>{m}</li>)}
            </ul>
          </div>
        )}

        {verdict.rationale_ko && (
          <p className="mt-3 rounded-lg border border-sky-100 bg-sky-50/60 p-3 text-sm text-gray-700">
            💬 {verdict.rationale_ko}
          </p>
        )}

        <p className="mt-3 text-center text-xs text-gray-400">
          {verdict.mastered
            ? `약 ${verdict.next_check_after_days}일 뒤 다른 맥락으로 확인해 봐요.`
            : `내일 다시 도전해 보세요.`}
        </p>

        <button
          onClick={onContinue}
          className="mt-4 w-full rounded-full bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700"
        >
          다음으로
        </button>
      </div>
    </div>
  );
}
