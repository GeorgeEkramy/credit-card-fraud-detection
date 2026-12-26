/** One short message about something that happened, shown until the person closes it. */
import { useSyncExternalStore } from "react";

export type Notice = { message: string } | { error: unknown } | null;

let notice: Notice = null;
const listeners = new Set<() => void>();

export function notify(next: Notice) {
  notice = next;
  listeners.forEach((listener) => listener());
}

export function useNotice() {
  return useSyncExternalStore(
    (listener) => (listeners.add(listener), () => listeners.delete(listener)),
    () => notice,
  );
}

/** The last net: whatever no other code caught is still told to the person. */
export function watchForUncaughtErrors() {
  window.addEventListener("unhandledrejection", (event) => notify({ error: event.reason }));
  window.addEventListener("error", (event) => {
    if (event.error) notify({ error: event.error }); // browsers also report harmless layout notices, without one
  });
}
