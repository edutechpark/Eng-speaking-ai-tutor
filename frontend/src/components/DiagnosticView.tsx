import { useEffect, useMemo, useState } from "react";
import {
  CEFREstimate, Probe, respondToProbe, startPlacement,
} from "../api/diagnostic";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition";
import { saveProfile } from "../lib/profile";
import { speak } from "../hooks/useVoiceRecorder";
import DiagnosticResult from "./DiagnosticResult";

type Stage = "intro" | "probing" | "scoring" | "done" | "error";

/**
 * 5-probe placement test (Diagnostic / Agent 2).
 *
 * Flow: intro → for each probe: prompt + record/typed answer → submit →
 * next probe OR final CEFR estimate (Opus 4.7). The estimate is persisted to
 * localStorage so the Conversation Partner can adapt at i+1 from then on.
 *
 * Voice input uses the browser Web Speech API when available (Chrome/Edge),
 * so the placement works today without a backend STT provider key.
 */
export default function DiagnosticView({ onDone }: { onDone: () => void }) {
  const [stage, setStage] = useState<Stage>("intro");
  const [sessionId, setSessionId] = useState<string>("");
  const [probe, setProbe] = useState<Probe | null>(null);
  const [total, setTotal] = useState(5);
  const [remaining, setRemaining] = useState(5);
  const [answer, setAnswer] = useState("");
  const [estimate, setEstimate] = useState<CEFREstimate | null>(null);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const speech = useSpeechRecognition({ lang: "en-US" });

  // While the mic is active, mirror the live transcript into the answer field.
  useEffect(() => {
    if (speech.listening && speech.transcript) setAnswer(speech.transcript);
  }, [speech.listening, speech.transcript]);

  const progress = useMemo(() => {
    const done = total - remaining;
    return { done, pct: Math.round((done / total) * 100) };
  }, [total, remaining]);

  async function begin() {
    setBusy(true);
    setErrorMsg("");
    try {
      const r = await startPlacement();
      setSessionId(r.session_id);
      setProbe(r.probe);
      setTotal(r.total_probes);
      setRemaining(r.total_probes);
      setStage("probing");
      speak(r.probe.prompt_en);   // read the prompt aloud (audio-first design)
    } catch (e) {
      setErrorMsg((e as Error).message);
      setStage("error");
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!probe || !answer.trim() || busy) return;
    if (speech.listening) speech.stop();
    setBusy(true);
    try {
      const r = await respondToProbe({
        sessionId, probeId: probe.id, text: answer.trim(),
      });
      setAnswer("");
      speech.reset();
      if (r.estimate) {
        setEstimate(r.estimate);
        saveProfile(r.estimate);   // feeds Conversation Partner i+1 next session
        setStage("done");
      } else if (r.next_probe) {
        setProbe(r.next_probe);
        setRemaining(r.remaining);
        speak(r.next_probe.prompt_en);
      } else {
        // No next probe and no estimate -> backend is computing (rare race).
        setStage("scoring");
      }
    } catch (e) {
      setErrorMsg((e as Error).message);
      setStage("error");
    } finally {
      setBusy(false);
    }
  }

  // ── Intro ──────────────────────────────────────────────────────────
  if (stage === "intro") {
    return (
      <div className="mx-auto max-w-xl p-4 text-center">
        <p className="text-xs uppercase tracking-wide text-sky-600">처음이세요?</p>
        <h1 className="mt-1 text-2xl font-bold text-sky-700">
          5분 영어 회화 진단
        </h1>
        <p className="mt-2 text-sm text-gray-600">
          5개의 짧은 질문에 한두 문장으로 답해 주세요. <br />
          틀려도 괜찮습니다 — 지금 수준에 맞춰 대화 난이도가 자동 조절됩니다.
        </p>
        <button
          onClick={begin}
          disabled={busy}
          className="mt-6 rounded-full bg-sky-600 px-6 py-3 text-white shadow disabled:opacity-50"
        >
          시작하기
        </button>
        <button
          onClick={onDone}
          className="ml-2 text-xs text-gray-500 hover:underline"
        >
          나중에 할게요
        </button>
      </div>
    );
  }

  // ── Result ─────────────────────────────────────────────────────────
  if (stage === "done" && estimate) {
    return (
      <DiagnosticResult
        estimate={estimate}
        onContinue={onDone}
        onRetake={() => { setStage("intro"); setEstimate(null); }}
      />
    );
  }

  if (stage === "error") {
    return (
      <div className="mx-auto max-w-xl p-4 text-center">
        <p className="text-red-600">⚠️ {errorMsg || "오류가 발생했습니다."}</p>
        <button onClick={() => setStage("intro")} className="mt-3 text-sky-600 hover:underline">
          처음으로
        </button>
      </div>
    );
  }

  if (stage === "scoring") {
    return <div className="mx-auto max-w-xl p-8 text-center text-gray-500">결과 계산 중…</div>;
  }

  // ── Probing ────────────────────────────────────────────────────────
  if (!probe) return null;
  return (
    <div className="mx-auto max-w-xl space-y-4 p-4">
      {/* progress bar */}
      <div>
        <div className="mb-1 flex justify-between text-xs text-gray-500">
          <span>질문 {progress.done + 1} / {total}</span>
          <span>{probe.cefr_target} · {probe.skill}</span>
        </div>
        <div className="h-1.5 w-full rounded-full bg-gray-100">
          <div
            className="h-1.5 rounded-full bg-sky-500 transition-all"
            style={{ width: `${progress.pct}%` }}
          />
        </div>
      </div>

      {/* prompt */}
      <div className="rounded-lg bg-white p-4 shadow">
        <p className="text-base font-medium text-gray-900">{probe.prompt_en}</p>
        {probe.instruction_ko && (
          <p className="mt-2 text-xs text-gray-500">💬 {probe.instruction_ko}</p>
        )}
        <button
          onClick={() => speak(probe.prompt_en)}
          className="mt-2 text-xs text-sky-600 hover:underline"
        >
          🔊 다시 듣기
        </button>
      </div>

      {/* answer */}
      <div>
        <textarea
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          placeholder="여기에 영어로 답해 주세요…"
          rows={3}
          className="w-full rounded-lg border p-3 text-sm outline-none focus:border-sky-500"
        />
        <div className="mt-2 flex items-center gap-2">
          {speech.supported ? (
            <button
              onClick={speech.listening ? speech.stop : speech.start}
              disabled={busy}
              className={`rounded-full px-3 py-1.5 text-xs font-medium text-white ${
                speech.listening ? "bg-red-500" : "bg-sky-600"
              } disabled:opacity-50`}
            >
              {speech.listening ? "■ 정지" : "🎤 말로 답하기"}
            </button>
          ) : (
            <span className="text-xs text-gray-400">
              (이 브라우저는 음성 입력 미지원 — 타이핑 사용)
            </span>
          )}
          <div className="flex-1" />
          <button
            onClick={submit}
            disabled={busy || !answer.trim()}
            className="rounded-full bg-gray-800 px-4 py-1.5 text-sm text-white disabled:opacity-50"
          >
            {busy ? "처리 중…" : "다음"}
          </button>
        </div>
      </div>
    </div>
  );
}
