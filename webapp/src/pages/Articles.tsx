/** 📰 Maqolalar (K41) — har darajaga qisqa rasmli matnlar.
 *
 *  Muqova bepul: katta emoji + rangli fon (egasi qarori, 2026-12-09). O'qish oynasi: muqova → sarlavha →
 *  🔊 butun matn ovozi → gaplar (so'zni bosganda tarjima, «Tarjima» tugmasi bilan o'zbekchasi) →
 *  3 ta savol (server baholaydi, XP maqola uchun bir marta). */

import { useEffect, useMemo, useState } from "react";
import { api, type Article, type ArticleCard, type ArticleCheck, type ArticleList } from "../lib/api";
import { playAudioWatch, stopAudio } from "../lib/audio";
import ArabicText, { stripHarakat, type RevealInfo } from "./v2/ArabicText";

const tg = () => window.Telegram?.WebApp;

/** Muqova ranglari (kontentdagi `bg`) — yorug' va qorong'i mavzuda ham o'qiladi */
const BG: Record<string, string> = {
  sky: "from-sky-200 to-sky-400",
  sand: "from-amber-100 to-amber-300",
  mint: "from-emerald-200 to-emerald-400",
  rose: "from-rose-200 to-rose-400",
  violet: "from-violet-200 to-violet-400",
  sun: "from-yellow-200 to-orange-300",
  night: "from-indigo-300 to-slate-500",
};

function Cover({ a, big }: { a: ArticleCard; big?: boolean }) {
  return (
    <div
      className={`bg-gradient-to-br ${BG[a.bg] || BG.sand} flex items-center justify-center select-none ${
        big ? "h-44 rounded-3xl" : "h-24 rounded-2xl"
      }`}
    >
      <span className={big ? "text-[72px] leading-none tracking-widest" : "text-[40px] leading-none tracking-wide"}>
        {a.cover}
      </span>
    </div>
  );
}

