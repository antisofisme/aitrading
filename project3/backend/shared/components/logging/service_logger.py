"""
Centralized logging setup for all SUHO services
Provides consistent logging format and startup banners

Usage:
    from shared.components.logging import setup_service_logger

    logger = setup_service_logger(
        service_name="polygon-live-collector",
        log_level="INFO",
        log_file="/var/log/polygon/live_collector.log"
    )
"""
import logging
import sys
from pathlib import Path
from typing import Optional


class ServiceLogFormatter(logging.Formatter):
    """
    Consistent log formatter for all SUHO services
    Format: %(asctime)s [%(levelname)s] %(name)s: %(message)s
    """
    def __init__(self):
        super().__init__(
            fmt='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )


def setup_service_logger(
    service_name: str,
    log_level: str = "INFO",
    log_file: Optional[str] = None,
    enable_stdout: bool = True
) -> logging.Logger:
    """
    Setup consistent logging for SUHO services

    Args:
        service_name: Name of the service (e.g., 'polygon-live-collector')
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional path to log file (will create parent dirs)
        enable_stdout: Enable console output (default: True)

    Returns:
        Logger instance for the service
    """
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Remove existing handlers to avoid duplicates
    root_logger.handlers.clear()

    # Create formatter
    formatter = ServiceLogFormatter()

    # Add stdout handler if enabled
    if enable_stdout:
        stdout_handler = logging.StreamHandler(sys.stdout)
        stdout_handler.setFormatter(formatter)
        root_logger.addHandler(stdout_handler)

    # Add file handler if log_file provided
    if log_file:
        # Create parent directories if needed
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    # Create service-specific logger
    logger = logging.getLogger(service_name)

    return logger


def print_startup_banner(
    service_name: str,
    instance_id: str,
    config_mode: str = "Central Hub + Environment Variables",
    extra_info: Optional[dict] = None
):
    """
    Print consistent startup banner for all services

    Args:
        service_name: Human-readable service name (e.g., "POLYGON LIVE COLLECTOR")
        instance_id: Instance identifier from env var
        config_mode: Configuration source description
        extra_info: Optional dict of additional key-value pairs to display
    """
    logger = logging.getLogger(service_name.lower().replace(' ', '-'))

    logger.info("=" * 80)
    logger.info(f"{service_name.upper()} - STARTING")
    logger.info("=" * 80)
    logger.info(f"Instance ID: {instance_id}")
    logger.info(f"Config Mode: {config_mode}")

    # Print extra info if provided
    if extra_info:
        for key, value in extra_info.items():
            logger.info(f"{key}: {value}")

    logger.info("=" * 80)


def print_initialization_complete(service_name: str, components: Optional[list] = None):
    """
    Print initialization complete message

    Args:
        service_name: Service name
        components: Optional list of initialized component names
    """
    logger = logging.getLogger(service_name.lower().replace(' ', '-'))

    if components:
        for component in components:
            logger.info(f"✅ {component}")

    logger.info("✅ All components initialized")


def print_shutdown_banner(service_name: str, stats: Optional[dict] = None):
    """
    Print shutdown banner with final statistics

    Args:
        service_name: Service name
        stats: Optional dict of final statistics
    """
    logger = logging.getLogger(service_name.lower().replace(' ', '-'))

    logger.info("=" * 80)
    if stats:
        logger.info("📊 FINAL STATISTICS:")
        for key, value in stats.items():
            if isinstance(value, int):
                logger.info(f"   {key}: {value:,}")
            else:
                logger.info(f"   {key}: {value}")
    logger.info("=" * 80)
    logger.info("✅ Cleanup complete")


# Convenience function for quick setup
def quick_setup(service_name: str, log_level: str = "INFO") -> logging.Logger:
    """
    Quick logger setup without file output (stdout only)

    Args:
        service_name: Name of the service
        log_level: Logging level

    Returns:
        Logger instance
    """
    return setup_service_logger(
        service_name=service_name,
        log_level=log_level,
        enable_stdout=True
    )
