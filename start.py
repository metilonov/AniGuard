import uvicorn

from app.config import get_settings
from app.migrations import run_migrations


if __name__ == "__main__":
    settings = get_settings()
    run_migrations()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False, server_header=False)
