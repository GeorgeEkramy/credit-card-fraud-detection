import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../index.css";
import Standalone from "./Standalone";
import { preferredLanguage, setLanguage } from "../i18n";
import { ErrorBoundary, Toaster } from "../components/feedback";
import { watchForUncaughtErrors } from "../lib/notify";

watchForUncaughtErrors();

void setLanguage(preferredLanguage()).finally(() =>
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <ErrorBoundary>
        <Standalone />
      </ErrorBoundary>
      <Toaster />
    </StrictMode>,
  ),
);
