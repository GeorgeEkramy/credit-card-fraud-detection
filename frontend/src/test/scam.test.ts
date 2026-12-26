import { describe, expect, it } from "vitest";
import data from "../message/model.json";
import { bulk, grams, judge, links, type Model, signs, type Verdict } from "../message/scam";

const model = data as unknown as Model;

// Made-up messages of the kinds banks and police warn about, and ordinary ones that look a little like them.
const CASES: [text: string, verdict: Verdict][] = [
  ["عزيزي عميل انستاباي، تم إيقاف حسابك. لتفعيله ادخل على http://instapay-eg.verify-id.top وأدخل الرقم السري", "danger"],
  ["مبروك! ربحت ١٠٠٠٠٠ جنيه. ابعت كود التحقق اللي وصلك", "danger"],
  ["Your bank account has been suspended. Verify your password now: bit.ly/3xYz", "danger"],
  ["Hi mum, my phone broke. Please send money to this number urgently.", "danger"],
  ["تم سحب 5000 جنيه من حسابك. للإلغاء اتصل فورا على 01012345678", "caution"],
  ["You have been awarded a prize! Call 09061221066 to claim", "caution"],
  ["ازيك يا احمد هنتقابل الساعه 5؟", "clear"],
  ["Running late, save me a seat. See you at 7!", "clear"],
];

describe("message check", () => {
  it.each(CASES)("judges %s", (text, verdict) => {
    expect(judge(model, text).verdict).toBe(verdict);
  });

  it("does not take a warning not to share a code for a request", () => {
    for (const text of ["رمز التحقق الخاص بك 483920 لا تشاركه مع أحد", "Your verification code is 483920. Do not share it with anyone."]) {
      expect(signs(text).has("secret")).toBe(false);
      expect(["bulk", "clear"]).toContain(judge(model, text).verdict);
    }
  });

  it("finds links and sees the disguised ones, but not email addresses", () => {
    expect(links("see https://example.com/a and mail me@example.com")).toEqual(["https://example.com/a"]);
    expect(signs("go to http://192.168.4.20/login").has("disguised")).toBe(true);
    expect(signs("go to https://example.com").has("disguised")).toBe(false);
  });

  it("reads numbers and Arabic spellings alike", () => {
    expect(grams("اتصل على 123")).toEqual(grams("اتصل علي ٩٨٧"));
    expect(bulk(model, "")).toBeGreaterThanOrEqual(0);
  });
});
