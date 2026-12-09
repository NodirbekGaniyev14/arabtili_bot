/** 🎧 Dars TINGLASH dialogi (K40).
 *
 *  Ilgari darsdagi tinglash bitta so'z edi (A1–B1 darslarining deyarli hammasida) — bu tinglab tushunish emas.
 *  Endi: ikki kishi gaplashadi (erkak/ayol ovozi, har qator o'z mp3 si). Matn avval YOPIQ — o'quvchi faqat
 *  eshitadi, tushunish savollariga javob beradi, keyin matn (arabcha + tarjima) ochiladi va har qatorni
 *  bosib qayta eshitsa bo'ladi. Savollar ball bermaydi — o'z-o'zini tekshirish (o'qish bloki kabi). */

import { useEffect, useMemo, useRef, useState } from "react";
import type { V2Dialogue } from "../../lib/api";
import { isSoundOn, playAudioWatch, stopAudio } from "../../lib/audio";
import ArabicText from "./ArabicText";

const tg = () => window.Telegram?.WebApp;
const GAP_MS = 450; // qatorlar orasidagi pauza — navbat almashgani sezilsin

function shuffled<T>(arr: T[]): T[] {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

const AVATAR = { m: "🧔", f: "🧕" } as const;

export default function LessonListen({
  dialogue: d,
  lookup,
  onNext,
}: {
  dialogue: V2Dialogue;
  lookup: Map<string, { ar: string; uz: string }>;
  onNext: () => void;
}) {
  const [cur, setCur] = useState(-1); // chalinayotgan qator
  const [playingAll, setPlayingAll] = useState(false);
  const [listened, setListened] = useState(0); // oxirigacha eshitilgan marta
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [showText, setShowText] = useState(false);
  const [noSound, setNoSound] = useState(false);
  const token = useRef(0); // ketma-ketlikni bekor qilish: har yangi ijroda +1
  const timer = useRef<number | undefined>(undefined);

  const options = useMemo(() => d.questions.map((q) => shuffled(q.options)), [d]);
  const firstVoice = d.lines[0]?.voice ?? "m";

  const halt = () => {
    token.current++;
    window.clearTimeout(timer.current);
    setPlayingAll(false);
    setCur(-1);
  };

  useEffect(
    () => () => {
      token.current++;
      window.clearTimeout(timer.current);
      stopAudio();
    },
    []
  );

  const playFrom = (i: number, t: number) => {
    if (t !== token.current) return;
    if (i >= d.lines.length) {
      setPlayingAll(false);
      setCur(-1);
      setListened((n) => n + 1);
      return;
    }
    setCur(i);
    const ok = playAudioWatch(d.lines[i].audio, () => {
      if (t !== token.current) return;
      timer.current = window.setTimeout(() => playFrom(i + 1, t), GAP_MS);
    });
    if (!ok) {
      setNoSound(!isSoundOn());
      setPlayingAll(false);
      setCur(-1);
    }
  };

  const playAll = () => {
    if (playingAll) {
      halt();
      stopAudio();
      return;
    }
    tg()?.HapticFeedback?.impactOccurred("light");
    halt();
    const t = token.current;
    setPlayingAll(true);
    playFrom(0, t);
  };

  const playLine = (i: number) => {
    halt();
    const t = token.current;
    setCur(i);
    const ok = playAudioWatch(d.lines[i].audio, () => {
      if (t === token.current) setCur(-1);
    });
    if (!ok) {
      setNoSound(!isSoundOn());
      setCur(-1);
    }
  };

  const nAnswered = Object.keys(answers).length;
  const nRight = d.questions.filter((q, i) => answers[i] === q.a).length;
  const allAnswered = nAnswered === d.questions.length;
  const canAnswer = listened > 0 || showText || noSound;

  const choose = (qi: number, opt: string) => {
    if (answers[qi] !== undefined) return;
    const right = opt === d.questions[qi].a;
    tg()?.HapticFeedback?.notificationOccurred(right ? "success" : "error");
    const next = { ...answers, [qi]: opt };
    setAnswers(next);
    if (Object.keys(next).length === d.questions.length) setShowText(true);
  };

  return (
    <div className="pt-4">
      <div className="text-[11px] font-extrabold tracking-[0.14em] text-ink-soft mb-2">🎧 TINGLASH · DIALOG</div>

      <div className="rounded-2xl bg-card border border-cardline p-4">
        <p className="text-sm font-bold leading-snug">{d.scene_uz}</p>
        <p className="mt-1 text-xs text-ink-soft font-semibold">
          {AVATAR.m} {d.names.m} · {AVATAR.f} {d.names.f}
        </p>
      </div>

      <button
        onClick={playAll}
        className={`mt-4 w-full rounded-2xl py-4 font-extrabold text-lg flex items-center justify-center gap-2 active:scale-[0.98] transition-transform ${
          playingAll ? "bg-card border-2 border-emerald-deep text-emerald-deep" : "bg-emerald-deep text-white"
        }`}
      >
        {playingAll ? "⏸ To'xtatish" : listened > 0 ? "🔁 Yana tinglash" : "▶ Dialogni tinglash"}
      </button>
      {noSound && (
        <p className="mt-2 text-xs font-bold text-terracotta text-center">
          🔇 Ovoz o'chirilgan — Profil → Sozlamalar → Ovoz
        </p>
      )}
      {!showText && listened === 0 && !noSound && (
        <p className="mt-2 text-[11px] text-ink-soft font-semibold text-center">
          Matn yopiq: avval faqat quloq bilan tushunishga harakat qiling
        </p>
      )}

      {/* Suhbat pufakchalari: matn ochilguncha faqat kim gapirayotgani ko'rinadi */}
      <div className="mt-4 space-y-2">
        {d.lines.map((ln, i) => {
          const right = ln.voice === firstVoice;
          const active = cur === i;
          return (
            <div key={i} className={`flex items-end gap-2 ${right ? "flex-row-reverse" : ""}`}>
              <div className="text-2xl leading-none select-none">{AVATAR[ln.voice]}</div>
              {/* div (button emas): ichidagi ArabicText so'zlari o'zi button — ichma-ich button bo'lmasin */}
              <div
                role="button"
                tabIndex={0}
                onClick={() => playLine(i)}
                className={`max-w-[82%] cursor-pointer rounded-2xl px-4 py-2.5 border text-left transition-colors ${
                  active
                    ? "bg-gold-soft border-gold"
                    : right
                      ? "bg-card border-cardline"
                      : "bg-sand border-cardline"
                } ${right ? "rounded-br-md" : "rounded-bl-md"}`}
              >
                <div className="text-[10px] font-extrabold text-ink-soft tracking-wide">
                  {d.names[ln.voice]} {active ? "🔊" : ""}
                </div>
                {showText ? (
                  <>
                    <div
                      dir="rtl"
                      className="mt-0.5 text-xl leading-loose text-right"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <ArabicText text={ln.ar} lookup={lookup} />
                    </div>
                    <div className="text-xs text-ink-soft font-semibold">{ln.uz}</div>
                  </>
                ) : (
                  <div className={`mt-1 text-lg tracking-[0.3em] ${active ? "text-gold animate-pulse" : "text-ink-soft"}`}>
                    • • •
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Tushunish savollari */}
      <div className="mt-5 text-[11px] font-extrabold tracking-[0.14em] text-ink-soft mb-2">
        ❓ SAVOLLAR {allAnswered ? `· ${nRight}/${d.questions.length}` : ""}
      </div>
      {!canAnswer && (
        <p className="text-xs text-ink-soft font-semibold">Savollar dialogni bir marta tinglagach ochiladi.</p>
      )}
      {d.questions.map((q, qi) => {
        const picked = answers[qi];
        return (
          <div
            key={qi}
            className={`mt-2 rounded-2xl bg-card border border-cardline p-4 ${canAnswer ? "" : "opacity-40 pointer-events-none"}`}
          >
            <p className="text-sm font-bold">{q.q_uz}</p>
            <div className="mt-2 grid gap-2">
              {options[qi].map((opt) => {
                const isRight = opt === q.a;
                const state =
                  picked === undefined
                    ? "bg-sand border-cardline"
                    : isRight
                      ? "bg-emerald-deep border-emerald-deep text-white"
                      : picked === opt
                        ? "bg-terracotta border-terracotta text-white"
                        : "bg-sand border-cardline opacity-60";
                return (
                  <button
                    key={opt}
                    onClick={() => choose(qi, opt)}
                    disabled={picked !== undefined}
                    className={`rounded-xl border px-3 py-2.5 text-sm font-bold text-left active:scale-[0.98] transition ${state}`}
                  >
                    {opt}
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}

      {!showText && (
        <button
          onClick={() => setShowText(true)}
          className="mt-4 w-full text-xs font-extrabold text-ink-soft underline underline-offset-4"
        >
          Matnni ko'rish
        </button>
      )}
      {showText && (
        <p className="mt-3 text-[11px] text-ink-soft font-semibold text-center">
          💡 Qatorni bosing — qayta eshitasiz; so'zni bosing — tarjimasi
        </p>
      )}

      <button
        onClick={() => {
          halt();
          stopAudio();
          tg()?.HapticFeedback?.impactOccurred("light");
          onNext();
        }}
        className="mt-6 w-full rounded-2xl bg-emerald-deep py-4 text-white font-extrabold text-lg active:scale-[0.98] transition-transform"
      >
        Keyingi
      </button>
    </div>
  );
}
