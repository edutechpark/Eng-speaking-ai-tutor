import { useState } from "react";
import { requestMagicLink, verifyMagicLink } from "../api/auth";
import { saveJwt } from "../lib/auth";

type Step = "email" | "token";

/**
 * Two-step magic-link login.
 *
 *   email  — user types email, we POST /request-magic-link.
 *            Backend either emails the token (prod) or returns it inline (dev).
 *   token  — user pastes the token (or it's auto-filled in dev), we POST
 *            /verify, store the JWT, and call ``onSignedIn``.
 *
 * Soft-fail: any error stays in-view, doesn't blow up the app.
 */
export default function LoginView({
  onSignedIn, onCancel, initialToken = null,
}: {
  onSignedIn: (email: string) => void;
  onCancel: () => void;
  /** When the user arrived via a clicked magic-link, App.tsx extracts
   *  ``?login_token=…`` once and passes it here — we jump straight to the
   *  token step with it pre-filled. */
  initialToken?: string | null;
}) {
  const [step, setStep] = useState<Step>(initialToken ? "token" : "email");
  const [email, setEmail] = useState("");
  const [token, setToken] = useState(initialToken ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [devNote, setDevNote] = useState(
    initialToken
      ? "이메일 링크로 자동 입력되었어요. 확인을 눌러 로그인해요."
      : "",
  );

  async function sendLink() {
    if (!email.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await requestMagicLink(email.trim());
      if (r.dev_token) {
        // Dev mode: server returned the token directly. Pre-fill it so the
        // user just clicks "Verify" — keeps local exploration friction-free.
        setToken(r.dev_token);
        setDevNote("개발 모드: 토큰이 자동 입력되었어요.");
      } else {
        setDevNote("");
      }
      setStep("token");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function verify() {
    if (!token.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await verifyMagicLink(token.trim());
      saveJwt(r.jwt);
      onSignedIn(r.learner.email);
    } catch (e) {
      setError("토큰이 만료되었거나 잘못되었어요. 다시 요청해 보세요.");
      setStep("email");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md p-6">
      <header className="text-center">
        <p className="text-xs uppercase tracking-wide text-sky-600">로그인</p>
        <h1 className="text-2xl font-bold text-sky-700">
          {step === "email" ? "이메일로 시작하기" : "받은 코드 입력"}
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          {step === "email"
            ? "비밀번호 없이 매직 링크로 로그인합니다."
            : "이메일로 받은 코드를 붙여넣어 주세요."}
        </p>
      </header>

      {step === "email" && (
        <div className="mt-5 space-y-2">
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && sendLink()}
            placeholder="you@example.com"
            className="w-full rounded-lg border px-3 py-2 text-sm outline-none focus:border-sky-500"
          />
          <button
            onClick={sendLink}
            disabled={busy || !email.trim()}
            className="w-full rounded-full bg-sky-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "보내는 중…" : "매직 링크 보내기"}
          </button>
        </div>
      )}

      {step === "token" && (
        <div className="mt-5 space-y-2">
          <input
            type="text"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && verify()}
            placeholder="이메일의 코드"
            className="w-full rounded-lg border px-3 py-2 font-mono text-xs outline-none focus:border-sky-500"
          />
          {devNote && <p className="text-xs text-emerald-600">{devNote}</p>}
          <div className="flex gap-2">
            <button
              onClick={verify}
              disabled={busy || !token.trim()}
              className="flex-1 rounded-full bg-sky-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {busy ? "확인 중…" : "확인"}
            </button>
            <button
              onClick={() => { setStep("email"); setToken(""); setDevNote(""); }}
              className="rounded-full border px-4 py-2 text-sm text-gray-600 hover:bg-gray-50"
            >
              뒤로
            </button>
          </div>
        </div>
      )}

      {error && <p className="mt-3 text-sm text-red-600">⚠️ {error}</p>}

      <p className="mt-6 text-center">
        <button onClick={onCancel} className="text-xs text-gray-400 hover:underline">
          나중에 — 익명으로 계속
        </button>
      </p>
    </div>
  );
}
