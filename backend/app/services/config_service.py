"""Legacy singleton BotConfig compatibility helper."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import BotConfig


def get_or_create_config(db: Session) -> BotConfig:
    config = db.get(BotConfig, 1)
    if config is not None:
        return config
    config = BotConfig(id=1)
    db.add(config)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        config = db.get(BotConfig, 1)
        if config is None:
            raise
        return config
    db.refresh(config)
    return config
