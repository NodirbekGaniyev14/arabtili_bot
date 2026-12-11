/** 🎁 «Mening 2026 yilim» (K43) — Duolingo «Year in Review» kabi story varaqlari.
 *
 *  Server raqamlarni hisoblaydi (services/year_review.py). Ekranning o'ng tomoniga bosish — keyingi varaq,
 *  chapiga — oldingi. Ma'lumoti yo'q varaqlar (Oktagon o'ynamagan, sertifikat yo'q…) tushirib qoldiriladi.
 *  Oxirgi varaqda ulashish rasmi (1080×1920): story, bot orqali do'stlarga, havola nusxasi. */

import { useEffect, useMemo, useState } from "react";
import { api, type YearReview as YR, type YearShareInfo } from "../lib/api";

const tg = () => window.Telegram?.WebApp;

const MONTHS_GEN = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];

function dayLabel(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  return m && d ? `${d}-${MONTHS_GEN[m - 1]}` : "";
}

const num = (n: number) => n.toLocaleString("ru-RU").replace(/,/g, " ");

const SKILL = {
  speak: { e: "🗣", label: "gapirish mashqi" },
  write: { e: "✍️", label: "yozma ish" },
  listen: { e: "🎧", label: "tinglash mashqi" },
  read: { e: "📰", label: "maqola" },
} as const;

interface Slide {
  key: string;
  bg: string;
  body: React.ReactNode;
}

function Big({ children }: { children: React.ReactNode }) {
  return <div className="text-[64px] leading-none font-extrabold tracking-tight">{children}</div>;
}

