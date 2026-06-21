import { useState } from "react";
import { HintCard as HintData } from "../api/client";

/**
 * Scaffolding hint — reveals 3 levels progressively (word → phrase → model),
 * implementing Vygotsky-style fading. Levels appear only when requested so
 * confident learners don't get the full answer reflexively.
 */
export default function HintCardView({ hint, onClose }: { hint: HintData; onClose: () => void }) {
  const [reveal, setReveal] = useState(1);
  const items = [
    { label: "단어", value: hint.level_1_word },
    { label: "구문", value: hint.level_2_phrase },
    { label: "모범 문장", value: hint.level_3_model_sentence },
  ];
  return (
    <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">
      <div className="flex items-start justify-between">
        <p className="font-medium text-amber-800">힌트 카드</p>
        <button onClick={onClose} className="text-xs text-amber-700 hover:underline">
          닫기
        </button>
      </div>
      <ul className="mt-2 space-y-1">
        {items.slice(0, reveal).map((it, i) => (
          <li key={i} className="text-gray-800">
            <span className="mr-1 text-xs font-medium text-amber-700">[{it.label}]</span>
            {it.value}
          </li>
        ))}
      </ul>
      {hint.ko_note && (
        <p className="mt-1 text-xs text-gray-600">💬 {hint.ko_note}</p>
      )}
      {reveal < 3 && (
        <button
          onClick={() => setReveal((r) => r + 1)}
          className="mt-2 rounded-full bg-amber-200 px-3 py-1 text-xs text-amber-900 hover:bg-amber-300"
        >
          한 단계 더 보기
        </button>
      )}
    </div>
  );
}
