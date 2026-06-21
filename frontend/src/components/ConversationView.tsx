import { useState } from "react";
import { MasteryVerdict, finishSession } from "../api/assessment";
import {
  ChatTurn, FeedbackBundle, HintCard as HintData, ScenarioMeta,
  fetchHint, sendTextTurn, sendVoiceTurn,
} from "../api/client";
import { speak, useVoiceRecorder } from "../hooks/useVoiceRecorder";
import { LearnerProfile, loadAffectiveTone } from "../lib/profile";
import { markSessionFinishedAndShouldPrompt } from "../lib/surveyTrigger";
import AffectiveSurvey from "./AffectiveSurvey";
import FeedbackPanel from "./FeedbackPanel";
import HintCardView from "./HintCard";
import MasteryModal from "./MasteryModal";

type Props = {
  profile: LearnerProfile | null;
  scenario: ScenarioMeta;
  onChangeScenario: () => void;
  onRetakePlacement: () => void;
};

export default function ConversationView({
  profile, scenario, onChangeScenario, onRetakePlacement,
}: Props) {
  const [turns, setTurns] = useState<ChatTurn[]>([
    { role: "assistant", content: scenario.opening_line },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<FeedbackBundle | null>(null);
  const [hint, setHint] = useState<HintData | null>(null);
  const [verdict, setVerdict] = useState<MasteryVerdict | null>(null);
  const [showSurvey, setShowSurvey] = useState(false);
  // Accumulate target expressions used across this session for Assessment.
  const [usedExpressions, setUsedExpressions] = useState<string[]>([]);
  const { recording, start, stop } = useVoiceRecorder();
  // CEFR from placement feeds Conversation Partner's i+1 adaptation; default
  // to A1 if the learner skipped placement.
  const cefr = profile?.cefr_overall ?? "A1";
  // Affective tone from Agent 8 (set on the Picker page). Feeds the system
  // prompt's dynamic block AND Error Correction's anxiety gate (show_now).
  const affectiveTone = loadAffectiveTone();

  async function pushUserText(userText: string) {
    if (!userText.trim() || busy) return;
    setBusy(true);
    const history = turns;
    setTurns((t) => [...t, { role: "user", content: userText }]);
    setInput("");
    setFeedback(null);
    try {
      const res = await sendTextTurn({
        scenarioId: scenario.id,
        userText,
        cefr,
        affectiveTone,
        history,
      });
      setTurns((t) => [...t, { role: "assistant", content: res.reply_text }]);
      speak(res.reply_text);
      setFeedback(res.feedback);
      if (res.used_expressions.length)
        setUsedExpressions((u) => Array.from(new Set([...u, ...res.used_expressions])));
    } catch (e) {
      setTurns((t) => [...t, { role: "assistant", content: `⚠️ ${(e as Error).message}` }]);
    } finally {
      setBusy(false);
    }
  }

  async function handleMic() {
    if (recording) {
      setBusy(true);
      setFeedback(null);
      const audio = await stop();
      try {
        // Append an empty assistant bubble first; deltas append into it.
        setTurns((t) => [...t, { role: "assistant", content: "" }]);
        const res = await sendVoiceTurn({
          scenarioId: scenario.id,
          cefr,
          affectiveTone,
          audio,
          onTranscript: (text) =>
            setTurns((t) => {
              const copy = [...t];
              copy.splice(copy.length - 1, 0, { role: "user", content: text });
              return copy;
            }),
          onReplyDelta: (chunk) =>
            setTurns((t) => {
              const copy = [...t];
              const idx = copy.length - 1;
              copy[idx] = { ...copy[idx], content: copy[idx].content + chunk };
              return copy;
            }),
          onReplyDone: ({ text, used_expressions }) => {
            speak(text);
            if (used_expressions.length)
              setUsedExpressions((u) => Array.from(new Set([...u, ...used_expressions])));
          },
        });
        setFeedback(res.feedback);
      } catch (e) {
        setTurns((t) => [...t, { role: "assistant", content: `⚠️ ${(e as Error).message}` }]);
      } finally {
        setBusy(false);
      }
    } else {
      await start();
    }
  }

  async function handleFinish() {
    if (busy) return;
    setBusy(true);
    try {
      const v = await finishSession({
        scenarioId: scenario.id,
        turns,
        usedExpressions,
      });
      setVerdict(v);
    } catch (e) {
      setTurns((t) => [...t, { role: "assistant", content: `⚠️ ${(e as Error).message}` }]);
    } finally {
      setBusy(false);
    }
  }

  async function handleHint() {
    if (busy) return;
    try {
      const card = await fetchHint({
        scenarioId: scenario.id, cefr, affectiveTone: "ok", history: turns,
      });
      setHint(card);
    } catch (e) {
      setTurns((t) => [...t, { role: "assistant", content: `⚠️ ${(e as Error).message}` }]);
    }
  }

  return (
    <div className="mx-auto flex h-full max-w-2xl flex-col p-4">
      <header className="mb-3 flex items-start justify-between gap-2">
        <div>
          <p className="text-xs text-sky-600">
            <button onClick={onChangeScenario} className="hover:underline">
              ← 장면 바꾸기
            </button>
          </p>
          <h1 className="text-lg font-semibold text-sky-700">{scenario.title}</h1>
          <p className="text-sm text-gray-500">🎯 {scenario.can_do}</p>
        </div>
        <div className="text-right">
          <span className="inline-block rounded-full bg-sky-50 px-2 py-0.5 text-xs font-medium text-sky-700">
            CEFR {cefr} · 장면 {scenario.cefr_target}
          </span>
          <button
            onClick={onRetakePlacement}
            className="block text-[10px] text-gray-400 hover:text-sky-600 hover:underline"
          >
            재진단
          </button>
        </div>
      </header>

      <div className="flex-1 space-y-2 overflow-y-auto rounded-lg bg-gray-50 p-3">
        {turns.map((t, i) => (
          <div
            key={i}
            className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm ${
              t.role === "user"
                ? "ml-auto bg-sky-600 text-white"
                : "bg-white text-gray-800 shadow"
            }`}
          >
            {t.content}
          </div>
        ))}
      </div>

      <FeedbackPanel feedback={feedback} />
      {hint && <HintCardView hint={hint} onClose={() => setHint(null)} />}
      {verdict && (
        <MasteryModal
          verdict={verdict}
          onContinue={() => {
            // Decide if it's time to ask the affective survey. If yes, show
            // the survey AFTER the mastery modal closes — never stack two
            // modals at once.
            const prompt = markSessionFinishedAndShouldPrompt();
            setVerdict(null);
            if (prompt) setShowSurvey(true);
            else onChangeScenario();
          }}
        />
      )}
      {showSurvey && (
        <AffectiveSurvey
          onClose={() => { setShowSurvey(false); onChangeScenario(); }}
        />
      )}

      <div className="mt-3 flex items-center gap-2">
        <button
          onClick={handleHint}
          disabled={busy}
          className="rounded-full border border-amber-300 px-3 py-2 text-xs text-amber-800 hover:bg-amber-50 disabled:opacity-50"
        >
          💡 힌트
        </button>
        <button
          onClick={handleFinish}
          disabled={busy || !turns.some((t) => t.role === "user")}
          className="rounded-full border border-emerald-300 px-3 py-2 text-xs text-emerald-800 hover:bg-emerald-50 disabled:opacity-50"
          title="이 장면 마무리하고 평가 받기"
        >
          ✅ 마무리
        </button>
        <button
          onClick={handleMic}
          disabled={busy && !recording}
          className={`rounded-full px-4 py-2 text-sm font-medium text-white ${
            recording ? "bg-red-500" : "bg-sky-600"
          } disabled:opacity-50`}
        >
          {recording ? "■ 정지" : "🎤 말하기"}
        </button>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && pushUserText(input)}
          placeholder="또는 여기에 영어로 입력…"
          className="flex-1 rounded-full border px-4 py-2 text-sm outline-none focus:border-sky-500"
        />
        <button
          onClick={() => pushUserText(input)}
          disabled={busy}
          className="rounded-full bg-gray-800 px-4 py-2 text-sm text-white disabled:opacity-50"
        >
          전송
        </button>
      </div>
    </div>
  );
}