export default function Articles({ onClose }: { onClose: () => void }) {
  const [list, setList] = useState<ArticleList | null>(null);
  const [level, setLevel] = useState<string>("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [error, setError] = useState(false);

  const load = () =>
    api
      .articles()
      .then((l) => {
        setList(l);
        setLevel((cur) => cur || l.level);
      })
      .catch(() => setError(true));

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (openId) {
    return (
      <Reader
        id={openId}
        onBack={() => {
          setOpenId(null);
          load();
        }}
      />
    );
  }

  const current = list?.levels.find((l) => l.level === level);

  return (
    <div className="fixed inset-0 z-30 bg-sand overflow-y-auto">
      <div className="max-w-md mx-auto px-4 pt-5 pb-24">
        <div className="flex items-center gap-3">
          <button onClick={onClose} className="text-2xl text-ink-soft font-bold leading-none active:opacity-60">
            ✕
          </button>
          <div>
            <h1 className="text-xl font-extrabold leading-tight">📰 Maqolalar</h1>
            <p className="text-xs text-ink-soft font-semibold">Qisqa matnlar · ovoz · savollar</p>
          </div>
        </div>

        {error && <p className="mt-6 text-center font-bold">Yuklab bo'lmadi. Qayta urinib ko'ring.</p>}
        {!list && !error && <div className="mt-10 mx-auto w-10 h-10 rounded-xl bg-emerald-deep animate-pulse" />}

        {list && (
          <>
            <div className="mt-4 flex gap-2 overflow-x-auto pb-1">
              {list.levels.map((l) => {
                const done = l.articles.filter((a) => a.done).length;
                return (
                  <button
                    key={l.level}
                    onClick={() => setLevel(l.level)}
                    className={`shrink-0 rounded-xl px-3.5 py-2 text-sm font-extrabold border transition-colors ${
                      level === l.level ? "bg-emerald-deep border-emerald-deep text-white" : "bg-card border-cardline"
                    }`}
                  >
                    {l.level}
                    <span className={`ml-1 text-[11px] ${level === l.level ? "text-white/80" : "text-ink-soft"}`}>
                      {done}/{l.articles.length}
                    </span>
                  </button>
                );
              })}
            </div>
            {level === list.level && (
              <p className="mt-2 text-[11px] text-ink-soft font-semibold">Sizning darajangiz</p>
            )}

            <div className="mt-3 grid grid-cols-2 gap-3">
              {current?.articles.map((a) => (
                <button
                  key={a.id}
                  onClick={() => {
                    tg()?.HapticFeedback?.impactOccurred("light");
                    setOpenId(a.id);
                  }}
                  className="rounded-2xl bg-card border border-cardline p-2 text-left active:scale-95 transition-transform"
                >
                  <div className="relative">
                    <Cover a={a} />
                    {a.done && (
                      <span className="absolute top-1.5 right-1.5 rounded-full bg-emerald-deep text-white text-[11px] font-extrabold px-1.5 py-0.5">
                        ✓
                      </span>
                    )}
                  </div>
                  <div className="mt-2 px-1 text-sm font-extrabold leading-snug">{a.title_uz}</div>
                  <div className="px-1 font-arabic text-base text-emerald-dark leading-relaxed" dir="rtl">
                    {a.title_ar}
                  </div>
                  <div className="px-1 text-[11px] text-ink-soft font-semibold">{a.words} so'z</div>
                </button>
              ))}
            </div>
            {current && current.articles.length === 0 && (
              <p className="mt-6 text-center text-sm text-ink-soft font-semibold">Bu darajaga maqolalar tez orada.</p>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function Reader({ id, onBack }: { id: string; onBack: () => void }) {
  const [a, setA] = useState<Article | null>(null);
  const [error, setError] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [showUz, setShowUz] = useState(false);
  const [picked, setPicked] = useState<Record<number, string>>({});
  const [result, setResult] = useState<ArticleCheck | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.article(id).then(setA).catch(() => setError(true));
    return () => stopAudio();
  }, [id]);

  const lookup = useMemo(() => {
    const m = new Map<string, RevealInfo>();
    a?.glossary.forEach((g) => m.set(stripHarakat(g.w), { ar: g.w, uz: g.uz }));
    return m;
  }, [a]);

  const play = () => {
    if (!a) return;
    if (playing) {
      stopAudio();
      setPlaying(false);
      return;
    }
    if (playAudioWatch(a.audio, () => setPlaying(false))) setPlaying(true);
  };

  const submit = async () => {
    if (!a || busy) return;
    setBusy(true);
    try {
      const r = await api.articleCheck(a.id, a.questions.map((_, i) => picked[i] ?? ""));
      setResult(r);
      tg()?.HapticFeedback?.notificationOccurred(r.correct === r.total ? "success" : "warning");
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };

  const allPicked = a ? a.questions.every((_, i) => picked[i] !== undefined) : false;

  return (
    <div className="fixed inset-0 z-30 bg-sand overflow-y-auto">
      <div className="max-w-md mx-auto px-4 pt-5 pb-24">
        <button onClick={onBack} className="text-sm font-extrabold text-ink-soft active:opacity-60">
          ← Maqolalar
        </button>
        {error && <p className="mt-6 text-center font-bold">Xatolik. Qayta urinib ko'ring.</p>}
        {!a && !error && <div className="mt-10 mx-auto w-10 h-10 rounded-xl bg-emerald-deep animate-pulse" />}

        {a && (
          <>
            <div className="mt-3">
              <Cover a={a} big />
            </div>
            <div className="mt-4 text-[11px] font-extrabold tracking-[0.14em] text-ink-soft">
              {a.level} · {a.words} SO'Z
            </div>
            <h1 className="mt-0.5 text-2xl font-extrabold leading-snug">{a.title_uz}</h1>
            <div className="font-arabic text-3xl text-emerald-deep leading-relaxed" dir="rtl">
              {a.title_ar}
            </div>

            <div className="mt-4 grid grid-cols-2 gap-2">
              <button
                onClick={play}
                className={`rounded-2xl py-3 font-extrabold text-sm active:scale-95 transition-transform ${
                  playing ? "bg-card border-2 border-emerald-deep text-emerald-deep" : "bg-emerald-deep text-white"
                }`}
              >
                {playing ? "⏸ To'xtatish" : "🔊 Tinglash"}
              </button>
              <button
                onClick={() => setShowUz((v) => !v)}
                className={`rounded-2xl py-3 font-extrabold text-sm border active:scale-95 transition-transform ${
                  showUz ? "bg-gold-soft border-gold" : "bg-card border-cardline"
                }`}
              >
                {showUz ? "🙈 Tarjimani yopish" : "📝 Tarjima"}
              </button>
            </div>

            <div className="mt-4 rounded-3xl bg-card border border-cardline p-5 space-y-3">
              {a.sentences.map((s, i) => (
                <div key={i}>
                  <div className="text-2xl leading-loose text-right" dir="rtl">
                    <ArabicText text={s.ar} lookup={lookup} />
                  </div>
                  {showUz && <div className="text-sm text-ink-soft font-semibold leading-snug">{s.uz}</div>}
                </div>
              ))}
            </div>
            <p className="mt-2 text-[11px] text-ink-soft font-semibold">💡 Nuqtali so'zni bosing — tarjimasi chiqadi</p>

            <div className="mt-6 text-[11px] font-extrabold tracking-[0.14em] text-ink-soft mb-2">
              ❓ SAVOLLAR {result ? `· ${result.correct}/${result.total}` : ""}
            </div>
            {a.questions.map((q, qi) => {
              const res = result?.results[qi];
              return (
                <div key={qi} className="mt-2 rounded-2xl bg-card border border-cardline p-4">
                  <p className="text-sm font-bold">{q.q_uz}</p>
                  <div className="mt-2 grid gap-2">
                    {q.options.map((opt) => {
                      const chosen = picked[qi] === opt;
                      const cls = !res
                        ? chosen
                          ? "bg-gold-soft border-gold"
                          : "bg-sand border-cardline"
                        : opt === res.answer
                          ? "bg-emerald-deep border-emerald-deep text-white"
                          : chosen
                            ? "bg-terracotta border-terracotta text-white"
                            : "bg-sand border-cardline opacity-60";
                      return (
                        <button
                          key={opt}
                          disabled={!!result}
                          onClick={() => setPicked((p) => ({ ...p, [qi]: opt }))}
                          className={`rounded-xl border px-3 py-2.5 text-sm font-bold text-left active:scale-[0.98] transition ${cls}`}
                        >
                          {opt}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}

            {!result ? (
              <button
                onClick={submit}
                disabled={!allPicked || busy}
                className="mt-5 w-full rounded-2xl bg-emerald-deep py-4 text-white font-extrabold text-lg active:scale-[0.98] transition-transform disabled:opacity-40"
              >
                {busy ? "Tekshirilmoqda…" : "Tekshirish"}
              </button>
            ) : (
              <div className="mt-5 rounded-3xl bg-gradient-to-br from-emerald-deep to-emerald-dark p-5 text-white text-center">
                <div className="text-4xl font-extrabold">
                  {result.correct}/{result.total}
                </div>
                <div className="text-sm font-semibold text-white/85 mt-1">
                  {result.xp > 0
                    ? `+${result.xp} XP`
                    : result.correct > 0
                      ? "Bu maqola uchun XP avval olingan"
                      : "Matnni qayta o'qib, yana urinib ko'ring"}
                </div>
                {result.correct === 0 && (
                  <button
                    onClick={() => {
                      setResult(null);
                      setPicked({});
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                    className="mt-4 w-full rounded-2xl bg-white text-emerald-deep py-3 font-extrabold active:scale-[0.98] transition-transform"
                  >
                    Qayta urinish
                  </button>
                )}
                <button
                  onClick={onBack}
                  className="mt-3 w-full rounded-2xl bg-white/15 py-3 font-extrabold active:scale-[0.98] transition-transform"
                >
                  Boshqa maqolalar
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
