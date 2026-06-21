import { useState } from "react";
import { submitAffectiveSurvey } from "../api/survey";

/**
 * 1-5 Likert "how confident in your English right now?" prompt.
 *
 * Triggered every N finished sessions (see ``shouldShowSurvey`` in
 * ``lib/surveyTrigger.ts``) — frequent enough to spot a trend, rare enough
 * to stay un-naggy.
 */
const OPTIONS = [
  { value: 1, label: "1", emoji: "😣", caption: "매우 불안" },
  { value: 2, label: "2", emoji: "😟", caption: "조금 불안" },
  { value: 3, label: "3", emoji: "😐", caption: "보통" },
  { value: 4, label: "4", emoji: "🙂", caption: "괜찮음" },
  { value: 5, label: "5", emoji: "😄", caption: "매우 자신감" },
];

export default function AffectiveSurvey({ onClose }: { onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [chosen, setChosen] = useState<number | null>(null);
  const [note, setNote] = useState("");

  async function submit() {
    if (chosen === null || busy) return;
    setBusy(true);
    try {
      await submitAffectiveSurvey({
        confidence: chosen,
        note: note.trim() || undefined,
      });
    } catch {
      // Soft-fail — survey is optional telemetry; never block the learner.
    } finally {
      setBusy(false);
      onClose();
    }
  }

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/30 p-4 sm:items-center">
      <div className="w-full max-w-md rounded-2xl bg-white p-5 shadow-xl">
        <p className="text-sm font-medium text-gray-900">
          이번 주 영어 회화에 얼마나 자신 있나요?
        </p>
        <p className="mt-1 text-xs text-gray-500">
          잠깐의 응답이 저희가 코칭을 더 잘 맞춰드리는 데 도움이 됩니다.
        </p>
        <div className="mt-3 grid grid-cols-5 gap-1.5">
          {OPTIONS.map((o) => (
            <button
              key={o.value}
              onClick={() => setChosen(o.value)}
              className={`rounded-lg border p-2 text-center text-xs ${
                chosen === o.value
                  ? "border-sky-500 bg-sky-50 text-sky-700"
                  : "hover:border-sky-300"
              }`}
            >
              <span className="block text-lg">{o.emoji}</span>
              <span className="block">{o.caption}</span>
            </button>
          ))}
        </div>
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="(선택) 한 줄 코멘트"
          rows={2}
          maxLength={280}
          className="mt-3 w-full rounded-lg border p-2 text-sm outline-none focus:border-sky-500"
        />
        <div className="mt-3 flex gap-2">
          <button
            onClick={submit}
            disabled={busy || chosen === null}
            className="flex-1 rounded-full bg-sky-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "보내는 중…" : "보내기"}
          </button>
          <button
            onClick={onClose}
            className="rounded-full border px-4 py-2 text-sm text-gray-600 hover:bg-gray-50"
          >
            건너뛰기
          </button>
        </div>
      </div>
    </div>
  );
}
