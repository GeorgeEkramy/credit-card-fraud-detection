// Everything "Check a message" decides. No imports, so the training code can run this exact file with Node.
// Two separate judgements, because they rest on different evidence:
//   warnings  - plain rules for what scams ask of you (a code, a disguised link, a threat...)
//   bulk      - a model trained on real messages: does it read like a business writing to many people?

export type Model = { version: string; threshold: number; bias: number; grams: Record<string, number> };
export type Sign = "secret" | "disguised" | "link" | "pressure" | "prize" | "money_gone" | "send_money" | "contact" | "company";
export type Verdict = "danger" | "caution" | "bulk" | "clear";

/** Lower case, one spelling for the Arabic letters people mix up, no vowel marks or invisible direction marks. */
export function clean(text: string): string {
  return text
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064B-\u065F\u0670\u0640\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/g, "")
    .replace(/[أإآ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/ؤ/g, "و")
    .replace(/ئ/g, "ي")
    .replace(/\s+/g, " ")
    .trim();
}

const LINK = /(?:https?:\/\/|www\.)[^\s<>"]+|(?<![@\w.-])(?:[a-z0-9-]+\.)+(?:com|net|org|ly|eg|io|co|uk|info|me|app|xyz|link|click|top|gd|gl|cc)(?![\w.-])(?:\/[^\s<>"]*)?/g;

export const links = (cleaned: string): string[] => cleaned.match(LINK) ?? [];

// Services that hide where a link really goes.
const SHORTENERS = /^(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|cutt\.ly|is\.gd|ow\.ly|rebrand\.ly|shorturl\.at|rb\.gy|t\.ly|tiny\.cc)$/;

