import { useEffect, useState } from "react";
import { fetchMe } from "./api/auth";
import { ScenarioMeta } from "./api/client";
import ConversationView from "./components/ConversationView";
import Dashboard from "./components/Dashboard";
import DiagnosticView from "./components/DiagnosticView";
import LoginView from "./components/LoginView";
import ScenarioPicker from "./components/ScenarioPicker";
import SrsReview from "./components/SrsReview";
import { clearJwt, loadJwt } from "./lib/auth";
import { clearProfile, loadProfile, LearnerProfile } from "./lib/profile";

/**
 * Top-level state machine.
 *   no profile           -> placement (Diagnostic / Agent 2)
 *   profile, no scenario -> picker  (today's recommendation + 5-domain catalog)
 *   review               -> SRS daily review (Agent 6)
 *   dashboard            -> learning analytics (Agent 7)
 *   login                -> magic-link sign-in (auth is opt-in)
 *   scenario picked      -> conversation
 *
 * Auth is opt-in: unauthenticated users get the full single-user demo; a
 * signed-in learner gets per-account persistence everywhere.
 */
type Screen = "placement" | "picker" | "review" | "dashboard" | "conversation" | "login";

/** Extract ``?login_token=…`` from the URL exactly once, then strip it from
 *  the address bar so a refresh doesn't replay a now-consumed token. */
function consumeLoginTokenFromUrl(): string | null {
  if (typeof window === "undefined") return null;
  const url = new URL(window.location.href);
  const t = url.searchParams.get("login_token");
  if (!t) return null;
  url.searchParams.delete("login_token");
  window.history.replaceState({}, "", url.toString());
  return t;
}

export default function App() {
  const [profile, setProfile] = useState<LearnerProfile | null>(() => loadProfile());
  const [scenario, setScenario] = useState<ScenarioMeta | null>(null);
  const [initialToken] = useState<string | null>(() => consumeLoginTokenFromUrl());
  const [screen, setScreen] = useState<Screen>(
    initialToken ? "login" : (profile ? "picker" : "placement"),
  );
  const [learnerEmail, setLearnerEmail] = useState<string | null>(null);

  // Hydrate the signed-in learner from the server. Also validates the stored
  // JWT — fetchWithAuth clears it on 401, so a stale token doesn't stick.
  useEffect(() => {
    if (!loadJwt()) return;
    fetchMe().then((m) => setLearnerEmail(m.learner?.email ?? null))
             .catch(() => setLearnerEmail(null));
  }, []);

  function finishPlacement() {
    setProfile(loadProfile());
    setScreen("picker");
  }

  function pickScenario(s: ScenarioMeta) {
    setScenario(s);
    setScreen("conversation");
  }

  function backToPicker() {
    setScenario(null);
    setScreen("picker");
  }

  function retake() {
    clearProfile();
    setProfile(null);
    setScenario(null);
    setScreen("placement");
  }

  function logout() {
    // Keep the CEFR profile — logout is a session boundary, not a reset.
    clearJwt();
    setLearnerEmail(null);
  }

  return (
    <div className="h-full bg-white">
      {screen === "placement" && (
        <DiagnosticView onDone={finishPlacement} />
      )}
      {screen === "picker" && (
        <ScenarioPicker
          profile={profile}
          onPick={pickScenario}
          onRetakePlacement={retake}
          onReview={() => setScreen("review")}
          onDashboard={() => setScreen("dashboard")}
          onLogin={() => setScreen("login")}
          onLogout={logout}
          learnerEmail={learnerEmail}
        />
      )}
      {screen === "review" && (
        <SrsReview onDone={() => setScreen("picker")} />
      )}
      {screen === "dashboard" && (
        <Dashboard profile={profile} onBack={() => setScreen("picker")} />
      )}
      {screen === "login" && (
        <LoginView
          initialToken={initialToken}
          onSignedIn={(email) => { setLearnerEmail(email); setScreen("picker"); }}
          onCancel={() => setScreen("picker")}
        />
      )}
      {screen === "conversation" && scenario && (
        <ConversationView
          profile={profile}
          scenario={scenario}
          onChangeScenario={backToPicker}
          onRetakePlacement={retake}
        />
      )}
    </div>
  );
}
