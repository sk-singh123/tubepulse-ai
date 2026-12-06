from src.config import setting
from src.database import Store

if __name__ == "__main__":
    print(
        "Expired records removed:",
        Store(setting("DATABASE_URL", "sqlite:///data/tubepulse.db")).purge(30),
    )
