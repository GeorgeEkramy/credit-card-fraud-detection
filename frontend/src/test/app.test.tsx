import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { Contributions, RiskMeter } from "../components/Prediction";
import * as api from "../lib/api";
import { AuthProvider } from "../lib/auth";
import { toCsv } from "../pages/Batch";

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers });

function renderApp() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("sign in", () => {
  it("shows the server's message when credentials are wrong", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url.endsWith("/auth/refresh") ? json({}, 401) : json({ detail: "Incorrect username or password" }, 401),
    ));
    renderApp();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect username or password");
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
    await expect(api.login("a", "b")).rejects.toThrow("Try again in 30 seconds");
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
