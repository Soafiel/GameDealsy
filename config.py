import os


def _load_env():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    try:
        with open(path, encoding="utf-8") as env_file:
            for line in env_file:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ[k.strip()] = v.strip().strip("\"'")
    except FileNotFoundError:
        pass


_load_env()

DB_PATH = os.environ.get("DB_PATH", "deals.db")
CHEAPSHARK_URL = "https://www.cheapshark.com/api/1.0"
REDIRECT_URL = os.environ.get("REDIRECT_URL", "https://www.cheapshark.com/redirect?dealID=")
CACHE_MINUTES = int(os.environ.get("CACHE_MINUTES", "20"))
