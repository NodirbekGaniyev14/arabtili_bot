import { useEffect, useState } from "react";
import { api, type MyCertificate, type ProfileData } from "../lib/api";
import AppMenu from "./profile/AppMenu";
import { formatTargetDate, GOALS, DURATIONS } from "./onboarding/data";

const tg = () => window.Telegram?.WebApp;

function StatRow({
  icon,
  label,
  value,
  accent,
}: {
  icon: string;
  label: string;
  value: string | number;
  accent?: "red" | "green";
}) {
  return (
    <div className="flex items-center justify-between px-4 py-2.5">
      <span className="text-sm font-semibold">
        {icon} {label}
      </span>
      <span
        className={`text-sm font-extrabold ${
          accent === "red"
            ? "text-terracotta"
            : accent === "green"
              ? "text-emerald-deep"
              : ""
        }`}
      >
        {value}
      </span>
    </div>
  );
}

function StatCard({
  value,
  label,
  icon,
}: {
  value: string | number;
  label: string;
  icon: string;
}) {
  return (
    <div className="rounded-2xl bg-card border border-cardline p-3.5 text-center">
      <div className="text-2xl">{icon}</div>
      <div className="mt-1 text-xl font-extrabold">{value}</div>
      <div className="text-xs text-ink-soft font-semibold">{label}</div>
    </div>
  );
}

const fmtSum = (n: number) => n.toLocaleString("ru-RU").replace(/,/g, " ");

/** Taklif dasturi (K18.1): shaxsiy havola, ulashish, statistika */
function ReferralCard({ r }: { r: NonNullable<ProfileData["referral"]> }) {
  const [copied, setCopied] = useState(false);
  const share = () => {
    // Telegram ichida — ulashish oynasi; tashqarida — yangi tab
    const t = tg() as unknown as { openTelegramLink?: (u: string) => void } | undefined;
    if (t?.openTelegramLink) t.openTelegramLink(r.share_url);
    else window.open(r.share_url, "_blank");
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(r.link);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* eski brauzer */
    }
  };
  return (
    <section className="rounded-3xl bg-gradient-to-br from-gold-soft to-card border border-gold/40 p-4">
      <div className="flex items-start gap-3">
        <div className="text-2xl">👥</div>
        <div className="min-w-0 flex-1">
          <div className="text-[14px] font-extrabold leading-tight">
            Do'st taklif qiling — ikkalangizga {r.days_per_friend} kun VIP
          </div>
          <div className="text-[11px] text-ink-soft font-semibold mt-0.5">
            Do'stingiz havola bilan kirib birinchi darsni tugatsa, ikkalangizga ham AI ustoz ochiladi.
          </div>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-2 text-[11px] font-extrabold">
        <span className="rounded-full bg-card border border-cardline px-2.5 py-1">
          Taklif: {r.invited}
        </span>
        <span className="rounded-full bg-card border border-cardline px-2.5 py-1">
          Mukofot: {r.rewarded}/{r.max_rewards}
        </span>
        <span className="rounded-full bg-emerald-deep text-white px-2.5 py-1">
          +{r.days_earned} kun VIP
        </span>
      </div>
      <div className="mt-3 flex gap-2">
        <button
          onClick={share}
          className="flex-1 rounded-xl bg-emerald-deep py-2.5 text-sm font-extrabold text-white active:scale-95 transition-transform"
        >
          👥 Ulashish
        </button>
        <button
          onClick={copy}
          className="rounded-xl bg-card border border-cardline px-4 py-2.5 text-sm font-extrabold active:scale-95 transition-transform"
        >
          {copied ? "✓ Nusxalandi" : "🔗 Nusxa"}
        </button>
      </div>
    </section>
  );
}

