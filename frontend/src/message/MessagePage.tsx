/** "Is this message a scam?": paste it, and it is judged inside the browser tab. */
import { Lock, MessageSquareWarning } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { Badge, Button, Card } from "../components/ui";
import { msg, t } from "../i18n";
import { percent, whole } from "../lib/format";
import data from "./model.json";
import { judge, type Model, type Sign, type Verdict } from "./scam";

type Scores = { messages: number; recall: number; verdicts: { wanted: Record<Verdict, number> } };
const model = data as unknown as Model & { metrics: Record<"egypt" | "english", Scores> };
const MAX_LENGTH = 5000;
const LEARNED_FROM = 28_429 + 5_574;

const VERDICTS = {
  danger: { tone: "danger", label: msg("Likely a scam"), advice: msg("Do not reply, do not open any link and do not give any code.") },
  caution: { tone: "warn", label: msg("Be careful"), advice: msg("It has warning signs. Check with the company yourself before you do anything it asks.") },
  bulk: { tone: "neutral", label: msg("Advert or automatic notice"), advice: msg("No scam signs found. It reads like a message a business sends to many people.") },
  clear: { tone: "ok", label: msg("No scam signs found"), advice: msg("That does not prove it is safe. If it surprises you, check with the person another way.") },
} as const;

const SIGNS: Record<Sign, string> = {
  secret: msg("It asks you to hand over a code, password, PIN or card number. Real banks never ask for these."),
  disguised: msg("A link in it hides where it really goes."),
  link: msg("It contains a link."),
  pressure: msg("It rushes you or threatens you."),
  prize: msg("It promises a prize or money you did not expect."),
  money_gone: msg("It says money left your account. Check in your bank's own app, not through this message."),
  send_money: msg("It asks you to send or pay money."),
  contact: msg("It asks you to call or reply to a number or word."),
  company: msg("It speaks in the name of a bank, wallet or delivery company."),
};

// Not translated: they are the messages being judged. Made up, not copied from anyone.
const EXAMPLES = [
  "عزيزي عميل انستاباي، تم ايقاف حسابك مؤقتا. لإعادة تفعيله خلال 24 ساعة ادخل على http://instapay-eg.verify-id.top وأدخل الرقم السري.",
  "Your bank account has been suspended. Verify your password now: bit.ly/3xYzAb",
  "Hi mum, my phone broke. Please send money to this number urgently.",
];

/** A message shared to the installed app arrives after the # of the address. */
const sharedText = () => new URLSearchParams(window.location.hash.slice(1)).get("text")?.trim().slice(0, MAX_LENGTH) ?? "";

export default function MessageCheck() {
  const [shared] = useState(sharedText);
  const [text, setText] = useState(shared);
  const [asked, setAsked] = useState(shared);
  const [example, setExample] = useState(0);
  const result = asked ? judge(model, asked) : null;

  // once read, the message does not stay in the address bar or the history
  useEffect(() => {
    if (shared) window.history.replaceState(window.history.state, "", window.location.pathname);
  }, [shared]);

  function submit(event: FormEvent) {
    event.preventDefault();
    setAsked(text.trim());
  }

  function show() {
    const next = EXAMPLES[example % EXAMPLES.length]!;
    setExample(example + 1);
    setText(next);
    setAsked(next);
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">{t("Is this message a scam?")}</h1>
        <p className="mt-2 text-ink-soft">{t("Paste a text, WhatsApp or email message in Arabic or English.")}</p>
        <p className="mt-2 flex items-center gap-2 text-sm font-medium text-ok">
          <Lock aria-hidden className="size-4 shrink-0" />
          {t("It is checked inside this browser tab and is never sent anywhere.")}
        </p>
      </div>

      <Card>
        <form onSubmit={submit}>
          <label htmlFor="message" className="mb-1 block text-sm font-medium">
            {t("The message")}
          </label>
          <textarea
            id="message"
            dir="auto"
            rows={6}
            required
            maxLength={MAX_LENGTH}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="w-full rounded-lg border border-line bg-surface p-3 text-base sm:text-sm"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <Button type="submit" variant="primary">
              <MessageSquareWarning aria-hidden className="size-4" /> {t("Check the message")}
            </Button>
            <Button onClick={show}>{t("Try an example")}</Button>
          </div>
        </form>
      </Card>

      <div aria-live="polite" className="space-y-4">
        {result && (
          <Card>
            <h2 className="flex flex-wrap items-center gap-2 text-base font-semibold">
              <Badge tone={VERDICTS[result.verdict].tone}>{t(VERDICTS[result.verdict].label)}</Badge>
            </h2>
            <p className="mt-2">{t(VERDICTS[result.verdict].advice)}</p>
            {result.signs.length > 0 && (
              <>
                <h3 className="mt-4 text-sm font-semibold">{t("What we noticed")}</h3>
                <ul className="mt-1 list-disc space-y-1 ps-5 text-sm">
                  {result.signs.map((sign) => (
                    <li key={sign}>{t(SIGNS[sign])}</li>
                  ))}
                </ul>
              </>
            )}
            {result.links.length > 0 && (
              <>
                {/* Shown as text on purpose: nothing here should be one tap away. */}
                <h3 className="mt-4 text-sm font-semibold">{t("Links in the message (do not open them)")}</h3>
                <ul className="mt-1 space-y-1 font-mono text-sm">
                  {result.links.map((link, i) => (
                    <li key={i} className="break-all">
                      <bdi dir="ltr">{link}</bdi>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Card>
        )}
      </div>

      <Card title={t("If you already answered it")}>
        <ol className="list-decimal space-y-1 ps-5 text-sm">
          <li>{t("Call your bank on the number printed on your card, not a number from the message.")}</li>
          <li>{t("Block the card or wallet, and change the password and PIN.")}</li>
          <li>{t("Keep the message and note the time: the bank and the police will ask.")}</li>
        </ol>
      </Card>

      <p className="text-sm text-ink-soft">
        {t("On an Android phone, install this site from the browser menu. You can then share a suspicious message straight to it.")}
      </p>

      <p className="text-xs text-ink-soft">
        {t(
          "The warnings are fixed rules. Separately, a model that learned from {count} real messages tells business messages from personal ones; on messages kept aside it wrongly marked {english} of personal English ones and {egypt} of Egyptian ones. Neither can know who really sent a message.",
          {
            count: whole(LEARNED_FROM),
            english: percent(model.metrics.english.verdicts.wanted.bulk),
            egypt: percent(model.metrics.egypt.verdicts.wanted.bulk),
          },
        )}
      </p>
    </div>
  );
}
