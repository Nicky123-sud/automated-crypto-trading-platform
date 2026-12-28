"""The real practice feed, reading the end-to-end run's own market server instead of Binance."""

from __future__ import annotations

import asyncio
import os
from uuid import UUID

from engine.practicefeed.__main__ import Feed, public_bids, serve
from engine.practicefeed.market import Market
from sqlalchemy.ext.asyncio import create_async_engine


async def main() -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    base = f"http://127.0.0.1:{int(os.environ['MARKET_PORT'])}"
    account = UUID(os.environ["TRADEPLAT_ACCOUNT_ID"])
    feed = Feed(engine, public_bids(base), account, market=Market(engine, base))
    await serve(feed, asyncio.Event())


if __name__ == "__main__":
    asyncio.run(main())
