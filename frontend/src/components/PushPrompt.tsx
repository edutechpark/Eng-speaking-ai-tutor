import { useEffect, useState } from "react";
import { PushReadiness, enablePush, pushReadiness } from "../lib/push";

/**
 * Daily-reminder opt-in card on the Picker.
 *
 * Best-practice for browser push permission UX:
 *   - Never prompt before the user has experienced value (1 finished session).
 *   - Use a styled in-app card; only call ``Notification.requestPermission``
 *     in direct response to a user gesture (avoids the "denied forever" pit).
 *   - If the user dismisses, remember the choice locally so we don't nag.
 */
const DISMISSED_KEY = "tutor.push_prompt_dismissed";

export default function PushPrompt() {
  const [state, setState] = useState<PushReadiness | "loading">("loading");
  const [busy, setBusy] = useState(false);
  const dismissedLocally = typeof localStorage !== "undefined"
    ? localStorage.getItem(DISMISSED_KEY) === "1" : false;

  useEffect(() => {
    let alive = true;
    pushReadiness().then((s) => { if (alive) setState(s); }).catch(() => {
      if (alive) setState("unsupported");
    });
    return () => { alive = false; };
  }, []);

  if (state === "loading" || state === "granted" || state === "unsupported" ||
      state === "disabled" || state === "denied" || dismissedLocally) {
    return null;            // Nothing to show in any terminal state.
  }

  return (
    <section className="rounded-xl border border-sky-200 bg-white p-4 shadow-sm">
      <p className="text-sm font-medium text-gray-900">매일 한 줄 알림 받을까요?</p>
      <p className="mt-1 text-xs text-gray-500">
        하루 1분 시작을 도와드려요. 알림은 언제든 끌 수 있어요.
      </p>
      <div className="mt-2 flex items-center gap-2">
        <button
          onClick={async () => {
            setBusy(true);
            try {
              const ok = await enablePush();
              setState(ok ? "granted" : "denied");
            } finally { setBusy(false); }
          }}
          disabled={busy}
          className="rounded-full bg-sky-600 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
        >
          {busy ? "설정 중…" : "켜기"}
        </button>
        <button
          onClick={() => {
            localStorage.setItem(DISMISSED_KEY, "1");
            setState("denied");      // visually retract the card
          }}
          className="text-xs text-gray-500 hover:underline"
        >
          나중에
        </button>
      </div>
    </section>
  );
}