function disguised(link: string): boolean {
  const address = link.replace(/^https?:\/\//, "");
  const host = address.split(/[/?#]/)[0]!;
  return SHORTENERS.test(host) || /^\d{1,3}(\.\d{1,3}){3}(:\d+)?$/.test(host) || host.includes("xn--") || host.includes("@") || /\P{ASCII}/u.test(host);
}

const SECRET = /\b(?:otp|one[- ]time (?:pass(?:word|code)?|code|pin)|verification code|security code|passcode|password|pin(?: code| number)?|cvv|card number)\b|رمز التحقق|رمز التاكيد|كود التحقق|كود التفعيل|الرقم السر[ي]|كلمه السر|كلمه المرور|الباسورد|رقم الكارت|رقم البطاقه/;
// Handing something over, as opposed to typing your own code into your own app.
const HAND_OVER = /\b(?:send|share|reply|tell|give|forward|provide|submit|update)\b|ابعت|ارسل|شارك|قولنا|ادينا|تحديث|حدث بيانات/;
const TYPE_IN = /\b(?:enter|confirm|verify|log ?in|sign ?in)\b|ادخل|اكد|تاكيد|سجل دخول/;
const NEVER = /\b(?:do not|don't|never|not to) (?:share|send|tell|give|disclose|forward)|لا تشارك|لا ترسل|متشاركش|ماتشاركش|عدم مشاركه|لا تفصح|لا تعطي/;
const PRESSURE = /\b(?:urgent(?:ly)?|immediately|within \d+ ?(?:hours?|hrs?|minutes?)|last chance|act now|suspended?|blocked|locked|deactivated|restricted)\b|عاجل|فورا|خلال \d+ ساعه|سيتم ايقاف|تم ايقاف|تم تعليق|تم حظر|سيتم حظر|سيتم غلق|تم غلق|سيتم اغلاق|تم اغلاق/;
const PRIZE = /\b(?:you(?:'ve| have)? won|winner|have been selected|congratulations|prize|lottery|claim|awarded|entitled to|compensation|unredeemed|un-redeemed|(?:chance )?to win)\b|ربحت|كسبت|جائزه|فزت|مسابقه|تعويض/;
const MONEY_GONE = /\b(?:debited|deducted|withdrawn|has been charged)\b|تم خصم|تم سحب|عمليه سحب/;
const SEND_MONEY = /\b(?:send|transfer|pay)\b[^.!?]{0,30}(?:\bmoney\b|\begp\b|\busd\b|\bfee\b|[$£€])|حول(?:لي)? [^.!?]{0,20}(?:جنيه|فلوس|مبلغ)|ابعت(?:لي)? [^.!?]{0,20}(?:جنيه|فلوس)/;
// a number to ring or write to, or a word to send back
const CONTACT = /(?:\b(?:call|text|txt|sms|whatsapp|contact|reply)\b|اتصل|كلم|راسل|تواصل)[^.!?]{0,40}\+?\d{5,}|\b(?:reply|txt|text) (?:with )?(?:yes|claim|win|stop)\b/;
const COMPANY = /\bbank\b|\binstapay\b|vodafone cash|\bwallet\b|\bpaypal\b|\baccount\b|بنك|انستاباي|انستا باي|فودافون كاش|محفظتك|حسابك|البريد|\b(?:parcel|package|delivery|customs|shipment)\b|شحنه|طرد|جمارك/;

export function signs(text: string): Set<Sign> {
  const cleaned = clean(text);
  const found = links(cleaned);
  const words = cleaned.replace(LINK, " ");
  const link = found.length > 0;
  const secret = SECRET.test(words) && !NEVER.test(words) && (HAND_OVER.test(words) || (link && TYPE_IN.test(words)));
  const checks: [Sign, boolean][] = [
    ["secret", secret],
    ["disguised", found.some(disguised)],
    ["link", link],
    ["pressure", PRESSURE.test(words)],
    ["prize", PRIZE.test(words)],
    ["money_gone", MONEY_GONE.test(words)],
    ["send_money", SEND_MONEY.test(words)],
    ["contact", CONTACT.test(words)],
    ["company", COMPANY.test(words)],
  ];
  return new Set(checks.filter(([, present]) => present).map(([name]) => name));
}

function warningLevel(found: Set<Sign>): "danger" | "caution" | null {
  const has = (...names: Sign[]) => names.some((name) => found.has(name));
  if (found.has("secret")) return "danger";
  // a link that hides or pushes, in the name of a company that holds your money
  if (found.has("link") && has("company", "money_gone") && has("disguised", "pressure")) return "danger";
  if (found.has("disguised") && has("prize", "pressure", "money_gone")) return "danger";
  if (found.has("send_money") && has("pressure", "prize", "company")) return "danger";
  // money between friends is normal; a disguised link never is
  if (found.has("disguised")) return "caution";
  if (found.has("link") && has("pressure", "prize", "money_gone")) return "caution";
  if (found.has("contact") && has("pressure", "prize", "money_gone")) return "caution";
  return null;
}

/** The pieces the model reads: every run of 2 to 5 characters, with numbers and links made alike. */
export function grams(text: string): string[] {
  const shaped = ` ${clean(text).replace(LINK, " url ").replace(/\p{Nd}/gu, "0").replace(/(.)\1{2,}/gu, "$1$1").replace(/\s+/g, " ").trim()} `;
  const letters = Array.from(shaped);
  const found = new Set<string>();
  for (let size = 2; size <= 5; size++) for (let i = 0; i + size <= letters.length; i++) found.add(letters.slice(i, i + size).join(""));
  return [...found];
}

/** How much it reads like a business message sent in bulk, not like a person writing, from 0 to 1. */
export function bulk(model: Model, text: string): number {
  const found = grams(text);
  const sum = found.reduce((total, gram) => total + (Object.hasOwn(model.grams, gram) ? model.grams[gram]! : 0), 0);
  return 1 / (1 + Math.exp(-(model.bias + sum / Math.sqrt(found.length || 1))));
}

export function judge(model: Model, text: string): { verdict: Verdict; signs: Sign[]; bulk: number; links: string[] } {
  const found = signs(text);
  const score = bulk(model, text);
  const level = warningLevel(found);
  return {
    verdict: level ?? (score >= model.threshold ? "bulk" : "clear"),
    signs: [...found],
    bulk: score,
    links: links(clean(text)),
  };
}
