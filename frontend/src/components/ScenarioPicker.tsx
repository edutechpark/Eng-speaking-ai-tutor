import { useEffect, useMemo, useState } from "react";
import { DomainMeta, ScenarioMeta, fetchScenarios } from "../api/client";
import { NextActivity, fetchNextActivity } from "../api/curriculum";
import { MotivationCard, fetchMotivation } from "../api/motivation";
import { fetchDueCount } from "../api/srs";
import { LearnerProfile, saveAffectiveTone } from "../lib/profile";
import MotivationBanner from "./MotivationBanner";
import PushPrompt from "./PushPrompt";

/**
 * Scenario picker — surfaces the 5-domain curriculum (Backward Design) so the
 * learner sees the Can-Do goal BEFORE starting (Knowles: relevance & self-
 * direction). Recommendation badges are derived from the learner's CEFR:
 *   - "추천"  = scenario.cefr_target == learner.cefr (ZPD center)
 *   - "도전"  = above (i+1 stretch — only when learner ready)
 *   - "복습"  = below (consolidation)
 */
const CEFR_RANK: Record<string, number> = { A1: 1, A2: 2, B1: 3, B2: 4, C1: 5, C2: 6 };

type Badge = "추천" | "도전" | "복습";

function badgeFor(scenarioCefr: string, learnerCefr: string | null): Badge | null {
  if (!learnerCefr) return null;
  const s = CEFR_RANK[scenarioCefr] ?? 1;
  const l = CEFR_RANK[learnerCefr] ?? 1;
  if (s === l) return "추천";
  if (s > l) return "도전";
  return "복습";
}

const BADGE_STYLES: Record<Badge, string> = {
  추천: "bg-emerald-100 text-emerald-800",
  도전: "bg-amber-100 text-amber-800",
  복습: "bg-gray-100 text-gray-700",
};

