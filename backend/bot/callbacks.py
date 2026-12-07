"""Inline tugma (callback) so'rovlarini himoyalash (K37 audit).

Telegram mijozi `callback_data` ni o'zi yasab yubora oladi — Bot API hujjati: «the message
originated the query can contain no callback buttons with this data». Ya'ni o'zgartirilgan
Telegram dasturi bilan botning istalgan xabariga ixtiyoriy «tst:ok:<id>» yuborish mumkin.
`cb.message` esa Telegram serveridagi HAQIQIY xabar (tugmalari bilan) — so'rov haqiqatan
shu xabardagi tugmadan kelganini shu bilan tekshiramiz.
"""

from aiogram.types import CallbackQuery


def from_real_button(cb: CallbackQuery) -> bool:
    """So'rov kelgan xabarda aynan shu `callback_data` li tugma bormi.

    Xabar o'chirilgan/eski (InaccessibleMessage — tugmalari yo'q) yoki tugmalar allaqachon olib
    tashlangan bo'lsa — False: bunday so'rov e'tiborsiz qoldiriladi."""
    markup = getattr(cb.message, "reply_markup", None)
    rows = getattr(markup, "inline_keyboard", None) or []
    return bool(cb.data) and any(getattr(b, "callback_data", None) == cb.data for row in rows for b in row)
