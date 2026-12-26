import { describe as explain } from "../lib/errors";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { Toaster } from "../components/feedback";
import { Contributions } from "../components/Contributions";
import { RiskMeter } from "../components/Prediction";
import * as api from "../lib/api";
import { currencyOptions, perDollar, typical } from "../lib/countries";
import { AuthProvider } from "../lib/auth";
import type { ModelCard, OperatingPoint } from "../lib/types";
import { toCsv } from "../pages/Batch";
import Guard from "../pages/Guard";
import { ThresholdExplorer } from "../pages/Overview";

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });

function renderApp(path = "/login") {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <App />
          <Toaster />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("sign in", () => {
  it("still says the account was deleted after moving to another page", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/refresh")) return json({ access_token: "t", username: "mona", role: "analyst" });
      if (url.endsWith("/auth/delete")) return new Response(null, { status: 204 });
      if (url.endsWith("/auth/two-step")) return json({ enabled: false });
      return json([]);
    }));
    renderApp("/account");
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "Delete my account" }, { timeout: 5000 });
    await user.type(screen.getAllByLabelText("Current password").at(-1)!, "a-long-enough-password");
    await user.click(screen.getByLabelText("I understand this cannot be undone"));
    await user.click(screen.getByRole("button", { name: "Delete my account" }));
    // wait for the page it moves to: the message must still be there once it has arrived
    await screen.findByRole("heading", { name: "Find the charges you should look at" }, { timeout: 5000 });
    expect(screen.getByText("Your account was deleted.")).toBeInTheDocument();
  });

  it("shows the server's message when credentials are wrong", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url.endsWith("/auth/refresh") ? json({}, 401) : json({ message: "The username or password is not correct." }, 401),
    ));
    renderApp();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The username or password is not correct.");
  });

  it("asks for the authenticator code after the password, without calling it an error", async () => {
    const sent: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (!url.endsWith("/auth/login")) return json({}, 401);
      sent.push(JSON.parse(String(init?.body)));
      return sent.length === 1
        ? json({ message: "Enter the code from your authenticator app.", values: { needs: "code" } }, 401)
        : json({ access_token: "t", username: "mona", role: "analyst" });
    }));
    renderApp();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "mona");
    await user.type(screen.getByLabelText("Password"), "a-long-enough-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    const box = await screen.findByLabelText("6-digit code");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(box).toHaveFocus();
    await user.type(box, "123456");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await vi.waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]).toMatchObject({ username: "mona", code: "123456" });
  });

  it("accepts an answer with nothing in it", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 204 })));
    await expect(api.post("/auth/two-step/confirm", { code: "123456" })).resolves.toBeUndefined();
  });

  it("opens on the statement check, and asks for an account only where one is needed", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({}, 401)));
    renderApp("/");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { name: "Find the charges you should look at" })).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "History" }));
    expect(await screen.findByText("This page needs an account.")).toBeInTheDocument();
  });

  it("shows the recovery code once before letting a new account in", async () => {
    const session = { access_token: "t", username: "mona", role: "analyst", recovery_code: "ABCDE-FGHJK-MNPQR-STVWX" };
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/refresh")) return json({}, 401);
      if (url.endsWith("/auth/options")) return json({ demo: false, signup: true });
      return json(session, 201);
    }));
    renderApp("/register");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "mona");
    await user.type(screen.getByLabelText("Password"), "a-long-enough-password");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText(session.recovery_code)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "I saved it, continue" })).toBeInTheDocument();
  });

  it("never writes the token to browser storage", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ access_token: "secret-token", username: "a", role: "analyst" })));
    await api.login("a", "b");
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain("secret-token");
  });

  it("shares one refresh between concurrent requests", async () => {
    const fetch = vi.fn(async () => json({ access_token: "t", username: "a", role: "analyst" }));
    vi.stubGlobal("fetch", fetch);
    await Promise.all([api.refreshSession(), api.refreshSession(), api.refreshSession()]);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("explains rate limiting", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "Too many requests" }, 429, { "Retry-After": "30" })));
    const error = await api.login("a", "b").catch((failure: unknown) => failure);
    expect(explain(error).message).toContain("Try again in 30 seconds");
  });
});