function buildSlides(d: YR): Slide[] {
  const s: Slide[] = [];
  s.push({
    key: "intro",
    bg: "from-emerald-dark via-emerald-deep to-emerald-dark",
    body: (
      <>
        <div className="text-7xl">🎁</div>
        <div className="mt-6 text-sm font-extrabold tracking-[0.2em] text-gold-soft">ARABIY · {d.year}</div>
        <h1 className="mt-2 text-3xl font-extrabold leading-tight">{d.name}, bu sizning arab tili yilingiz!</h1>
        <p className="mt-3 text-white/80 font-semibold">Bir yilda nimalarga erishganingizni ko'rib chiqamiz.</p>
      </>
    ),
  });
  if (d.empty) {
    s.push({
      key: "empty",
      bg: "from-gold to-terracotta",
      body: (
        <>
          <div className="text-7xl">🌱</div>
          <h1 className="mt-6 text-3xl font-extrabold leading-tight">Siz endigina boshladingiz!</h1>
          <p className="mt-3 text-white/85 font-semibold">
            Bu yil hali XP to'plamadingiz. Bugun birinchi darsni o'ting — {d.year + 1}-yil hisobotingiz albatta to'la bo'ladi.
          </p>
        </>
      ),
    });
    return s;
  }
  s.push({
    key: "days",
    bg: "from-sky-500 to-indigo-600",
    body: (
      <>
        <div className="text-6xl">📅</div>
        <div className="mt-6 text-white/80 font-bold">Arab tili bilan o'tgan kunlar</div>
        <Big>{d.active_days} kun</Big>
        {d.first_day && <p className="mt-4 text-white/85 font-semibold">Birinchi kuningiz: {dayLabel(d.first_day)}</p>}
      </>
    ),
  });
  const firstMonth = d.months.findIndex((m) => m.xp > 0);
  const shown = d.months.slice(Math.max(0, firstMonth));
  const mx = Math.max(1, ...shown.map((m) => m.xp));
  s.push({
    key: "xp",
    bg: "from-amber-400 to-orange-600",
    body: (
      <>
        <div className="text-6xl">⚡</div>
        <div className="mt-6 text-white/80 font-bold">Jami to'plangan</div>
        <Big>{num(d.total_xp)} XP</Big>
        {d.best_month && (
          <p className="mt-3 text-white/90 font-semibold">
            Eng kuchli oyingiz — <b>{d.best_month.name}</b>: {num(d.best_month.xp)} XP
          </p>
        )}
        <div className="mt-6 flex items-end gap-1.5 h-28">
          {shown.map((m) => (
            <div key={m.month} className="flex-1 flex flex-col items-center justify-end gap-1">
              <div
                className={`w-full rounded-t-lg ${m.name === d.best_month?.name ? "bg-white" : "bg-white/45"}`}
                style={{ height: `${Math.max(4, (m.xp / mx) * 96)}px` }}
              />
              <div className="text-[10px] font-bold text-white/80">{m.name.slice(0, 3)}</div>
            </div>
          ))}
        </div>
      </>
    ),
  });
  if (d.longest_streak >= 2)
    s.push({
      key: "streak",
      bg: "from-orange-500 to-rose-600",
      body: (
        <>
          <div className="text-6xl">🔥</div>
          <div className="mt-6 text-white/80 font-bold">Eng uzun seriyangiz</div>
          <Big>{d.longest_streak} kun</Big>
          <p className="mt-3 text-white/90 font-semibold">ketma-ket, bir kun ham qoldirmasdan. Zo'r intizom!</p>
        </>
      ),
    });
  if (d.lessons || d.words) {
    const order = ["A0", "A1", "A2", "B1", "B2"];
    const to = order[Math.max(order.indexOf(d.level_from), order.indexOf(d.level_now))] ?? d.level_now;
    s.push({
      key: "path",
      bg: "from-emerald-500 to-teal-700",
      body: (
        <>
          <div className="text-6xl">📚</div>
          {d.lessons > 0 && (
            <>
              <div className="mt-6 text-white/80 font-bold">Tugatilgan darslar</div>
              <Big>{d.lessons} dars</Big>
            </>
          )}
          {d.words > 0 && (
            <p className="mt-4 text-2xl font-extrabold">🧠 {num(d.words)} ta yangi so'z</p>
          )}
          <div className="mt-6 inline-flex items-center gap-3 rounded-2xl bg-white/15 px-4 py-3">
            <span className="text-sm font-bold text-white/80">Daraja yo'li</span>
            <span className="text-2xl font-extrabold">
              {d.level_from === to ? to : `${d.level_from} → ${to}`}
            </span>
          </div>
        </>
      ),
    });
  }
  if (d.hardest)
    s.push({
      key: "hardest",
      bg: "from-violet-600 to-fuchsia-700",
      body: (
        <>
          <div className="text-6xl">💪</div>
          <div className="mt-6 text-white/80 font-bold">Yilning eng qaysar so'zi</div>
          <div className="mt-3 font-arabic text-6xl leading-relaxed" dir="rtl">
            {d.hardest.ar}
          </div>
          <p className="text-white/90 font-semibold">{d.hardest.uz}</p>
          <p className="mt-4 text-lg font-extrabold">
            {d.hardest.beaten
              ? `${d.hardest.lapses} marta adashgansiz — lekin baribir yengdingiz!`
              : `${d.hardest.lapses} marta qiyin bo'ldi — ${d.year + 1}-yilda uni albatta yengasiz!`}
          </p>
        </>
      ),
    });
  const skills = (Object.keys(SKILL) as (keyof typeof SKILL)[]).filter((k) => d.skills[k] > 0);
  if (skills.length || d.battles)
    s.push({
      key: "skills",
      bg: "from-cyan-500 to-blue-700",
      body: (
        <>
          <div className="text-6xl">🎯</div>
          <div className="mt-6 text-white/80 font-bold">Mashg'ulotlaringiz</div>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {skills.map((k) => (
              <div
                key={k}
                className={`rounded-2xl px-3 py-3 ${k === d.favorite ? "bg-white text-blue-800" : "bg-white/15"}`}
              >
                <div className="text-3xl font-extrabold">
                  {SKILL[k].e} {d.skills[k]}
                </div>
                <div className="text-xs font-bold opacity-80">{SKILL[k].label}</div>
              </div>
            ))}
            {d.battles > 0 && (
              <div className="rounded-2xl px-3 py-3 bg-white/15">
                <div className="text-3xl font-extrabold">⚔️ {d.wins}</div>
                <div className="text-xs font-bold opacity-80">Oktagonda g'alaba ({d.battles} jang)</div>
              </div>
            )}
          </div>
          {d.favorite && (
            <p className="mt-4 text-white/90 font-semibold">Eng sevimlisi — {SKILL[d.favorite].label} (oq kartada).</p>
          )}
        </>
      ),
    });
  s.push({
    key: "persona",
    bg: "from-indigo-700 to-slate-900",
    body: (
      <>
        <div className="text-8xl">{d.persona.emoji}</div>
        <div className="mt-6 text-white/80 font-bold">Siz qanday o'quvchisiz?</div>
        <h1 className="mt-1 text-4xl font-extrabold leading-tight">{d.persona.title}</h1>
        <p className="mt-3 text-white/85 font-semibold">{d.persona.desc}</p>
      </>
    ),
  });
  if (d.top_pct || d.certificates)
    s.push({
      key: "top",
      bg: "from-yellow-400 to-amber-600",
      body: (
        <>
          <div className="text-7xl">🏆</div>
          {d.top_pct && (
            <>
              <div className="mt-6 text-white/85 font-bold">Faollik bo'yicha siz</div>
              <Big>TOP {d.top_pct}%</Big>
              <p className="mt-3 text-white/90 font-semibold">o'quvchilar qatoridasiz. Barakalla!</p>
            </>
          )}
          {d.certificates > 0 && (
            <>
              {!d.top_pct && <div className="mt-6 text-white/85 font-bold">Yil davomidagi yutuqlaringiz</div>}
              <p className="mt-3 text-4xl font-extrabold">🎓 {d.certificates} ta sertifikat</p>
              <p className="mt-2 text-white/90 font-semibold">Har biri — mehnatingizning rasmiy isboti.</p>
            </>
          )}
        </>
      ),
    });
  s.push({ key: "share", bg: "from-emerald-dark via-emerald-deep to-emerald-dark", body: null });
  return s;
}

