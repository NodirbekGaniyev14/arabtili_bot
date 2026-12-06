/** Yangi foydalanuvchiga bosh sahifa yo'riqnomasi (sariq tur) — ko'rsatildimi yoki yo'q.
 *
 *  Holat localStorage'da va Telegram CloudStorage'da (Bot API 6.9+) — kesh tozalansa yoki
 *  boshqa qurilmadan kirsa ham «boshqa ko'rsatilmasin» saqlanib qoladi.
 *  Qiymatlar: "later" — ✕ bilan yopildi (keyingi ochilishda yana bir marta), "done" — boshqa chiqmaydi. */

const KEY = "arabiy_tour_v1";
const CLOUD_KEY = "tour_v1";

function readLocal(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

function writeLocal(v: string) {
  try {
    localStorage.setItem(KEY, v);
  } catch {
    /* jim */
  }
}

function cloud() {
  const tg = window.Telegram?.WebApp;
  return tg?.isVersionAtLeast?.("6.9") ? tg.CloudStorage : undefined;
}

/** Turni ko'rsatish kerakmi (oxirigacha ko'rilmagan va «boshqa ko'rsatilmasin» bosilmagan). */
export function shouldShowTour(): Promise<boolean> {
  if (readLocal() === "done") return Promise.resolve(false);
  const cs = cloud();
  if (!cs) return Promise.resolve(true);
  return new Promise((resolve) => {
    // Eski Telegram javob qaytarmasa ham kutib qolmaymiz
    const timer = setTimeout(() => resolve(true), 1500);
    try {
      cs.getItem(CLOUD_KEY, (err, value) => {
        clearTimeout(timer);
        if (!err && value === "done") {
          writeLocal("done");
          resolve(false);
        } else resolve(true);
      });
    } catch {
      clearTimeout(timer);
      resolve(true);
    }
  });
}

/** forever — oxirigacha ko'rildi yoki «Boshqa ko'rsatilmasin». ✕ birinchi marta — keyingi ochilishda yana. */
export function closeTour(forever: boolean) {
  const prev = readLocal();
  const done = forever || prev === "later" || prev === "done";
  writeLocal(done ? "done" : "later");
  if (done) {
    try {
      cloud()?.setItem(CLOUD_KEY, "done");
    } catch {
      /* jim */
    }
  }
}
