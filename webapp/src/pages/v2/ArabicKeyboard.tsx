/** Ekran arab klaviaturasi — dictation/harakat/tarjima mashqlari uchun.
 *
 *  Fikr #F366: harflar juda mayda edi (18px, 28px tugma). Endi tugmalar qator kengligini
 *  to'ldiradi (11 ta harf telefonda ~28px eni, 46px bo'yi), harf ~27px (ekran eniga qarab) —
 *  Amiri shrifti kichik ko'rinadi, shuning uchun oddiy matndan kattaroq. Harakatlar «◌» ustida
 *  (tatvil «ـ» bilan katta shriftda belgilar tugmadan chiqib ketardi). */

const ROWS: string[][] = [
  ["ض", "ص", "ث", "ق", "ف", "غ", "ع", "ه", "خ", "ح", "ج"],
  ["ش", "س", "ي", "ب", "ل", "ا", "ت", "ن", "م", "ك", "ط"],
  ["ئ", "ء", "ؤ", "ر", "ى", "ة", "و", "ز", "ظ", "د", "ذ"],
];

// Amiri'da eng keng harflar — tugmaga sig'ishi uchun biroz kichikroq (qolganlari to'liq o'lchamda)
const WIDE = new Set(["ض", "ص"]);

const HARAKAT: { ch: string; label: string }[] = [
  { ch: "َ", label: "◌َ" },
  { ch: "ِ", label: "◌ِ" },
  { ch: "ُ", label: "◌ُ" },
  { ch: "ْ", label: "◌ْ" },
  { ch: "ّ", label: "◌ّ" },
  { ch: "ً", label: "◌ً" },
  { ch: "ٍ", label: "◌ٍ" },
  { ch: "ٌ", label: "◌ٌ" },
];

interface ArabicKeyboardProps {
  onChar: (ch: string) => void;
  onBackspace: () => void;
  showHarakat?: boolean;
}

const tap = () => window.Telegram?.WebApp.HapticFeedback?.impactOccurred("light");

export default function ArabicKeyboard({
  onChar,
  onBackspace,
  showHarakat = true,
}: ArabicKeyboardProps) {
  const press = (ch: string) => {
    tap();
    onChar(ch);
  };
  const letter =
    "h-[46px] rounded-lg bg-card border border-cardline shadow-sm font-arabic text-[min(28px,7.2vw)] leading-none pb-1 flex items-center justify-center active:bg-gold-soft active:scale-95 transition-transform";
  return (
    <div className="mt-3 select-none">
      {showHarakat && (
        <div className="flex gap-[2px] mb-1.5" dir="rtl">
          {HARAKAT.map((h) => (
            <button
              key={h.ch}
              type="button"
              onClick={() => press(h.ch)}
              className="flex-1 min-w-0 h-11 rounded-lg bg-gold-soft border border-gold/30 font-arabic text-[30px] leading-none flex items-center justify-center active:scale-95 transition-transform"
            >
              {h.label}
            </button>
          ))}
        </div>
      )}
      {ROWS.map((row, i) => (
        <div key={i} className="flex gap-[2px] mb-1.5" dir="rtl">
          {row.map((ch) => (
            <button
              key={ch}
              type="button"
              onClick={() => press(ch)}
              className={`flex-1 min-w-0 ${letter}`}
              style={WIDE.has(ch) ? { fontSize: "min(22px, 5.9vw)" } : undefined}
            >
              {ch}
            </button>
          ))}
        </div>
      ))}
      <div className="flex gap-[2px]" dir="rtl">
        {["أ", "إ", "آ"].map((ch) => (
          <button key={ch} type="button" onClick={() => press(ch)} className={`w-11 shrink-0 ${letter}`}>
            {ch}
          </button>
        ))}
        <button
          type="button"
          onClick={() => press(" ")}
          className="flex-1 min-w-0 h-[46px] rounded-lg bg-card border border-cardline shadow-sm text-[13px] font-bold text-ink-soft active:bg-gold-soft"
        >
          bo'shliq
        </button>
        <button
          type="button"
          onClick={() => {
            tap();
            onBackspace();
          }}
          aria-label="O'chirish"
          className="w-14 shrink-0 h-[46px] rounded-lg bg-terracotta/10 border border-terracotta/40 text-xl active:scale-95 transition-transform"
        >
          ⌫
        </button>
      </div>
    </div>
  );
}
