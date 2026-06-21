import { MotivationCard } from "../api/motivation";

/**
 * Top-of-picker warm message from Agent 8. Color expresses the affective
 * tone the system is adopting, so the visual register matches the copy:
 *   anxious -> rose (gentlest)
 *   ok      -> sky  (neutral warm)
 *   confident -> emerald (celebratory)
 */
const TONE_CLASSES: Record<string, string> = {
  anxious:    "from-rose-50 to-white border-rose-200 text-rose-800",
  ok:         "from-sky-50 to-white border-sky-200 text-sky-800",
  confident:  "from-emerald-50 to-white border-emerald-200 text-emerald-800",
};

export default function MotivationBanner({
  card, onCta,
}: { card: MotivationCard; onCta: () => void }) {
  const classes = TONE_CLASSES[card.tone] ?? TONE_CLASSES.ok;
  return (
    <section className={`rounded-xl border bg-gradient-to-br p-4 ${classes}`}>
      <p className="text-sm font-medium leading-relaxed">{card.encouragement_ko}</p>
      <button
        onClick={onCta}
        className="mt-2 rounded-full bg-white px-4 py-1.5 text-xs font-medium text-gray-800 shadow-sm hover:shadow"
      >
        {card.cta_label_ko} →
      </button>
    </section>
  );
}
