"""
📄 main.py
Entry Point
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

import structlog
from dotenv import load_dotenv

from config.settings import get_settings
from core.bot import PairsTradingBot
from utils.logger import setup_logging


def main():
    """Main entry point"""
    # Load environment
    load_dotenv()
    
    # Setup logging
    setup_logging()
    logger = structlog.get_logger("main")
    
    # Validate settings
    try:
        settings = get_settings()
        logger.info(
            "Settings loaded",
            env=settings.env,
            capital=f"${settings.trading.total_capital}"
        )
    except Exception as e:
        logger.error("Failed to load settings", error=str(e))
        sys.exit(1)
    
    # Create and run bot
    bot = PairsTradingBot()
    
    try:
        asyncio.run(bot.start())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.exception("Fatal error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()