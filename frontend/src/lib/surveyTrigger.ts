// Counts finished sessions in localStorage and decides when to surface the
// affective survey. Every Nth session — frequent enough to spot a trend,
// rare enough to stay un-naggy.

const COUNT_KEY = "tutor.session_finished_count.v1";
const LAST_SHOWN_KEY = "tutor.survey_last_shown.v1";
const SURVEY_INTERVAL = 5;          // every 5th finished session

/** Bump the counter; return true iff the prompt should appear now. */
export function markSessionFinishedAndShouldPrompt(): boolean {
  let n = 0;
  try { n = parseInt(localStorage.getItem(COUNT_KEY) ?? "0", 10) || 0; } catch { /* ignore */ }
  n += 1;
  try { localStorage.setItem(COUNT_KEY, String(n)); } catch { /* ignore */ }
  if (n % SURVEY_INTERVAL !== 0) return false;
  // Don't prompt twice on the same day even if the user blasts through
  // multiple sessions worth of finishes.
  const today = new Date().toISOString().slice(0, 10);
  const lastShown = localStorage.getItem(LAST_SHOWN_KEY);
  if (lastShown === today) return false;
  localStorage.setItem(LAST_SHOWN_KEY, today);
  return true;
}
