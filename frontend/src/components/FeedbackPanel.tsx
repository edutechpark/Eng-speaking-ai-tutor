import { FeedbackBundle } from "../api/client";

/**
 * Deep-feedback panel — appears AFTER the reply (never blocks speech).
 * Honors the anxiety gate: when `error_report.show_now` is false the agent
 * has decided to fold errors into the session summary, so we hide them here.
 */
export default function FeedbackPanel({ feedback }: { feedback: FeedbackBundle | null }) {
  if (!feedback) return null;
  const { error_report, pronunciation, srs_enqueued } = feedback;

  const showErrors =
    error_report && error_report.show_now && error_report.errors.length > 0;
  const hasPraise = !!error_report?.praise;
  const hasPron =
    !!pronunciation &&
    (pronunciation.weak_phonemes.length > 0 ||
      pronunciation.word_focus.length > 0 ||
      pronunciation.prosody_note);

  if (!showErrors && !hasPraise && !hasPron && srs_enqueued.length === 0) return null;

  return (
    <div className="mt-3 space-y-2 rounded-lg border border-sky-100 bg-sky-50/60 p-3 text-sm">
      {hasPraise && (
        <p className="text-emerald-700">🎉 {error_report!.praise}</p>
      )}

      {showErrors && (
        <div>
          <p className="font-medium text-sky-700">살짝만 다듬어 볼까요</p>
          <ul className="mt-1 space-y-1">
            {error_report!.errors.map((e, i) => (
              <li key={i} className="text-gray-700">
                <span className="line-through text-gray-400">{e.span}</span>
                {" → "}
                <span className="font-medium text-gray-900">{e.correction}</span>
                <span className="ml-1 text-xs text-gray-500">({e.explanation_ko})</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {hasPron && (
        <div>
          <p className="font-medium text-sky-700">발음 코치</p>
          {pronunciation!.overall && (
            <p className="text-gray-700">{pronunciation!.overall}</p>
          )}
          {pronunciation!.weak_phonemes.length > 0 && (
            <p className="text-xs text-gray-600">
              집중할 소리: {pronunciation!.weak_phonemes.join(", ")}
            </p>
          )}
          {pronunciation!.minimal_pairs.length > 0 && (
            <p className="text-xs text-gray-600">
              드릴: {pronunciation!.minimal_pairs.join(" · ")}
            </p>
          )}
          {pronunciation!.prosody_note && (
            <p className="text-xs text-amber-700">💡 {pronunciation!.prosody_note}</p>
          )}
        </div>
      )}

      {srs_enqueued.length > 0 && (
        <p className="text-xs text-gray-500">
          🔁 복습 큐에 추가됨: {srs_enqueued.join(", ")}
        </p>
      )}
    </div>
  );
}
