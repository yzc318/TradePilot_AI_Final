from app.core.config import Settings
from app.core.database import Database
from app.core.initialize import initialize_database


if __name__ == "__main__":
    settings = Settings()
    database = Database(settings.database_url)
    try:
        initialize_database(database, settings.seed_demo_data)
        print("数据库迁移与首次初始化完成；已有客户不会覆盖，删除的演示客户不会在重启后恢复。")
    finally:
        database.dispose()
