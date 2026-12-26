import { lazy, type ReactNode, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router";
import { seesAdmin, useAuth } from "./lib/auth";
import { Layout } from "./components/Layout";
import { NotFound } from "./components/feedback";
import { Loading } from "./components/ui";
import Login from "./pages/Login";
import { t, useLanguage } from "./i18n";

// Pages load on demand so the first screen stays small.
const Statement = lazy(() => import("./check/CheckPage"));
const Message = lazy(() => import("./message/MessagePage"));
const Overview = lazy(() => import("./pages/Overview"));
const Score = lazy(() => import("./pages/Score"));
const Guard = lazy(() => import("./pages/Guard"));
const Credit = lazy(() => import("./pages/Credit"));
const Batch = lazy(() => import("./pages/Batch"));
const History = lazy(() => import("./pages/History"));
const Monitoring = lazy(() => import("./pages/Monitoring"));
const Admin = lazy(() => import("./pages/Admin"));
const Insights = lazy(() => import("./pages/Insights"));
const Account = lazy(() => import("./pages/Account"));

export default function App() {
  const { session, restoring } = useAuth();
  useLanguage(); // every page renders again when it changes

  if (restoring) return <Loading label={t("Restoring your session")} />;
  // The menu shows every page; one that needs an account asks for it where the page would be.
  const account = (page: ReactNode) => (session ? page : <Login />);

  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={session ? <Overview /> : <Navigate to="/statement" replace />} />
          <Route path="statement" element={<Statement />} />
          <Route path="message" element={<Message />} />
          {(["login", "register", "reset"] as const).map((mode) => (
            <Route key={mode} path={mode} element={session ? <Navigate to="/" replace /> : <Login key={mode} start={mode} />} />
          ))}
          <Route path="account" element={account(<Account />)} />
          <Route path="score" element={account(<Score />)} />
          <Route path="guard" element={account(<Guard />)} />
          <Route path="credit" element={account(<Credit />)} />
          <Route path="batch" element={account(<Batch />)} />
          <Route path="history" element={account(<History />)} />
          <Route path="monitoring" element={account(<Monitoring />)} />
          {/* The server enforces the role; this only hides a page that would fail. */}
          <Route path="admin" element={account(seesAdmin(session) ? <Admin /> : <NotFound />)} />
          <Route path="insights" element={<Insights />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
