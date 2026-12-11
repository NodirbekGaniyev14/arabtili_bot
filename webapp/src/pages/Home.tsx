import { useEffect, useState } from "react";
import Header from "../components/Header";
import TodayPlan from "../components/TodayPlan";
import WeekChart from "../components/WeekChart";
import ShareCard from "../components/ShareCard";
import {
  api,
  type ChallengeInfo,
  type ExamInfo,
  type Stats,
  type VocabStats,
} from "../lib/api";

interface HomeProps {
  name: string;
  xpGoal: number;
  stats: Stats;
  onStartLesson: (lessonId: string) => void;
  onGoReview: () => void;
  onOpenRootLab: () => void;
  onOpenExam: () => void;
  onOpenChallenge: () => void;
  onOpenWeak: () => void;
  onOpenRolePlay: () => void;
  onOpenTutor: (topicId?: string) => void;
  /** K20.4 yangi foydalanuvchi: tanishuv suhbati kartasi */
  introPending?: boolean;
  introTopic?: string;
  /** VIP tarif faolmi — AI ustoz kartasidagi yorliq */
  vip: boolean;
  /** Kunlik speaking savoli (bepul): holat va ochish */
  daily?: { done: boolean; streak: number };
  onOpenDaily?: () => void;
  /** K19.2 yozuv mashqi: 2 kunlik matn holati va ochish */
  writing?: { title: string; kind: string; done: boolean; score: number };
  onOpenWriting?: () => void;
  /** K21.6 harf chizish mashqi (A0) */
  onOpenTrace?: () => void;
  /** K25 Oktagon — 1v1 lug'at jangi */
  onOpenBattle?: () => void;
  onOpenReference: () => void;
  onOpenArticles: () => void;
  onOpenYear: () => void;
  onOpenVocab: () => void;
  /** K22.4 «Yangi so'zlarim» sahifasi */
  onOpenWords?: () => void;
  /** K22.5 talaffuz mashqi (AI ustoz → drill bo'limi) */
  onOpenDrill?: () => void;
  onGoLessons: () => void;
  /** K31 Statistika + VIP shaxsiy tahlil */
  onOpenStats?: () => void;
}

function greeting(): string {
  const h = new Date().getHours();
  if (h >= 5 && h < 11) return "Xayrli tong";
  if (h >= 11 && h < 17) return "Xayrli kun";
  if (h >= 17 && h < 22) return "Xayrli kech";
  return "Xayrli tun";
}

