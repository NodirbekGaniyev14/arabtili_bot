"""Xotiradagi kunlik (UTC) limitlar — AI, ovoz, TTS, xato hisobotlari va h.k. (K37 audit).

Har limit — `{user_id: (kun, soni)}` lug'ati. Server qayta ishga tushganda nolga tushadi (deploy kuni
limit ~2 baravar bo'lishi mumkin) — xarajatni cheklash uchun yetarli, bazaga yozish shart emas.
"""

from datetime import datetime, timezone


def take_daily(store: dict[int, tuple[str, int]], user_id: int, cap: int) -> bool:
    """Limit ichida bo'lsa bittasini «oladi» va True; limit tugagan bo'lsa False (hisoblagich o'zgarmaydi)."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    d, n = store.get(user_id, (day, 0))
    if d != day:
        n = 0
    if n >= cap:
        return False
    store[user_id] = (day, n + 1)
    return True
