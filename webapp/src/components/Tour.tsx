import { useEffect, useLayoutEffect, useRef, useState } from "react";

/** Bosh sahifa yo'riqnomasi — yangi foydalanuvchiga bo'limlarni birma-bir ko'rsatadi.
 *
 *  Har qadam bo'limni yoritadi (atrofi qorong'i, chegarasi sariq) va yonida sariq karta:
 *  bo'lim nomi, nima qiladi, «N / M», «‹ Orqaga», «Keyingi», «Boshqa ko'rsatilmasin».
 *  Bo'limlar `data-tour="<id>"` atributi bilan topiladi (Home.tsx, TodayPlan.tsx, NavBar.tsx);
 *  sahifada yo'q bo'lim (masalan, tanishuv kartasi) o'tkazib yuboriladi. */

export interface TourStep {
  id: string;
  icon: string;
  title: string;
  text: string;
}

export const TOUR_STEPS: TourStep[] = [
  {
    id: "intro",
    icon: "🐪",
    title: "Jamal bilan tanishing",
    text: "AI ustoz Jamal siz bilan arabcha salomlashadi va ismingizni so'raydi. 1 daqiqa, bepul — xato qilsangiz ham yumshoq tuzatadi.",
  },
  {
    id: "today",
    icon: "🎯",
    title: "Bugungi reja",
    text: "Har kungi vazifalar: dars, takrorlash, kunlik speaking savoli va yangi so'zlar. Halqa — bugungi XP maqsadingiz. Har kuni shug'ullansangiz, streak 🔥 o'sadi.",
  },
  {
    id: "next",
    icon: "📖",
    title: "Keyingi dars",
    text: "Asosiy darslar bepul, A0 dan B2 gacha ketma-ket. Har darsda yangi so'zlar, mashqlar va mikro-test — 60% dan o'tsangiz, keyingisi ochiladi.",
  },
  {
    id: "vocab",
    icon: "📚",
    title: "Lug'at bo'limi",
    text: "6000 so'z darajalar va mavzular bo'yicha: 5 talik fleshkarta, eshitib yodlash, keyin 10 savollik test va XP.",
  },
  {
    id: "battle",
    icon: "⚔️",
    title: "Oktagon",
    text: "1v1 lug'at jangi: 10 savol, har biriga 10 soniya. Tez va to'g'ri javob — ko'p ball, liga va haftalik jadval.",
  },
  {
    id: "tutor",
    icon: "🤖",
    title: "AI ustoz",
    text: "Darajangizda arabcha suhbat, talaffuz mashqi va mock imtihon. Ovozli javobingiz tekshiriladi, xatolar tushuntiriladi. Bepul — kuniga 3 ta, ko'prog'i VIP bilan.",
  },
  {
    id: "modes",
    icon: "🧩",
    title: "Rejimlar",
    text: "Daraja imtihoni va sertifikat, haftalik chellenj, zaif so'zlar testi, rol o'yini, grammatika ma'lumotnomasi va boshqa mashqlar — hammasi shu yerda.",
  },
  {
    id: "nav",
    icon: "🧭",
    title: "Pastki menyu",
    text: "Darslar — butun yo'l xaritasi. Lug'at — so'zlar. Takror — so'zlar unutilmasdan oldin qaytadi. Reyting — haftalik bellashuv. Profil — sozlamalar, VIP va yordam.",
  },
];

const PAD = 6; // yoritish bo'lim chetidan shuncha kengroq
const GAP = 14; // karta va bo'lim orasi (strelka shu yerda)
const EDGE = 12; // ekran chetidan eng kam masofa
const YELLOW = "#f5bf3a";
const INK = "#1d1a12";

const tap = () => window.Telegram?.WebApp.HapticFeedback?.impactOccurred("light");

function findTarget(id: string): HTMLElement | null {
  return document.querySelector<HTMLElement>(`[data-tour="${id}"]`);
}

interface Props {
  /** Ko'rsatish mumkin: bosh sahifa ochiq, ustida boshqa oyna yo'q */
  open: boolean;
  /** forever — oxirigacha ko'rildi yoki «Boshqa ko'rsatilmasin»; false — ✕ bilan yopildi */
  onClose: (forever: boolean) => void;
}

