from datetime import datetime, timedelta, timezone
from math import ceil

from app.models.dropResult import DropResult
from infra.db.postgres_repository import PostgresRepository

cooldown_seconds = 90

class DropOnCooldown(Exception):
    def __init__(self, remaining_seconds: int):
        self.remaining_seconds = remaining_seconds
        super().__init__(f"Drop is on cooldown for {remaining_seconds} seconds")


async def drop_card(user_id: int, repository: PostgresRepository, guild_id: str | None = None, channel_id: int | None = None) -> DropResult:
    now = datetime.now(timezone.utc)
    last_drop = await repository.get_last_drop(user_id)

    if last_drop is not None:
        cooldown_ready_at = last_drop + timedelta(seconds=cooldown_seconds)
        if now < cooldown_ready_at:
            remaining_seconds = ceil((cooldown_ready_at - now).total_seconds())
            raise DropOnCooldown(remaining_seconds)

    card = await repository.get_random_idol_card(guild_id)
    total_print_count, quantity = await repository.grant_drop(user_id, card.idol_card_id)
    await repository.set_last_drop(user_id, now)

    # TODO: Need to add checking if the user wants to be reminded or not
    if channel_id is not None:
        try:
            remind_at = now + timedelta(seconds=cooldown_seconds)
            await repository.upsert_drop_reminder(user_id, channel_id, remind_at)
        except:
            # Upserting error shouldn't block drop logic/contract
            # TODO: Think of more useful handling of error, log?
            pass

    return DropResult(
        public_code=card.public_code,
        idol_name=card.idol_name,
        artist_name=card.artist_name,
        card_set=card.card_set,
        rarity=card.rarity,
        image_url=card.image_url,
        total_print_count=total_print_count,
        quantity=quantity,
    )