describe("rendering", () => {
  it("shows hostile text as text", () => {
    const payload = "<img src=x onerror=alert(1)>";
    const { container } = render(<Contributions items={[{ feature: payload, value: 1 }]} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(payload)).toBeInTheDocument();
  });

  it("states the decision in words and exposes the probability", () => {
    render(<RiskMeter probability={0.91} threshold={0.4} />);
    expect(screen.getByText("Flagged for review")).toBeInTheDocument();
    expect(screen.getByRole("meter", { name: "Fraud probability" })).toHaveAttribute("aria-valuenow", "91");
  });

  it("builds the example CSV from the samples", () => {
    expect(toCsv([{ label: 0, transaction: { Time: 1, Amount: 2 } }])).toBe("Time,Amount\n1,2");
  });
});

describe("threshold explorer", () => {
  it("opens on the live threshold, not the nearest grid point", () => {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    const row = (threshold: number, fp: number) =>
      ({ threshold, tp: 59, fp, fn: 15, tn: 100, precision: 0.5, recall: 0.8, cost: 1 }) as unknown as OperatingPoint;
    const card = {
      review_cost: 5,
      curves: { thresholds: [row(0.02, 70), row(0.026, 50), row(0.5, 9)], pr: [] },
      metrics: { test: { cost_without_model: 100, at_threshold: row(0.0254, 51) } },
    } as unknown as ModelCard;
    render(<ThresholdExplorer card={card} />);
    expect(screen.getByText("False alarms").nextElementSibling).toHaveTextContent("51");
  });
});

describe("live guard", () => {
  it("shows the decision, its cost and the reasons in plain words", async () => {
    const policy = {
      gross_margin: 0.4, dispute_fee: 30, operations_overhead: 50, churn_penalty: 15, review_cost: 4, card_issuer: false, country: "EG", currency: "EGP",
    };
    const outcome = {
      cost: 10, cost_approving_everything: 90, recall: 0.8, precision: 0.7, review_share: 0.01, block_share: 0.002,
    };
    const decision = {
      id: 1, at: "2026-01-01T10:00:00Z", card_id: "demo-1", amount: 890, merchant: "<b>shop</b>", category: "",
      probability: 0.93, action: "block", expected_costs: { approve: 400, review: 4, block: 2 },
      reasons: [{ feature: "count_1h", value: 2.1 }], history_size: 8, model_version: "x",
    };
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/guard/policy")) return json({ policy, outcome, payments: 1000 });
      if (url.includes("/guard/recent")) return json([]);
      return json(decision, 201);
    }));
    render(
      <QueryClientProvider client={new QueryClient()}>
        <AuthProvider>
          <Guard />
        </AuthProvider>
      </QueryClientProvider>,
    );
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Card token"), "demo-1");
    await user.type(screen.getByLabelText("Amount"), "890");
    await user.type(screen.getByLabelText("Merchant"), "<b>shop</b>");
    await user.click(screen.getByRole("button", { name: "Decide" }));
    expect(await screen.findByText("Payments in the last hour")).toBeInTheDocument();
    expect(screen.getAllByText("Block").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Save for everyone" })).toBeNull(); // not signed in as admin
  });
});

describe("countries", () => {
  it("turns US figures into what they are worth elsewhere", () => {
    expect(perDollar("US")).toBe(1);
    expect(typical(30, "EG")).toBeGreaterThan(100); // pounds
    expect(perDollar("EG", "USD")).toBeLessThan(1); // a dollar buys more in Egypt
    expect(currencyOptions("EG")[0]!.code).toBe("EGP");
  });
});
