import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../index.css";
import CheckPage from "./CheckPage";
import { preferredLanguage, setLanguage } from "../i18n";

void setLanguage(preferredLanguage()).finally(() =>
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <CheckPage />
    </StrictMode>,
  ),
);