export default function YearReview({ onClose }: { onClose: () => void }) {
  const [data, setData] = useState<YR | null>(null);
  const [error, setError] = useState(false);
  const [i, setI] = useState(0);

  useEffect(() => {
    api.year().then(setData).catch(() => setError(true));
  }, []);

  const slides = useMemo(() => (data ? buildSlides(data) : []), [data]);
  const cur = slides[i];

  const go = (delta: number) => {
    const n = Math.min(slides.length - 1, Math.max(0, i + delta));
    if (n !== i) {
      setI(n);
      tg()?.HapticFeedback?.impactOccurred("light");
    }
  };

  return (
    <div className={`fixed inset-0 z-50 bg-gradient-to-br ${cur?.bg ?? "from-emerald-dark to-emerald-deep"} text-white`}>
      <div className="max-w-md mx-auto h-full flex flex-col px-5 pt-4 pb-8">
        {/* Story chiziqlari */}
        <div className="flex gap-1">
          {slides.map((sl, k) => (
            <div key={sl.key} className="flex-1 h-1 rounded-full bg-white/25 overflow-hidden">
              <div className={`h-full bg-white transition-all duration-300 ${k <= i ? "w-full" : "w-0"}`} />
            </div>
          ))}
        </div>
        <div className="relative z-10 mt-3 flex items-center justify-between">
          <div className="text-xs font-extrabold tracking-[0.18em] text-white/75">MENING {data?.year ?? 2026} YILIM</div>
          <button onClick={onClose} className="w-9 h-9 rounded-full bg-white/15 font-extrabold active:scale-90">
            ✕
          </button>
        </div>

        {error && <p className="m-auto font-bold">Yuklab bo'lmadi. Keyinroq urinib ko'ring.</p>}
        {!data && !error && <div className="m-auto w-12 h-12 rounded-2xl bg-white/30 animate-pulse" />}

        {cur && cur.key !== "share" && (
          <>
            <div className="flex-1 flex flex-col justify-center select-none pointer-events-none">
              <div key={cur.key} className="tour-pop">
                {cur.body}
              </div>
            </div>
            {/* Bosish zonalari butun ekran bo'ylab (keng ekranda ustun chetiga bosilsa ham): chap — orqaga, o'ng — oldinga */}
            <button aria-label="Oldingi" className="fixed left-0 top-16 bottom-0 w-1/3" onClick={() => go(-1)} />
            <button aria-label="Keyingi" className="fixed right-0 top-16 bottom-0 w-2/3" onClick={() => go(1)} />
          </>
        )}
        {cur && cur.key !== "share" && (
          <p className="text-center text-xs font-bold text-white/60">Ekranga bosing — davom etamiz ›</p>
        )}
        {cur?.key === "share" && data && <ShareSlide data={data} onBack={() => go(-1)} onClose={onClose} />}
      </div>
    </div>
  );
}

