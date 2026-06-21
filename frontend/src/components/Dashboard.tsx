import { useEffect, useState } from "react";
import { Dashboard as DashboardData, fetchDashboard } from "../api/analytics";
import { LearnerProfile } from "../lib/profile";

/**
 * Learner dashboard — Agent 7's snapshot rendered as a one-screen summary.
 * Pedagogy: lead with EFFORT (streak, sessions) so even a tough week feels
 * worthwhile; numbers come BEFORE weaknesses; insight closes with one
 * concrete next step. No charts library — small SVG bars keep payload minimal
 * for the PWA.
 */
export default function Dashboard({
  profile, onBack,
}: { profile: LearnerProfile | null; onBack: () => void }) {
  const cefr = profile?.cefr_overall ?? "A1";
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchDashboard(cefr).then(setData).catch((e) => setError(e.message));
  }, [cefr]);

  if (error) {
    return (
      <div className="mx-auto max-w-xl p-4 text-center">
        <p className="text-red-600">⚠️ {error}</p>
        <button onClick={onBack} className="mt-3 text-sky-600 hover:underline">
          돌아가기
        </button>
      </div>
    );
  }
  if (!data) {
    return <div className="mx-auto max-w-xl p-8 text-center text-gray-500">불러오는 중…</div>;
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5 p-4">
      <header className="flex items-start justify-between">
        <div>
          <p className="text-xs uppercase tracking-wide text-sky-600">진척 대시보드</p>
          <h1 className="text-2xl font-bold text-sky-700">내 영어 학습</h1>
        </div>
        <button
          onClick={onBack}
          className="text-xs text-gray-500 hover:underline"
        >
          ← 시나리오로
        </button>
      </header>

      {/* Insight banner */}
      {data.insight_ko && (
        <p className="rounded-xl bg-gradient-to-br from-sky-100 to-emerald-50 p-4 text-sm font-medium text-gray-800">
          💬 {data.insight_ko}
        </p>
      )}

      {/* Effort tiles */}
      <section className="grid grid-cols-4 gap-2 text-center">
        <Tile label="CEFR" value={data.cefr_overall} />
        <Tile label="연속" value={`${data.streak_days}일`} />
        <Tile label="7일 세션" value={`${data.sessions_last_7d}`} />
        <Tile label="복습 대기" value={`${data.srs_due_today}`} highlight={data.srs_due_today > 0} />
      </section>

      {/* Weekly numbers */}
      <section className="grid grid-cols-2 gap-2">
        <Tile label="이번 주 시간" value={`${data.minutes_last_7d.toFixed(1)}분`} />
        <Tile label="이번 주 평균 점수" value={`${data.avg_score_last_7d.toFixed(0)} / 100`} />
      </section>

      {/* Domain mastery */}
      <section>
        <p className="mb-2 text-sm font-medium text-gray-700">도메인별 진척</p>
        <ul className="space-y-2">
          {data.mastery_by_domain.map((d) => (
            <li key={d.number} className="rounded-lg border bg-white p-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-gray-800">
                  <span className="mr-1 text-sky-500">{romanize(d.number)}</span>
                  {d.name}
                </span>
                <span className="text-xs text-gray-500">
                  {d.mastered} / {d.total} 마스터
                </span>
              </div>
              <div className="mt-2 h-1.5 w-full rounded-full bg-gray-100">
                <div
                  className="h-1.5 rounded-full bg-emerald-500 transition-all"
                  style={{ width: `${d.pct}%` }}
                />
              </div>
              {d.attempted > d.mastered && (
                <p className="mt-1 text-[10px] text-gray-400">
                  시도 {d.attempted}회 · 마스터 {d.mastered}회
                </p>
              )}
            </li>
          ))}
        </ul>
      </section>

      {/* Weak areas */}
      {data.weak_areas.length > 0 && (
        <section>
          <p className="mb-1 text-sm font-medium text-amber-700">앞으로 다듬을 부분</p>
          <ul className="ml-4 list-disc text-sm text-gray-700">
            {data.weak_areas.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        </section>
      )}
    </div>
  );
}

function Tile({
  label, value, highlight,
}: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className={`rounded-lg border p-2 ${highlight ? "border-amber-300 bg-amber-50" : "bg-white"}`}>
      <p className="text-[10px] uppercase tracking-wide text-gray-500">{label}</p>
      <p className="mt-1 text-lg font-semibold text-gray-900">{value}</p>
    </div>
  );
}

function romanize(n: number): string {
  return ["", "①", "②", "③", "④", "⑤"][n] ?? `${n}`;
}