export default function Home({
  name,
  xpGoal,
  stats,
  onStartLesson,
  onGoReview,
  onOpenRootLab,
  onOpenExam,
  onOpenWeak,
  onOpenChallenge,
  onOpenRolePlay,
  onOpenTutor,
  introPending,
  introTopic,
  vip,
  daily,
  onOpenDaily,
  writing,
  onOpenWriting,
  onOpenTrace,
  onOpenBattle,
  onOpenReference,
  onOpenArticles,
  onOpenYear,
  onOpenVocab,
  onOpenWords,
  onOpenDrill,
  onGoLessons,
  onOpenStats,
}: HomeProps) {
  const next = stats.next_lesson;

  // Imtihon kartasi darajani va qulf holatini ko'rsatadi
  const [exam, setExam] = useState<ExamInfo | null>(null);
  const [showShare, setShowShare] = useState(false);
  const [chal, setChal] = useState<ChallengeInfo | null>(null);
  const [vocab, setVocab] = useState<VocabStats | null>(null);
  useEffect(() => {
    api.getExamInfo().then(setExam).catch(() => {});
    api.getChallengeInfo().then(setChal).catch(() => {});
    api.getVocabStats().then(setVocab).catch(() => {});
  }, [stats.lessons, stats.words]);

  const chalDesc = !chal
    ? "har dushanba"
    : !chal.available
      ? "avval dars tugating"
      : chal.passed
        ? `✅ ${chal.best_score}%`
        : chal.attempted
          ? `↻ ${chal.best_score}% · qayta`
          : `${chal.questions} savol · +${chal.xp_reward} XP`;

  // Ochiq imtihonlar soni — past darajalar ham hisobga olinadi
  const openExams =
    exam?.levels?.filter((l) => l.available && l.unlocked).length ?? 0;
  const examDesc = !exam
    ? "4 bo'lim · vaqtli"
    : exam.unlocked && exam.available
      ? `${exam.level} · 4 bo'lim`
      : openExams > 0
        ? `${openExams} daraja ochiq`
        : !exam.available
          ? "tez orada"
          : `🔒 ${exam.lessons_done}/${exam.lessons_needed} dars`;

  return (
    <div className="px-4 pt-4 space-y-4">
      <Header streak={stats.streak} freezes={stats.streak_freezes} />

      <h1 className="text-[26px] font-extrabold leading-tight pt-1">
        {greeting()}
        {name ? `, ${name}` : ""}!
      </h1>

      {/* Yangi foydalanuvchi: Jamal bilan 1 daqiqalik tanishuv (K20.4) */}
      {introPending && (
        <button
          data-tour="intro"
          onClick={() => onOpenTutor(introTopic ?? "tanishish")}
          className="w-full flex items-center gap-3 rounded-3xl bg-gradient-to-r from-gold to-terracotta p-4 text-left text-white shadow-lg active:scale-[0.98] transition-transform"
        >
          <div className="w-12 h-12 shrink-0 rounded-2xl bg-white/20 flex items-center justify-center text-2xl">🐪</div>
          <div className="min-w-0 flex-1">
            <div className="text-[15px] font-extrabold leading-tight">Jamal bilan tanishing — 1 daqiqa</div>
            <div className="text-[11px] text-white/85 font-semibold">
              AI ustoz arabcha salomlashadi, ismingizni so'raydi. Bepul, xato qilsangiz ham yumshoq tuzatadi.
            </div>
          </div>
          <span className="shrink-0 rounded-xl bg-white px-3 py-2 text-[12px] font-extrabold text-terracotta">Boshlash ›</span>
        </button>
      )}

      {/* K43 🎁 «Mening 2026 yilim» — dekabr o'rtasidan yanvar oxirigacha (server ham shu oynani biladi) */}
      {yearOpen() && (
        <button
          onClick={onOpenYear}
          className="w-full flex items-center gap-3 rounded-3xl bg-gradient-to-r from-emerald-dark via-emerald-deep to-gold p-4 text-left text-white shadow-lg active:scale-[0.98] transition-transform"
        >
          <div className="w-12 h-12 shrink-0 rounded-2xl bg-white/20 flex items-center justify-center text-2xl">🎁</div>
          <div className="min-w-0 flex-1">
            <div className="text-[15px] font-extrabold leading-tight">Sizning 2026 yilingiz tayyor!</div>
            <div className="text-[11px] text-white/85 font-semibold">Necha kun o'qidingiz, qancha so'z, eng qaysar so'z…</div>
          </div>
          <span className="shrink-0 rounded-xl bg-white px-3 py-2 text-[12px] font-extrabold text-emerald-deep">Ko'rish ›</span>
        </button>
      )}

      {/* Bugun: XP halqasi + vazifalar ro'yxati (K19.1); kirish eslatmasi shu yerda */}
      <TodayPlan
        stats={stats}
        xpGoal={xpGoal}
        dailyDone={!!daily?.done}
        writing={writing}
        actions={{
          onStartLesson: () => (next ? onStartLesson(next.id) : onGoLessons()),
          onGoReview,
          onOpenDaily,
          onOpenVocab,
          onOpenWriting,
          onOpenWords,
        }}
      />

      {/* So'nggi 7 kun */}
      {stats.week && <WeekChart week={stats.week} xpGoal={xpGoal} onShare={() => setShowShare(true)} />}
      {showShare && <ShareCard onClose={() => setShowShare(false)} />}
      {onOpenStats && (
        <button
        onClick={onOpenStats}
        className="w-full flex items-center gap-3 rounded-2xl bg-card border border-cardline p-3.5 text-left active:scale-[0.98] transition-transform"
      >
        <span className="w-10 h-10 shrink-0 rounded-xl bg-emerald-deep/10 flex items-center justify-center text-lg">📊</span>
        <span className="min-w-0 flex-1">
          <span className="block text-[14px] font-extrabold leading-tight">Statistika va shaxsiy tahlil</span>
          <span className="block text-[11px] font-semibold text-ink-soft">Daraja, 4 ko'nikma, xatolaringiz va prognoz</span>
        </span>
        <span dir="rtl" className="shrink-0 font-arabic text-[15px] leading-none text-gold">إِحْصَائِيَّات</span>
        <span className="shrink-0 font-extrabold text-xl text-ink-soft">›</span>
      </button>
      )}

      {/* Kunlik speaking savoli — bepul, 1 daqiqa */}
      {onOpenDaily && (
        <button
          onClick={onOpenDaily}
          className={`w-full flex items-center gap-3 rounded-2xl px-4 py-3 text-left active:scale-[0.98] transition-transform ${
            daily?.done
              ? "bg-card border border-cardline"
              : "bg-gradient-to-r from-emerald-deep to-emerald-dark text-white shadow-md"
          }`}
        >
          <div className="text-2xl">🎙</div>
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-extrabold leading-tight">
              {daily?.done ? "Kunlik savol bajarildi ✓" : "Kunlik speaking savoli"}
            </div>
            <div className={`text-[11px] font-semibold ${daily?.done ? "text-ink-soft" : "text-white/80"}`}>
              {daily?.done
                ? "Ertaga yangi savol — streak'ni saqlang"
                : "1 savol · ovozli javob · +5–12 XP · bepul"}
            </div>
          </div>
          <span
            className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-extrabold ${
              daily?.done ? "bg-gold-soft text-ink" : "bg-white/15 text-white"
            }`}
          >
            🔥 {daily?.streak ?? 0}
          </span>
        </button>
      )}

      {/* Statistika */}
      <section className="grid grid-cols-3 gap-3">
        {[
          { value: String(stats.words), label: "so'z" },
          { value: String(stats.lessons), label: "dars" },
          { value: `${stats.accuracy}%`, label: "aniqlik" },
        ].map((s) => (
          <div
            key={s.label}
            className="rounded-2xl bg-card border border-cardline py-3 text-center"
          >
            <div className="text-xl font-extrabold">{s.value}</div>
            <div className="text-xs text-ink-soft font-semibold">{s.label}</div>
          </div>
        ))}
      </section>

      {/* Takrorlash vaqti */}
      {stats.due_count > 0 && (
        <button
          onClick={onGoReview}
          className="w-full flex items-center justify-between rounded-2xl bg-gold-soft border border-gold/30 px-4 py-3.5 active:scale-[0.98] transition-transform"
        >
          <span className="font-bold text-[15px]">
            🔁 Takrorlash vaqti: {stats.due_count} ta karta
          </span>
          <span className="text-emerald-dark font-extrabold text-xl leading-none">
            ›
          </span>
        </button>
      )}

      {/* Keyingi dars */}
      {next ? (
        <section data-tour="next" className="pulse-ring relative overflow-hidden rounded-3xl bg-gradient-to-br from-emerald-deep to-emerald-dark p-5 text-white shadow-lg">
          <span
            className="absolute -right-3 -bottom-8 font-arabic text-[110px] leading-none text-white/15 select-none pointer-events-none"
            aria-hidden
          >
            {next.module_ar || "سَلام"}
          </span>
          <div className="text-[11px] font-extrabold tracking-[0.14em] text-gold-soft">
            KEYINGI DARS · {next.pos}/{next.count} · {next.module_title.toUpperCase()}
          </div>
          <div className="mt-1 font-arabic text-[32px] leading-tight">
            {next.title}
          </div>
          <button
            onClick={() => onStartLesson(next.id)}
            className="mt-4 rounded-xl bg-white px-5 py-2.5 text-sm font-extrabold text-emerald-deep active:scale-95 transition-transform"
          >
            Boshlash ›
          </button>
        </section>
      ) : (
        <section data-tour="next" className="rounded-3xl bg-gradient-to-br from-gold to-terracotta p-5 text-white shadow-lg text-center">
          <div className="text-3xl mb-1">🏆</div>
          <div className="font-extrabold text-lg">
            Barcha darslar tugatildi!
          </div>
          <div className="text-sm text-white/80 font-semibold">
            Yangi modullar tez orada qo'shiladi.
          </div>
        </section>
      )}

      {/* Lug'at — alohida bo'lim, pastki menyuda ham bor */}
      <VocabBanner vocab={vocab} onOpen={onOpenVocab} />

      {/* K25 Oktagon — 1v1 lug'at jangi */}
      {onOpenBattle && (
        <button
          data-tour="battle"
          onClick={onOpenBattle}
          className="w-full text-left rounded-3xl p-4 text-white shadow-lg active:scale-[0.98] transition-transform relative overflow-hidden"
          style={{ backgroundImage: "linear-gradient(135deg, #0e6b4e, #083f2f)" }}
        >
          <span className="absolute -right-1 -bottom-5 text-[80px] leading-none opacity-20 select-none pointer-events-none" aria-hidden>
            ⚔️
          </span>
          <div className="relative">
            <div className="text-[11px] font-extrabold tracking-[0.14em] text-[#f3e8c8]">YANGI · OKTAGON</div>
            <div className="mt-0.5 text-[19px] font-extrabold leading-tight">1v1 lug'at jangi</div>
            <div className="text-[12px] font-semibold text-white/80">
              10 savol × 10 soniya · liga va ball
            </div>
          </div>
        </button>
      )}

      {/* Rejimlar */}
      <section>
        <div className="text-[11px] font-extrabold tracking-[0.14em] text-ink-soft mb-2">
          REJIMLAR
        </div>

        {/* O'zak laboratoriyasi — flagman funksiya */}
        <button
          onClick={onOpenRootLab}
          className="w-full flex items-center gap-3 rounded-2xl bg-gradient-to-br from-emerald-deep to-emerald-dark p-3.5 mb-3 text-left text-white active:scale-[0.98] transition-transform shadow-md"
        >
          <div className="w-12 h-12 shrink-0 rounded-xl bg-white/15 flex items-center justify-center text-2xl">
            🔬
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-extrabold leading-tight">
              O'zak laboratoriyasi
            </div>
            <div className="text-[11px] text-gold-soft font-semibold">
              1 o'zak → o'nlab so'z. Ko'pini bilasiz!
            </div>
          </div>
          <span className="font-arabic text-2xl text-white/40">جذر</span>
        </button>

        {/* AI ustoz — darajaga mos jonli suhbat (speaking) */}
        <button
          data-tour="tutor"
          onClick={() => onOpenTutor()}
          className="w-full flex items-center gap-3 rounded-2xl bg-card border-2 border-emerald-deep/30 p-3.5 mb-3 text-left active:scale-[0.98] transition-transform shadow-sm"
        >
          <div className="w-12 h-12 shrink-0 rounded-xl bg-emerald-deep flex items-center justify-center text-2xl">
            🤖
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-extrabold leading-tight flex items-center gap-1.5">
              AI ustoz
              <span
                className={`rounded-full px-1.5 py-0.5 text-[9px] font-extrabold ${
                  vip ? "bg-gold-soft text-ink" : "bg-emerald-deep text-white"
                }`}
              >
                {vip ? "👑 VIP" : "VIP · 3 bepul"}
              </span>
            </div>
            <div className="text-[11px] text-ink-soft font-semibold">
              Suhbat, speaking, mock imtihon — darajangizda tuzatadi
            </div>
          </div>
          <span className="font-arabic text-2xl text-emerald-dark/40">تكلّم</span>
        </button>

        <div data-tour="modes" className="grid grid-cols-2 gap-3">
          <ModeCard
            ar="امتحان"
            label="Imtihon"
            desc={examDesc}
            onClick={onOpenExam}
          />
          <ModeCard
            ar="تحدّي"
            label="Haftalik chellenj"
            desc={chalDesc}
            onClick={onOpenChallenge}
          />
          <ModeCard
            ar="ضعيف"
            label="Zaif so'zlar"
            desc="maxsus test"
            onClick={onOpenWeak}
          />
          <ModeCard
            ar="درس"
            label="Darslar"
            desc={
              stats.next_lesson
                ? `${stats.next_lesson.pos}/${stats.next_lesson.count}`
                : "yo'l xaritasi"
            }
            onClick={onGoLessons}
          />
          <ModeCard
            ar="كرر"
            label="Takror"
            desc={stats.due_count > 0 ? `${stats.due_count} ta karta` : "SRS"}
            onClick={onGoReview}
          />
          <ModeCard
            ar="حوار"
            label="Suhbat"
            desc="🇸🇦 rol o'yini"
            onClick={onOpenRolePlay}
          />
          <ModeCard
            ar="قواعد"
            label="Ma'lumotnoma"
            desc="grammatika + lug'at"
            onClick={onOpenReference}
          />
          <ModeCard
            ar="مقالات"
            label="📰 Maqolalar"
            desc="rasmli qisqa matnlar"
            onClick={onOpenArticles}
          />
          {onOpenWriting && (
            <ModeCard
              ar="خطّ"
              label="✍️ Yozuv mashqi"
              desc={writing ? (writing.done ? `✅ ${writing.score}% · ${writing.title}` : writing.title) : "2 kunda bir matn"}
              onClick={onOpenWriting}
            />
          )}
          {onOpenTrace && (
            <ModeCard
              ar="حروف"
              label="✍️ Harf chizish"
              desc="A0 · barmoq bilan 28 harf"
              onClick={onOpenTrace}
            />
          )}
          {onOpenDrill && (
            <ModeCard
              ar="نطق"
              label="🎤 Talaffuz mashqi"
              desc="qiyin tovushlar · mavzu jumlalari · bepul"
              onClick={onOpenDrill}
            />
          )}
        </div>
      </section>
    </div>
  );
}

/** Lug'at bo'limining bosh sahifadagi katta kartasi.
 *
 *  Stat kelmasa ham karta ko'rinadi — bo'lim bosh sahifada doim
 *  bilinib tursin, faqat raqamlar keyinroq to'lsin. */
function VocabBanner({
  vocab,
  onOpen,
}: {
  vocab: VocabStats | null;
  onOpen: () => void;
}) {
  const learned = vocab?.learned ?? 0;
  const total = vocab?.total ?? 0;
  const pct = total ? Math.min(100, Math.round((learned / total) * 100)) : 0;

  return (
    <button
      data-tour="vocab"
      onClick={onOpen}
      className="w-full text-left rounded-3xl bg-gradient-to-br from-terracotta to-gold p-4 text-white shadow-lg active:scale-[0.98] transition-transform relative overflow-hidden"
    >
      <span
        className="absolute -right-2 -bottom-6 font-arabic text-[86px] leading-none text-white/15 select-none pointer-events-none"
        aria-hidden
      >
        مفردات
      </span>

      <div className="relative">
        <div className="text-[11px] font-extrabold tracking-[0.14em] text-white/70">
          LUG'AT BO'LIMI
        </div>
        <div className="mt-0.5 text-[19px] font-extrabold leading-tight">
          Mavzular bo'yicha 6000 so'z
        </div>
        <div className="text-[12px] font-semibold text-white/80">
          5 talik fleshkarta · eshitib yodlash · 10 savollik test · XP
        </div>

        <div className="mt-3 h-2 rounded-full bg-white/25 overflow-hidden">
          <div
            className="h-full bg-white rounded-full transition-[width]"
            style={{ width: `${pct}%` }}
          />
        </div>
        <div className="mt-1.5 flex items-center justify-between">
          <span className="text-[12px] font-bold text-white/90">
            {total
              ? `${learned} / ${total} so'z o'rganildi`
              : "Lug'at yuklanmoqda..."}
          </span>
          <span className="text-[13px] font-extrabold">Ochish ›</span>
        </div>

        {vocab && (
          <div className="mt-2.5 flex gap-1.5 overflow-x-auto pb-0.5">
            {vocab.levels.map((lv) => (
              <span
                key={lv.level}
                className="shrink-0 rounded-full bg-white/20 px-2.5 py-1 text-[10px] font-extrabold"
              >
                {lv.level} {lv.total}
              </span>
            ))}
          </div>
        )}
      </div>
    </button>
  );
}

function ModeCard({
  ar,
  label,
  desc,
  onClick,
  disabled,
}: {
  ar: string;
  label: string;
  desc: string;
  onClick?: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`flex items-center gap-3 rounded-2xl bg-card border border-cardline p-3 text-left transition-transform ${
        disabled ? "opacity-60" : "active:scale-95"
      }`}
    >
      <div className="w-11 h-11 shrink-0 rounded-xl bg-gold-soft flex items-center justify-center">
        <span className="font-arabic text-lg text-emerald-dark leading-none pt-0.5">
          {ar}
        </span>
      </div>
      <div className="min-w-0">
        <div className="text-[13px] font-extrabold leading-tight">{label}</div>
        <div className="text-[11px] text-ink-soft font-semibold truncate">
          {desc}
        </div>
      </div>
    </button>
  );
}

/** K43: yil yakuni banneri oynasi (Toshkent sanasi; services/year_review.py OPEN_FROM/OPEN_UNTIL bilan bir xil) */
function yearOpen(now = new Date()): boolean {
  const t = new Date(now.getTime() + 5 * 3600_000).toISOString().slice(0, 10);
  return t >= "2026-12-11" && t <= "2027-01-31";
}
