import { describe, expect, it } from "vitest";
import source from "../sw.js?raw";

type Handler = (event: { request: unknown; respondWith: (answer: unknown) => void }) => void;

function worker() {
  const handlers: Record<string, Handler> = {};
  const self = { addEventListener: (name: string, handler: Handler) => (handlers[name] = handler) };
  const caches = { match: async () => new Response("kept") };
  const code = source.replace("__FILES__", '["/", "/theme.js"]');
  new Function("self", "caches", "location", "fetch", code)(self, caches, { origin: "https://site.test" }, async () => {
    throw new TypeError("offline");
  });
  return (request: unknown) => {
    let answer: Promise<Response> | undefined;
    handlers.fetch!({ request, respondWith: (value) => (answer = value as Promise<Response>) });
    return answer;
  };
}

describe("service worker", () => {
  it("passes a shared message on after the #, where no server sees it", async () => {
    const form = new Map([["text", "your account & code"]]);
    const request = { method: "POST", url: "https://site.test/share", formData: async () => form };
    const answer = await worker()(request)!;
    expect(answer.status).toBe(303);
    expect(answer.headers.get("Location")).toBe("https://site.test/message#text=your%20account%20%26%20code");
  });

  it("never touches the API, other sites or anything being sent", () => {
    const ask = worker();
    for (const [method, url] of [["GET", "https://site.test/api/v1/predictions"], ["GET", "https://other.test/"], ["POST", "https://site.test/"]])
      expect(ask({ method, url, mode: "cors" })).toBeUndefined();
  });

  it("opens a page it has kept when there is no connection", async () => {
    const answer = await worker()({ method: "GET", url: "https://site.test/message", mode: "navigate" });
    expect(await answer!.text()).toBe("kept");
  });
});
