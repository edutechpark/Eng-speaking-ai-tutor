import { fetchWithAuth, loadJwt } from "../lib/auth";

// API client: REST text turn + WebSocket voice turn.

export type ChatTurn = { role: "user" | "assistant"; content: string };

export type ErrorItem = {
  span: string;
  error_type: string;
  correction: string;
  explanation_ko: string;
  feedback_mode: string;
  severity: string;
};

export type ErrorReport = {
  errors: ErrorItem[];
  praise: string;
  show_now: boolean;
};

export type PronunciationFeedback = {
  weak_phonemes: string[];
  word_focus: { word: string; score: number; tip_ko: string }[];
  minimal_pairs: string[];
  prosody_note: string;
  overall: string;
};

export type FeedbackBundle = {
  error_report: ErrorReport | null;
  pronunciation: PronunciationFeedback | null;
  srs_enqueued: string[];
};

export type TurnResponse = {
  reply_text: string;
  async_jobs: string[];
  used_expressions: string[];
  feedback: FeedbackBundle | null;
  trace_id: string;
};

// ── Scenario catalog ─────────────────────────────────────────────────────
export type ScenarioMeta = {
  id: string;
  title: string;
  cefr_target: string;
  can_do: string;
  opening_line: string;
};

export type DomainMeta = {
  number: number;
  name: string;
  scenarios: ScenarioMeta[];
};

export async function fetchScenarios(): Promise<{ domains: DomainMeta[] }> {
  const res = await fetchWithAuth("/api/conversation/scenarios");
  if (!res.ok) throw new Error(`scenarios failed: ${res.status}`);
  return res.json();
}


export async function sendTextTurn(params: {
  scenarioId: string;
  userText: string;
  cefr: string;
  affectiveTone: string;
  history: ChatTurn[];
}): Promise<TurnResponse> {
  const res = await fetchWithAuth("/api/conversation/turn", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      scenario_id: params.scenarioId,
      user_text: params.userText,
      cefr_overall: params.cefr,
      affective_tone: params.affectiveTone,
      history: params.history,
    }),
  });
  if (!res.ok) throw new Error(`turn failed: ${res.status}`);
  return res.json();
}

// One voice turn over WebSocket. Streams audio frames, emits ``onReplyDelta``
// for each token chunk (so callers can pipe into TTS), and resolves once the
// (post-reply) feedback event arrives so callers see one complete turn.
export function sendVoiceTurn(params: {
  scenarioId: string;
  cefr: string;
  affectiveTone: string;
  audio: Blob;
  onTranscript?: (text: string, confidence: number) => void;
  onReplyDelta?: (chunk: string) => void;
  onReplyDone?: (reply: { text: string; used_expressions: string[] }) => void;
}): Promise<TurnResponse & { transcript: string }> {
  return new Promise((resolve, reject) => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/voice`);
    let transcript = "";
    let streamedText = "";
    let done: { text: string; async_jobs: string[]; used_expressions: string[] } | null = null;

    ws.onopen = async () => {
      // Browsers don't reliably forward Authorization on WS handshakes, so
      // we pass the JWT in the first ``config`` message — the server reads
      // it from there. Empty token falls back to "anon" server-side.
      ws.send(JSON.stringify({
        type: "config",
        scenario_id: params.scenarioId,
        cefr_overall: params.cefr,
        affective_tone: params.affectiveTone,
        token: loadJwt() ?? "",
      }));
      ws.send(await params.audio.arrayBuffer());
      ws.send(JSON.stringify({ type: "end" }));
    };

    ws.onmessage = (e) => {
      const evt = JSON.parse(e.data);
      if (evt.type === "transcript") {
        transcript = evt.text;
        params.onTranscript?.(evt.text, evt.confidence);
      } else if (evt.type === "reply.delta") {
        streamedText += evt.text;
        params.onReplyDelta?.(evt.text);
      } else if (evt.type === "reply.done") {
        done = evt;
        params.onReplyDone?.({ text: evt.text || streamedText, used_expressions: evt.used_expressions });
      } else if (evt.type === "feedback") {
        ws.close();
        if (done) {
          resolve({
            reply_text: done.text || streamedText,
            async_jobs: done.async_jobs,
            used_expressions: done.used_expressions,
            feedback: evt.feedback,
            trace_id: "",
            transcript,
          });
        }
      } else if (evt.type === "error") {
        reject(new Error(evt.detail));
      }
    };
    ws.onerror = () => reject(new Error("websocket error"));
  });
}

export type HintCard = {
  level_1_word: string;
  level_2_phrase: string;
  level_3_model_sentence: string;
  ko_note: string;
};

export async function fetchHint(params: {
  scenarioId: string;
  cefr: string;
  affectiveTone: string;
  history: ChatTurn[];
}): Promise<HintCard> {
  const res = await fetchWithAuth("/api/conversation/hint", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      scenario_id: params.scenarioId,
      cefr_overall: params.cefr,
      affective_tone: params.affectiveTone,
      history: params.history,
    }),
  });
  if (!res.ok) throw new Error(`hint failed: ${res.status}`);
  return res.json();
}
