"""``python -m app.seed``"""

from app.config import get_settings
from app.log import configure_logging
from app.seed import run_seed

if __name__ == "__main__":
    configure_logging(get_settings())
    run_seed()
