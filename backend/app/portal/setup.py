"""Prepares the portal: the five banks, and the first admin from .env. Safe to run again: `python -m app.portal.setup`.

Nobody can sign up as an admin. Changing ADMIN_PASSWORD and running this again changes the password.
"""

import asyncio

from sqlalchemy import select

from app.config import get_settings
from app.contracts.city import Bank
from app.db.session import get_engine, new_session
from app.db.tables import BankAccess, User
from app.portal.auth import hash_password

ADMIN_NAME = "CiverBank admin"
BANK_NAMES = {
    Bank.BCB: "Byte City Bank",
    Bank.DOEL: "Doel Wallet",
    Bank.NEON: "Neon Bank",
    Bank.OHB: "Old Harbour Bank",
    Bank.SKY: "Skyline Bank",
}


async def set_up() -> None:
    settings = get_settings()
    email, password = settings.admin_email.strip().lower(), settings.admin_password.get_secret_value()
    async with new_session() as session, session.begin():
        for bank, name in BANK_NAMES.items():
            if await session.get(BankAccess, bank.value) is None:
                session.add(BankAccess(id=bank.value, name=name))
        if not email or len(password) < 8:
            print("No admin was made: set ADMIN_EMAIL, and ADMIN_PASSWORD with at least 8 characters, in .env.")
            return
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, name=ADMIN_NAME, role="ADMIN", password_hash="")
            session.add(user)
        elif user.role != "ADMIN":
            raise SystemExit("ADMIN_EMAIL belongs to a bank officer. Choose another one.")
        user.name = ADMIN_NAME
        user.password_hash = await hash_password(password)


async def main() -> None:
    await set_up()
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