export default function ScenarioPicker({
  profile, onPick, onRetakePlacement, onReview, onDashboard,
  onLogin, onLogout, learnerEmail,
}: {
  profile: LearnerProfile | null;
  onPick: (s: ScenarioMeta) => void;
  onRetakePlacement: () => void;
  onReview: () => void;
  onDashboard: () => void;
  onLogin: () => void;
  onLogout: () => void;
  learnerEmail: string | null;
}) {
  const [domains, setDomains] = useState<DomainMeta[] | null>(null);
  const [error, setError] = useState("");
  const [recommendation, setRecommendation] = useState<NextActivity | null>(null);
  const [dueCount, setDueCount] = useState(0);
  const [motivation, setMotivation] = useState<MotivationCard | null>(null);

  useEffect(() => {
    fetchScenarios()
      .then((r) => setDomains(r.domains))
      .catch((e) => setError(e.message));
    fetchDueCount().then(setDueCount).catch(() => setDueCount(0));
    // Agent 8 — fetch once on entry; the tone is persisted to localStorage so
    // ConversationView / SrsReview pick it up without prop drilling.
    fetchMotivation()
      .then((card) => { setMotivation(card); saveAffectiveTone(card.tone); })
      .catch(() => setMotivation(null));
  }, []);

  // Agent 5 — fetch a single "today's recommendation" once the learner CEFR
  // and current SRS pressure are known. Soft-fail: if the LLM is unreachable,
  // the picker still works (the static badges below cover the self-directed
  // path). Wait for dueCount so Curriculum's G3 (force SRS review) fires
  // correctly when there's a backlog.
  useEffect(() => {
    if (!profile) return;
    fetchNextActivity({
      learnerCefr: profile.cefr_overall,
      dueSrsCount: dueCount,
    })
      .then(setRecommendation)
      .catch(() => setRecommendation(null));
  }, [profile?.cefr_overall, dueCount]);

  const allScenarios = useMemo(() => {
    if (!domains) return new Map<string, ScenarioMeta>();
    const m = new Map<string, ScenarioMeta>();
    for (const d of domains) for (const s of d.scenarios) m.set(s.id, s);
    return m;
  }, [domains]);

  if (error) {
    return (
      <div className="mx-auto max-w-xl p-4 text-center">
        <p className="text-red-600">⚠️ {error}</p>
      </div>
    );
  }
  if (!domains) {
    return <div className="mx-auto max-w-xl p-8 text-center text-gray-500">불러오는 중…</div>;
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5 p-4">
      <header className="flex items-start justify-between">
        <div>
          <p className="text-xs uppercase tracking-wide text-sky-600">오늘 어떤 장면을 연습할까요?</p>
          <h1 className="text-2xl font-bold text-sky-700">시나리오 선택</h1>
        </div>
        <div className="flex items-center gap-2">
          {/* Auth chip — minimal: small text + action, never blocks the picker. */}
          {learnerEmail ? (
            <div className="text-right">
              <span className="block max-w-[140px] truncate text-[11px] text-gray-600" title={learnerEmail}>
                {learnerEmail}
              </span>
              <button
                onClick={onLogout}
                className="text-[10px] text-gray-400 hover:text-sky-600 hover:underline"
              >
                로그아웃
              </button>
            </div>
          ) : (
            <button
              onClick={onLogin}
              className="rounded-full border border-gray-200 px-3 py-1 text-xs text-gray-600 hover:bg-gray-50"
            >
              로그인
            </button>
          )}
          <button
            onClick={onDashboard}
            className="rounded-full border border-sky-200 px-3 py-1 text-xs font-medium text-sky-700 hover:bg-sky-50"
          >
            📊 진척
          </button>
          {dueCount > 0 && (
            <button
              onClick={onReview}
              className="rounded-full bg-amber-500 px-3 py-1 text-xs font-medium text-white hover:bg-amber-600"
            >
              🔁 복습 {dueCount}개
            </button>
          )}
          {profile && (
            <div className="text-right">
              <span className="inline-block rounded-full bg-sky-50 px-2 py-0.5 text-xs font-medium text-sky-700">
                내 수준 · CEFR {profile.cefr_overall}
              </span>
              <button
                onClick={onRetakePlacement}
                className="block text-[10px] text-gray-400 hover:text-sky-600 hover:underline"
              >
                재진단
              </button>
            </div>
          )}
        </div>
      </header>

      <PushPrompt />

      {motivation && (
        <MotivationBanner
          card={motivation}
          onCta={() => {
            // CTA routing: review-themed states open the review queue if any
            // items are due; otherwise jump straight into the recommendation.
            const routesToReview =
              motivation.state === "overwhelmed" ||
              motivation.state === "streak_at_risk";
            if (routesToReview && dueCount > 0) {
              onReview();
            } else if (recommendation) {
              const s = allScenarios.get(recommendation.scenario_id);
              if (s) onPick(s);
            }
          }}
        />
      )}

      {recommendation && allScenarios.get(recommendation.scenario_id) && (
        <section className="rounded-xl border-2 border-sky-200 bg-gradient-to-br from-sky-50 to-white p-4 shadow-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-sky-600">
            오늘의 추천
          </p>
          <p className="mt-1 text-lg font-semibold text-gray-900">
            {allScenarios.get(recommendation.scenario_id)!.title}
          </p>
          <p className="mt-1 text-sm text-gray-700">💬 {recommendation.rationale_ko}</p>
          <div className="mt-2 flex items-center gap-2 text-xs text-gray-500">
            <span className="rounded bg-white px-1.5 py-0.5">⏱ 약 {recommendation.estimated_minutes}분</span>
            <span className="rounded bg-white px-1.5 py-0.5">CEFR {recommendation.target_cefr}</span>
            {recommendation.include_srs_review && (
              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-800">🔁 복습 포함</span>
            )}
          </div>
          <button
            onClick={() => onPick(allScenarios.get(recommendation.scenario_id)!)}
            className="mt-3 w-full rounded-full bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700"
          >
            바로 시작하기
          </button>
        </section>
      )}

      {domains.map((d) => (
        <section key={d.number}>
          <p className="mb-2 text-sm font-medium text-gray-700">
            <span className="mr-1 text-sky-500">{romanize(d.number)}.</span>{d.name}
          </p>
          <ul className="space-y-2">
            {d.scenarios.map((s) => {
              const badge = badgeFor(s.cefr_target, profile?.cefr_overall ?? null);
              return (
                <li key={s.id}>
                  <button
                    onClick={() => onPick(s)}
                    className="w-full rounded-lg border bg-white p-3 text-left shadow-sm hover:border-sky-300 hover:shadow"
                  >
                    <div className="flex items-center gap-2">
                      <p className="flex-1 font-medium text-gray-900">{s.title}</p>
                      <span className="rounded bg-gray-50 px-1.5 py-0.5 text-[10px] text-gray-600">
                        {s.cefr_target}
                      </span>
                      {badge && (
                        <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${BADGE_STYLES[badge]}`}>
                          {badge}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-gray-500">🎯 {s.can_do}</p>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ))}

    </div>
  );
}

function romanize(n: number): string {
  return ["", "①", "②", "③", "④", "⑤"][n] ?? `${n}`;
}
