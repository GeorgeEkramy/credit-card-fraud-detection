import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router";
import { seesAdmin, useAuth } from "./lib/auth";
import { Layout } from "./components/Layout";
import { NotFound } from "./components/feedback";
import { Loading } from "./components/ui";
import Login from "./pages/Login";
import { t, useLanguage } from "./i18n";

// Pages load on demand so the sign-in screen stays small.
const Overview = lazy(() => import("./pages/Overview"));
const Score = lazy(() => import("./pages/Score"));
const Guard = lazy(() => import("./pages/Guard"));
const Batch = lazy(() => import("./pages/Batch"));
const History = lazy(() => import("./pages/History"));
const Monitoring = lazy(() => import("./pages/Monitoring"));
const Admin = lazy(() => import("./pages/Admin"));
const Insights = lazy(() => import("./pages/Insights"));

export default function App() {
  const { session, restoring } = useAuth();
  useLanguage(); // every page renders again when it changes

  if (restoring) return <Loading label={t("Restoring your session")} />;
  if (!session) return <Login />;

  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="score" element={<Score />} />
          <Route path="guard" element={<Guard />} />
          <Route path="batch" element={<Batch />} />
          <Route path="history" element={<History />} />
          <Route path="monitoring" element={<Monitoring />} />
          {/* The server enforces the role; this only hides a page that would fail. */}
          {seesAdmin(session) && <Route path="admin" element={<Admin />} />}
          <Route path="insights" element={<Insights />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
