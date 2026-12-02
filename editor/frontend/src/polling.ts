import { canUseCompute } from "./localCompute";

// One timer per mounted view; no network polling while disconnected or hidden.
export function watchJobs(
  task: () => Promise<unknown>,
  hasActive: () => boolean,
) {
  let stopped = false,
    running = false,
    failures = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const delay = () =>
    failures
      ? Math.min(60000, 5000 * 2 ** (failures - 1))
      : hasActive()
        ? 2000
        : 30000;
  const schedule = () => {
    clearTimeout(timer);
    if (!stopped && !document.hidden && canUseCompute())
      timer = setTimeout(tick, delay());
  };
  const tick = async () => {
    clearTimeout(timer);
    if (stopped || running || document.hidden || !canUseCompute()) return;
    running = true;
    try {
      const result = await task();
      failures = result === false ? failures + 1 : 0;
    } catch {
      failures++;
    } finally {
      running = false;
      schedule();
    }
  };
  const wake = () => {
    clearTimeout(timer);
    if (!stopped && !running && !document.hidden && canUseCompute())
      void tick();
  };
  window.addEventListener("zhiying-compute-state", wake);
  window.addEventListener("zhiying-jobs-changed", wake);
  document.addEventListener("visibilitychange", wake);
  schedule();
  return () => {
    stopped = true;
    clearTimeout(timer);
    window.removeEventListener("zhiying-compute-state", wake);
    window.removeEventListener("zhiying-jobs-changed", wake);
    document.removeEventListener("visibilitychange", wake);
  };
}
