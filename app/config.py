from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class Config:
    BASE_DIR = Path(__file__).resolve().parent.parent
    INSTANCE_DIR = BASE_DIR / "instance"

    SECRET_KEY = os.getenv("SECRET_KEY", "troque-esta-chave-em-producao")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(INSTANCE_DIR / 'h2o_unificado_dev.db').as_posix()}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    H2O_LOGO_PATH = os.getenv("H2O_LOGO_PATH", str(BASE_DIR / "app" / "static" / "logo_h2o.png"))
    DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
    DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "TroqueAgora123!")
    HOST = os.getenv("HOST", "0.0.0.0")
    PORT = int(os.getenv("PORT", "8000"))
    DEBUG = os.getenv("FLASK_ENV", "production").lower() == "development"
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024
