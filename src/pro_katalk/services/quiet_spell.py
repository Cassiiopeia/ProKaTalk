"""Much quieter than this computer usually is at these hours? Said as a fact, never as proof of a fault."""

import time
from datetime import datetime

from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.setting_values import read_setting

DAY_SECONDS = 24 * 60 * 60
# Fewer days with messages than this show no habit
FEWEST_DAYS_TO_COMPARE = 3
# The same hours had messages on this share of the days: a night or a few small rooms never reach it
BUSY_DAY_SHARE = 0.8

# Per earlier day: how many messages came in the hours that are quiet now
SAME_HOURS_SQL = (
    "SELECT CAST((:now - sentAt) / :day AS INT) AS days_ago, "
    "sum((:now - sentAt) % :day <= :quiet) FROM NTChatMessage "
    "WHERE sentAt >= :since AND sentAt <= :now - :day GROUP BY days_ago"
)


def find_quiet_spell(database: ChatDatabase) -> dict | None:
    """{newest_message_at, notice} when no room has had a message for unusually long"""
    # Room table: one small scan, so a busy computer pays nothing more
    newest_time = database.connection.execute("SELECT max(lastUpdatedAt) FROM NTChatRoom").fetchone()[0]
    now = int(time.time())
    if not newest_time or now - newest_time < read_setting("receiving.quiet_notice_minutes") * 60:
        return None
    days = database.connection.execute(SAME_HOURS_SQL, {
        "now": now, "day": DAY_SECONDS, "quiet": min(now - int(newest_time), DAY_SECONDS - 1),
        "since": now - (read_setting("receiving.usual_quiet_days") + 1) * DAY_SECONDS,
    }).fetchall()
    if len(days) < FEWEST_DAYS_TO_COMPARE:
        return None
    usual = read_setting("receiving.usual_messages_while_quiet")
    if sum(count >= usual for _, count in days) < BUSY_DAY_SHARE * len(days):
        return None
    newest_message_at = datetime.fromtimestamp(newest_time).isoformat(timespec="seconds")
    return {
        "newest_message_at": newest_message_at,
        "notice": (
            f"No room has had a message since {newest_message_at}, although these hours are usually busy on this "
            "computer: KakaoTalk may not be receiving"
        ),
    }
