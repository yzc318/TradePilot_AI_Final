import uvicorn
from app.core.config import ROOT, Settings


if __name__ == "__main__":
    settings = Settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, app_dir=str(ROOT), reload=False)
