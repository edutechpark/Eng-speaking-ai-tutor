import { useEffect, useState } from "react";
import { DueItem, SrsRating, fetchDue, recordReview } from "../api/srs";
import { speak } from "../hooks/useVoiceRecorder";

/**
 * Daily SRS review — one card at a time. After rating, the next interval is
 * shown briefly so the learner sees their progress curve before moving on
 * (turns a chore into a small accomplishment loop).
 *
 * Pedagogy: each card surfaces a NEW context (Agent 6 context variation),
 * not the original sentence, so the learner exercises transfer instead of
 * rote recall — DEVELOPMENT_PLAN §10 + AGENTS.md §Agent 6.
 */
const RATINGS: { key: SrsRating; label: string; style: string }[] = [
  { key: "again", label: "다시", style: "bg-red-500 hover:bg-red-600" },
  { key: "hard",  label: "어려움", style: "bg-amber-500 hover:bg-amber-600" },
  { key: "good",  label: "괜찮음", style: "bg-emerald-500 hover:bg-emerald-600" },
  { key: "easy",  label: "쉬움", style: "bg-sky-500 hover:bg-sky-600" },
];

export default function SrsReview({ onDone }: { onDone: () => void }) {
  const [items, setItems] = useState<DueItem[] | null>(null);
  const [error, setError] = useState("");
  const [index, setIndex] = useState(0);
  const [revealAnswer, setRevealAnswer] = useState(false);
  const [lastInterval, setLastInterval] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchDue(10)
      .then((r) => setItems(r.items))
      .catch((e) => setError(e.message));
  }, []);

  async function rate(rating: SrsRating) {
    if (!items || busy) return;
    const it = items[index];
    setBusy(true);
    try {
      const r = await recordReview({ expression: it.expression, rating });
      setLastInterval(r.next_review_in_days);
      // Brief pause so the learner sees the interval feedback, then advance.
      setTimeout(() => {
        setRevealAnswer(false);
        setLastInterval(null);
        setIndex((i) => i + 1);
        setBusy(false);
      }, 900);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  if (error) {
    return (
      <div className="mx-auto max-w-xl p-4 text-center">
        <p className="text-red-600">⚠️ {error}</p>
        <button onClick={onDone} className="mt-3 text-sky-600 hover:underline">
          돌아가기
        </button>
      </div>
    );
  }

  if (items === null) {
    return <div className="mx-auto max-w-xl p-8 text-center text-gray-500">불러오는 중…</div>;
  }

  if (items.length === 0) {
    return (
      <div className="mx-auto max-w-xl space-y-3 p-6 text-center">
        <p className="text-3xl">✨</p>
        <p className="text-lg font-semibold text-gray-800">오늘 복습할 표현이 없어요</p>
        <p className="text-sm text-gray-500">
          대화를 더 나누면 새 표현이 복습 큐에 자동으로 추가됩니다.
        </p>
        <button onClick={onDone} className="mt-2 rounded-full bg-sky-600 px-5 py-2 text-sm text-white">
          대화로 돌아가기
        </button>
      </div>
    );
  }

  if (index >= items.length) {
    return (
      <div className="mx-auto max-w-xl space-y-3 p-6 text-center">
        <p className="text-3xl">🎉</p>
        <p className="text-lg font-semibold text-gray-800">
          {items.length}개 표현 복습 완료!
        </p>
        <button onClick={onDone} className="mt-2 rounded-full bg-sky-600 px-5 py-2 text-sm text-white">
          대화로 돌아가기
        </button>
      </div>
    );
  }

  const it = items[index];
  return (
    <div className="mx-auto max-w-xl space-y-4 p-4">
      <header className="flex items-center justify-between">
        <p className="text-xs uppercase tracking-wide text-sky-600">
          오늘의 복습 · {index + 1} / {items.length}
        </p>
        <button onClick={onDone} className="text-xs text-gray-500 hover:underline">
          나중에 하기
        </button>
      </header>

      {/* Context variation — encourages transfer rather than rote recall */}
      <div className="rounded-xl border bg-white p-4 shadow">
        <p className="text-xs text-gray-500">상황</p>
        <p className="mt-1 text-base text-gray-900">{it.context_variation_en}</p>
        <button
          onClick={() => speak(it.context_variation_en)}
          className="mt-2 text-xs text-sky-600 hover:underline"
        >
          🔊 다시 듣기
        </button>
      </div>

      {/* Reveal-the-target card — Anki-style: try first, then reveal. */}
      <div className="rounded-xl border bg-amber-50 p-4">
        {revealAnswer ? (
          <>
            <p className="text-xs text-amber-700">정답 표현</p>
            <p className="mt-1 text-lg font-semibold text-gray-900">{it.expression}</p>
          </>
        ) : (
          <button
            onClick={() => setRevealAnswer(true)}
            className="w-full rounded-lg bg-white px-4 py-3 text-sm font-medium text-amber-800 hover:bg-amber-100"
          >
            먼저 답해 보고 정답 확인하기
          </button>
        )}
      </div>

      {revealAnswer && (
        <>
          <div className="grid grid-cols-4 gap-2">
            {RATINGS.map((r) => (
              <button
                key={r.key}
                onClick={() => rate(r.key)}
                disabled={busy}
                className={`rounded-lg px-2 py-3 text-sm font-medium text-white disabled:opacity-50 ${r.style}`}
              >
                {r.label}
              </button>
            ))}
          </div>
          {lastInterval !== null && (
            <p className="text-center text-xs text-gray-500">
              다음 복습: 약 {lastInterval.toFixed(1)}일 뒤
            </p>
          )}
        </>
      )}
    </div>
  );
}