function ShareSlide({ data, onBack, onClose }: { data: YR; onBack: () => void; onClose: () => void }) {
  const [info, setInfo] = useState<YearShareInfo | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [err, setErr] = useState(false);

  useEffect(() => {
    if (data.empty) return;
    api.yearShare(false).then(setInfo).catch(() => setErr(true));
  }, [data.empty]);

  const canStory = !!tg()?.shareToStory && !!tg()?.isVersionAtLeast?.("7.8") && !!info?.url.startsWith("https://");

  const toStory = () => {
    if (!info) return;
    try {
      tg()?.shareToStory?.(info.url, { text: info.caption, widget_link: { url: info.ref_link, name: "Arabiy — arab tili" } });
    } catch {
      setNotice("Story ochilmadi — Telegram'ni yangilang yoki botga yuboring");
    }
  };
  const toBot = async () => {
    setBusy(true);
    setNotice("");
    try {
      const r = await api.yearShare(true);
      setInfo(r);
      setNotice(r.sent ? "✅ Rasm botga yuborildi — do'stlaringizga forward qiling" : "Botga yuborib bo'lmadi — havolani nusxalang");
    } catch {
      setNotice("Xatolik — keyinroq urinib ko'ring");
    } finally {
      setBusy(false);
    }
  };
  const copy = async () => {
    if (!info) return;
    try {
      await navigator.clipboard.writeText(info.caption);
      setNotice("✅ Matn va havola nusxalandi");
    } catch {
      setNotice(info.ref_link);
    }
  };

  if (data.empty)
    return (
      <div className="flex-1 flex flex-col justify-center">
        <h1 className="text-3xl font-extrabold">{data.year + 1}-yil sizniki! 🚀</h1>
        <button onClick={onClose} className="mt-6 w-full rounded-2xl bg-white text-emerald-deep py-4 font-extrabold text-lg">
          Darsni boshlash
        </button>
      </div>
    );

  return (
    <div className="flex-1 flex flex-col overflow-y-auto">
      <h1 className="mt-4 text-2xl font-extrabold">Yilingiz bir rasmda 🎉</h1>
      <p className="text-white/80 text-sm font-semibold">Do'stlaringizga ko'rsating — kartada taklif havolangiz bor.</p>
      <div className="mt-4 mx-auto w-[190px] rounded-2xl overflow-hidden shadow-2xl bg-white/10 aspect-[9/16]">
        {info ? (
          <img src={info.path} alt="Yil yakuni kartasi" className="block w-full" />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-sm font-bold text-white/70">
            {err ? "Rasm yasalmadi" : "Yasalmoqda…"}
          </div>
        )}
      </div>
      <div className="mt-5 space-y-2">
        {canStory && (
          <button onClick={toStory} className="w-full rounded-2xl bg-white text-emerald-deep py-3.5 font-extrabold active:scale-[0.98]">
            📲 Story'ga joylash
          </button>
        )}
        <button
          onClick={toBot}
          disabled={busy || !info}
          className="w-full rounded-2xl bg-gold py-3.5 font-extrabold disabled:opacity-60 active:scale-[0.98]"
        >
          {busy ? "Yuborilmoqda…" : "👥 Do'stlarga yuborish (bot orqali)"}
        </button>
        <button onClick={copy} disabled={!info} className="w-full rounded-2xl bg-white/15 py-3 font-extrabold active:scale-[0.98]">
          🔗 Matn va havolani nusxalash
        </button>
        <button onClick={onBack} className="w-full py-2 text-sm font-bold text-white/70">
          ‹ Orqaga
        </button>
      </div>
      {notice && <p className="mt-2 text-center text-xs font-bold break-all">{notice}</p>}
    </div>
  );
}