export default function Profile({
  onOpenPlacement,
  onOpenPaywall,
  vip = false,
  vipDaysLeft = 0,
  vipPrice,
  onProfileChange,
  onOpenSpeaking,
  onOpenStats,
  onReplayTour,
}: {
  onOpenPlacement?: () => void;
  /** VIP tarif sahifasi (AI ustoz) */
  onOpenPaywall?: () => void;
  vip?: boolean;
  vipDaysLeft?: number;
  vipPrice?: { month: number; per_day: number };
  /** Ism o'zgargach bosh sahifadagi salomlashuv ham yangilansin */
  onProfileChange?: () => void;
  /** Speaking daftari: xatolar / natijalar (K17.5) */
  onOpenSpeaking?: (tab: "mistakes" | "results") => void;
  /** K31 Statistika + VIP shaxsiy tahlil */
  onOpenStats?: () => void;
  /** Bosh sahifa yo'riqnomasini qayta ko'rsatish */
  onReplayTour?: () => void;
} = {}) {
  const [data, setData] = useState<ProfileData | null>(null);
  const [error, setError] = useState(false);
  const [savingGoal, setSavingGoal] = useState(false);
  const [resetting, setResetting] = useState(false);

  // Ism tahriri
  const [editName, setEditName] = useState<string | null>(null);
  const [nameErr, setNameErr] = useState("");
  const [savingName, setSavingName] = useState(false);

  const saveName = async () => {
    if (editName === null || savingName) return;
    setSavingName(true);
    setNameErr("");
    try {
      const res = await api.updateName(editName);
      setData((d) => (d ? { ...d, name: res.name } : d));
      setEditName(null);
      onProfileChange?.();
      tg()?.HapticFeedback?.notificationOccurred?.("success");
    } catch (e) {
      const d = (e as { detail?: string }).detail;
      setNameErr(d || "Saqlanmadi, qayta urinib ko'ring");
    } finally {
      setSavingName(false);
    }
  };

  const resetPlan = async () => {
    const doReset = async () => {
      setResetting(true);
      try {
        await api.resetPlan();
        window.location.reload(); // onboarding qayta ochiladi
      } catch {
        setResetting(false);
      }
    };
    const t = tg() as unknown as {
      showConfirm?: (msg: string, cb: (ok: boolean) => void) => void;
    };
    const msg =
      "Rejani tozalab, onboardingdan qayta o'tasiz. XP, streak va o'rganilgan so'zlar saqlanadi. Davom etasizmi?";
    if (t?.showConfirm) t.showConfirm(msg, (ok) => ok && doReset());
    else if (window.confirm(msg)) doReset();
  };

  const [certs, setCerts] = useState<MyCertificate[]>([]);

  useEffect(() => {
    api.getProfile().then(setData).catch(() => setError(true));
    api
      .getMyCertificates()
      .then((r) => setCerts(r.certificates))
      .catch(() => {});
  }, []);

  const photo = tg()?.initDataUnsafe.user?.photo_url;

  const changeGoal = async (minutes: number) => {
    if (!data || savingGoal || minutes === data.daily_minutes) return;
    setSavingGoal(true);
    tg()?.HapticFeedback?.impactOccurred("light");
    try {
      const res = await api.updateGoal(minutes);
      setData({
        ...data,
        daily_minutes: res.daily_minutes,
        daily_xp_goal: res.daily_xp_goal,
      });
    } catch {
      /* jimgina */
    } finally {
      setSavingGoal(false);
    }
  };

  if (error) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center text-ink-soft font-semibold px-8 text-center">
        Profilni yuklashda xatolik.
      </div>
    );
  }

  if (!data) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <div className="w-10 h-10 rounded-xl bg-emerald-deep animate-pulse" />
      </div>
    );
  }

  const ach = data.achievements;

  return (
    <div className="px-4 pt-4 pb-6 space-y-5">
      {/* Avatar + ism + daraja muhri */}
      <section className="flex flex-col items-center text-center gap-2">
        <div className="relative">
          {photo ? (
            <img
              src={photo}
              alt=""
              className="w-24 h-24 rounded-full object-cover border-4 border-card shadow-md"
            />
          ) : (
            <div className="w-24 h-24 rounded-full bg-emerald-deep flex items-center justify-center text-4xl font-extrabold text-white border-4 border-card shadow-md">
              {(data.name || "?").charAt(0).toUpperCase()}
            </div>
          )}
          <div className="absolute -bottom-1 -right-1 w-10 h-10 rounded-xl -rotate-6 bg-gradient-to-br from-emerald-deep to-emerald-dark flex items-center justify-center text-white font-extrabold text-sm shadow border-2 border-sand">
            {data.level}
          </div>
        </div>
        {editName === null ? (
          <button
            onClick={() => {
              setEditName(data.name || "");
              setNameErr("");
            }}
            className="mt-2 flex items-center gap-1.5 active:opacity-60"
          >
            <h1 className="text-2xl font-extrabold">
              {data.name || "Foydalanuvchi"}
            </h1>
            <span className="text-base text-ink-soft leading-none">✏️</span>
          </button>
        ) : (
          <div className="mt-2 w-full max-w-xs">
            <input
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && saveName()}
              maxLength={40}
              autoFocus
              placeholder="Ism Familiya"
              className="w-full rounded-2xl border-2 border-emerald-deep/50 bg-card px-4 py-3 text-center text-lg font-extrabold outline-none focus:border-emerald-deep"
            />
            {nameErr && (
              <p className="mt-1.5 text-xs font-bold text-terracotta">{nameErr}</p>
            )}
            <div className="mt-2 grid grid-cols-2 gap-2">
              <button
                onClick={() => {
                  setEditName(null);
                  setNameErr("");
                }}
                className="rounded-xl bg-card border border-cardline py-2.5 text-sm font-extrabold active:scale-95 transition-transform"
              >
                Bekor
              </button>
              <button
                onClick={saveName}
                disabled={savingName || !editName.trim()}
                className="rounded-xl bg-emerald-deep py-2.5 text-sm font-extrabold text-white disabled:opacity-40 active:scale-95 transition-transform"
              >
                {savingName ? "..." : "Saqlash"}
              </button>
            </div>
            <p className="mt-1.5 text-[11px] text-ink-soft font-semibold">
              Reyting va yangi sertifikatlarda shu ism ko'rinadi
            </p>
          </div>
        )}
        {data.target_level && (
          <p className="text-sm text-ink-soft font-semibold">
            Maqsad: {formatTargetDate(data.target_date)} gacha {data.target_level}
          </p>
        )}
      </section>

      {/* VIP tarif */}
      <button
        onClick={onOpenPaywall}
        className={`w-full flex items-center gap-3 rounded-2xl p-3.5 text-left active:scale-[0.98] transition-transform ${
          vip
            ? "bg-gold-soft border border-gold/40"
            : "bg-gradient-to-br from-emerald-deep to-emerald-dark text-white shadow-md"
        }`}
      >
        <div className="text-2xl">👑</div>
        <div className="min-w-0 flex-1">
          <div className="text-[14px] font-extrabold leading-tight">
            {vip ? `VIP faol · ${vipDaysLeft} kun qoldi` : "VIP tarif — AI ustoz"}
          </div>
          <div className={`text-[11px] font-semibold ${vip ? "text-ink-soft" : "text-white/80"}`}>
            {vip
              ? "Suhbat, speaking, mock imtihonlar ochiq · uzaytirish"
              : vipPrice
                ? `Oyiga ${fmtSum(vipPrice.month)} so'm · ${fmtSum(vipPrice.per_day)} so'm/kun · chek orqali`
                : "Oylik obuna · chek orqali"}
          </div>
        </div>
        <span className="font-extrabold text-xl">›</span>
      </button>

      {/* K31 Statistika */}
      {onOpenStats && (
        <button
        onClick={onOpenStats}
        className="w-full flex items-center gap-3 rounded-2xl bg-card border border-cardline p-3.5 text-left active:scale-[0.98] transition-transform"
      >
        <span className="w-10 h-10 shrink-0 rounded-xl bg-emerald-deep/10 flex items-center justify-center text-lg">📊</span>
        <span className="min-w-0 flex-1">
          <span className="block text-[14px] font-extrabold leading-tight">Statistika va shaxsiy tahlil</span>
          <span className="block text-[11px] font-semibold text-ink-soft">O'qish, tinglash, yozish, gapirish — qayerda o'sish bor</span>
        </span>
        <span dir="rtl" className="shrink-0 font-arabic text-[15px] leading-none text-gold">إِحْصَائِيَّات</span>
        <span className="shrink-0 font-extrabold text-xl text-ink-soft">›</span>
      </button>
      )}

      {/* Taklif dasturi — ikkalangizga VIP */}
      {data.referral && <ReferralCard r={data.referral} />}

      {/* Speaking daftari */}
      {onOpenSpeaking && (
        <section className="grid grid-cols-2 gap-2.5">
          <button
            onClick={() => onOpenSpeaking("mistakes")}
            className="rounded-2xl bg-card border border-cardline p-3.5 text-left active:scale-[0.98] transition-transform"
          >
            <div className="text-2xl">📒</div>
            <div className="text-[13px] font-extrabold leading-tight mt-1">Xatolar daftari</div>
            <div className="text-[11px] text-ink-soft font-semibold">
              {data.speaking?.mistakes
                ? `${data.speaking.mistakes} ta jumla · mashq qiling`
                : "ustoz tuzatgan jumlalar"}
            </div>
          </button>
          <button
            onClick={() => onOpenSpeaking("results")}
            className="rounded-2xl bg-card border border-cardline p-3.5 text-left active:scale-[0.98] transition-transform"
          >
            <div className="text-2xl">🎯</div>
            <div className="text-[13px] font-extrabold leading-tight mt-1">Speaking natijalari</div>
            <div className="text-[11px] text-ink-soft font-semibold">
              {data.speaking?.mock_attempts || data.speaking?.drill_attempts
                ? [
                    data.speaking.mock_attempts ? `mock ${data.speaking.mock_best}%` : "",
                    data.speaking.drill_attempts ? `talaffuz ${data.speaking.drill_best}%` : "",
                  ]
                    .filter(Boolean)
                    .join(" · ")
                : "mock va talaffuz tarixi"}
            </div>
          </button>
        </section>
      )}

      {/* Statistika */}
      <section className="grid grid-cols-2 gap-3">
        <StatCard icon="💎" value={data.total_xp} label="jami XP" />
        <StatCard icon="🔥" value={`${data.longest_streak} kun`} label="eng uzun streak" />
        <StatCard icon="📖" value={data.stats.words} label="so'z o'rganildi" />
        <StatCard icon="📚" value={data.stats.lessons} label="dars tugatildi" />
      </section>

      {/* Yutuqlar */}
      <section>
        <div className="flex items-center justify-between mb-2.5">
          <div className="text-[11px] font-extrabold tracking-[0.14em] text-ink-soft">
            YUTUQLAR
          </div>
          <div className="text-xs font-extrabold text-emerald-deep">
            {ach.earned_count}/{ach.total}
          </div>
        </div>
        <div className="grid grid-cols-4 gap-2.5">
          {ach.badges.map((b) => (
            <div
              key={b.id}
              className={`aspect-square rounded-2xl flex flex-col items-center justify-center gap-0.5 p-1 text-center transition-all ${
                b.earned
                  ? "bg-gold-soft border border-gold/40"
                  : "bg-card border border-cardline opacity-40 grayscale"
              }`}
              title={`${b.title} — ${b.desc}`}
            >
              <span className="text-2xl leading-none">
                {b.earned ? b.icon : "🔒"}
              </span>
              <span className="text-[8px] font-bold leading-tight line-clamp-2">
                {b.title}
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* Sertifikatlar */}
      {certs.length > 0 && (
        <section>
          <div className="text-[11px] font-extrabold tracking-[0.14em] text-ink-soft mb-2.5">
            SERTIFIKATLARIM
          </div>
          <div className="flex gap-3 overflow-x-auto pb-1 -mx-4 px-4">
            {certs.map((c) => {
              // "week"/"weekly" — haftalik, "month" — oylik, aks holda daraja kursi
              const isRank = ["week", "weekly", "month"].includes(c.kind);
              const monthly = c.kind === "month";
              const rank = isRank ? c.level.replace(/[WM]/, "") : "";
              const medal =
                rank === "1" ? "🥇" : rank === "2" ? "🥈" : rank === "3" ? "🥉" : "🎗";
              const periodWord = monthly ? "Oylik" : "Haftalik";
              return (
                <a
                  key={c.cert_id}
                  href={c.png_url}
                  target="_blank"
                  rel="noreferrer"
                  className="shrink-0 w-40 rounded-2xl bg-card border border-gold/40 p-3 text-center active:scale-[0.98] transition-transform"
                >
                  <div className="text-3xl">{isRank ? medal : "🎓"}</div>
                  <div className="mt-1 text-sm font-extrabold leading-tight">
                    {isRank ? `${periodWord} ${rank}-o'rin` : `${c.level} kursi`}
                  </div>
                  <div className="text-[11px] text-ink-soft font-semibold">
                    {isRank ? `${c.score} XP` : `${c.score}/100`} · {c.issued_at}
                  </div>
                </a>
              );
            })}
          </div>
        </section>
      )}

      {/* STATISTIKA (Hanyu uslubi) */}
      <section>
        <div className="text-[11px] font-extrabold tracking-[0.14em] text-ink-soft mb-2.5">
          STATISTIKA
        </div>
        <div className="rounded-2xl bg-card border border-cardline divide-y divide-cardline">
          <StatRow icon="✅" label="Imtihondan o'tildi" value={`${data.exams_passed} marta`} />
          <StatRow icon="🎯" label="Eng yaxshi imtihon" value={`${data.best_exam}/100`} />
          <StatRow icon="🃏" label="Takror kartalari" value={`${data.cards_total} ta`} />
          <StatRow icon="📊" label="Umumiy aniqlik" value={`${data.stats.accuracy}%`} accent="green" />
          <StatRow
            icon="❗"
            label="Joriy xatolar"
            value={`${data.mistakes_now} ta`}
            accent={data.mistakes_now > 0 ? "red" : undefined}
          />
        </div>
      </section>

      {/* REJAM */}
      <section>
        <div className="text-[11px] font-extrabold tracking-[0.14em] text-ink-soft mb-2.5">
          REJAM
        </div>
        <div className="rounded-2xl bg-card border border-cardline divide-y divide-cardline">
          <StatRow icon="📍" label="Hozirgi daraja" value={data.level} />
          <StatRow icon="🏔" label="Maqsad" value={data.target_level || "—"} />
          <StatRow
            icon="📅"
            label="Muddat"
            value={data.target_date ? `${formatTargetDate(data.target_date)} gacha` : "—"}
          />
          <StatRow
            icon="💬"
            label="Sabab"
            value={GOALS.find((g) => g.id === data.goal)?.label || DURATIONS.find((d) => d.id === data.goal)?.label || data.goal || "—"}
          />
        </div>
      </section>

      {/* K26: Ilovam — fikr, yordam, sozlamalar (mavzu, bildirishnomalar, ovoz, maqsad, reja) */}
      <AppMenu
        dailyMinutes={data.daily_minutes}
        savingGoal={savingGoal}
        onGoal={changeGoal}
        onOpenPlacement={onOpenPlacement}
        onResetPlan={resetPlan}
        resetting={resetting}
        memberSince={data.member_since}
        onReplayTour={onReplayTour}
      />
    </div>
  );
}