export default function Tour({ open, onClose }: Props) {
  const [steps, setSteps] = useState<TourStep[] | null>(null);
  const [i, setI] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [cardH, setCardH] = useState(240);
  const cardRef = useRef<HTMLDivElement>(null);

  // Boshlash: bosh sahifa chizilib, ma'lumotlar kelguncha biroz kutamiz, keyin bor bo'limlarni yig'amiz
  useEffect(() => {
    if (!open) {
      setSteps(null);
      return;
    }
    const t = setTimeout(() => {
      const avail = TOUR_STEPS.filter((s) => findTarget(s.id));
      if (!avail.length) return;
      setI(0);
      setSteps(avail);
    }, 700);
    return () => clearTimeout(t);
  }, [open]);

  const step = steps?.[i];

  // Bo'limni ko'rinadigan joyga suramiz (karta ham sig'sin), keyin o'lchab turamiz
  useEffect(() => {
    if (!step) return;
    const el = findTarget(step.id);
    if (!el) return;
    const measure = () => setRect(el.getBoundingClientRect());
    if (getComputedStyle(el).position !== "fixed") {
      const r = el.getBoundingClientRect();
      const vh = window.innerHeight;
      const total = r.height + PAD * 2 + GAP + cardH;
      const offset = total <= vh - EDGE * 2 ? Math.max(EDGE + PAD, (vh - total) / 2 + PAD) : EDGE + PAD;
      window.scrollTo({ top: Math.max(0, window.scrollY + r.top - offset), behavior: "smooth" });
    }
    measure();
    // Silliq surish va kech yuklangan ma'lumot (kartalar balandligi) — o'lchamni kuzatamiz
    const timer = setInterval(measure, 250);
    window.addEventListener("scroll", measure, { passive: true });
    window.addEventListener("resize", measure);
    return () => {
      clearInterval(timer);
      window.removeEventListener("scroll", measure);
      window.removeEventListener("resize", measure);
    };
    // cardH ataylab yo'q: karta balandligi o'zgarsa qayta surmaymiz
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step]);

  useLayoutEffect(() => {
    const h = cardRef.current?.offsetHeight;
    if (h && Math.abs(h - cardH) > 1) setCardH(h);
  });

  if (!open || !steps || !step || !rect) return null;

  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const last = i === steps.length - 1;

  // Yoritilgan joy — ekran ichida qoladi
  const hTop = Math.max(rect.top - PAD, 4);
  const hBottom = Math.min(rect.bottom + PAD, vh - 4);
  const hole = {
    top: hTop,
    left: Math.max(rect.left - PAD, 4),
    width: Math.min(rect.width + PAD * 2, vw - 8),
    height: Math.max(hBottom - hTop, 0),
  };

  // Karta: pastida joy bo'lsa — pastda, bo'lmasa — tepada, ikkalasida ham bo'lmasa — ekran chetida
  const cardW = Math.min(vw - EDGE * 2, 420);
  const cardLeft = (vw - cardW) / 2;
  const spaceBelow = vh - (hole.top + hole.height);
  const spaceAbove = hole.top;
  let place: "below" | "above" | "pinned";
  let cardTop: number;
  if (spaceBelow >= cardH + GAP + EDGE) {
    place = "below";
    cardTop = hole.top + hole.height + GAP;
  } else if (spaceAbove >= cardH + GAP + EDGE) {
    place = "above";
    cardTop = hole.top - GAP - cardH;
  } else {
    place = "pinned";
    cardTop = spaceBelow >= spaceAbove ? vh - cardH - EDGE : EDGE;
  }
  const arrowX = Math.min(Math.max(rect.left + rect.width / 2 - cardLeft, 28), cardW - 28);

  const go = (to: number) => {
    tap();
    setI(to);
  };
  const close = (forever: boolean) => {
    tap();
    setSteps(null);
    onClose(forever);
  };

  return (
    <div className="fixed inset-0 z-[90]" style={{ touchAction: "none" }} role="dialog" aria-modal="true" aria-label="Yo'riqnoma">
      {/* Bosishlarni ushlaydi — tur paytida orqadagi tugmalar ishlamaydi */}
      <div className="absolute inset-0" />

      {/* Yoritish: atrofi qorong'i (katta soya), bo'lim chegarasi sariq */}
      <div
        className="absolute pointer-events-none"
        style={{
          top: hole.top,
          left: hole.left,
          width: hole.width,
          height: hole.height,
          borderRadius: step.id === "nav" ? 16 : 26,
          border: `3px solid ${YELLOW}`,
          boxShadow: "0 0 0 9999px rgba(8, 10, 9, 0.72)",
          transition: "top .25s ease, left .25s ease, width .25s ease, height .25s ease",
        }}
      />

      <div
        ref={cardRef}
        key={step.id}
        className="tour-pop absolute rounded-[28px] px-5 pt-4 pb-4 shadow-2xl"
        style={{ top: cardTop, left: cardLeft, width: cardW, background: YELLOW, color: INK }}
        aria-live="polite"
      >
        {place !== "pinned" && (
          <span
            aria-hidden
            className="absolute w-4 h-4 rotate-45"
            style={{
              left: arrowX - 8,
              background: YELLOW,
              ...(place === "below" ? { top: -7 } : { bottom: -7 }),
            }}
          />
        )}

        <div className="flex items-start gap-2.5">
          <span className="text-[26px] leading-none pt-0.5">{step.icon}</span>
          <h2 className="min-w-0 flex-1 text-[21px] font-extrabold leading-tight">{step.title}</h2>
          <button
            onClick={() => close(false)}
            aria-label="Yopish"
            className="-mr-1 -mt-1 w-9 h-9 shrink-0 rounded-full flex items-center justify-center text-[22px] font-bold active:bg-black/10"
          >
            ✕
          </button>
        </div>

        <p className="mt-2 text-[14.5px] font-semibold leading-snug">{step.text}</p>

        <div className="mt-4 flex items-center gap-2">
          <span className="text-[17px] font-extrabold tabular-nums">
            {i + 1} / {steps.length}
          </span>
          <span className="flex-1" />
          {i > 0 && (
            <button
              onClick={() => go(i - 1)}
              className="rounded-full px-3 py-2.5 text-[15px] font-extrabold active:bg-black/10"
            >
              ‹ Orqaga
            </button>
          )}
          <button
            onClick={() => (last ? close(true) : go(i + 1))}
            className="rounded-full px-6 py-3 text-[15px] font-extrabold text-white active:scale-95 transition-transform"
            style={{ background: INK }}
          >
            {last ? "Tushunarli ✓" : "Keyingi"}
          </button>
        </div>

        {!last && (
          <div className="mt-3 flex justify-center">
            <button
              onClick={() => close(true)}
              className="rounded-full bg-black/10 px-5 py-2 text-[13px] font-extrabold active:bg-black/20"
            >
              Boshqa ko'rsatilmasin
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
