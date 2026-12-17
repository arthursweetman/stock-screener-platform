import logging
import os
from typing import Optional


def setup_logging(log_level = logging.INFO, log_file: str = None) -> logging.Logger:
    """
    Set up shared logging configuration for the stock analysis system.
    
    Args:
        log_level: Logging level (logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR, logging.CRITICAL)
        log_file: Optional file path to save logs
        
    Returns:
        Configured logger instance
    """
    # Create logger
    logging.basicConfig(
        level=log_level,
        # format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        # datefmt='%Y-%m-%d %H:%M:%S',
        filename=log_file if log_file else None
    )
    logger = logging.getLogger(__name__)
    
    return logger


def log_performance(logger: logging.Logger, operation: str, start_time: float, 
                   end_time: float, additional_info: str = "") -> None:
    """
    Log performance metrics for operations.
    
    Args:
        logger: Logger instance
        operation: Name of the operation
        start_time: Start time (timestamp)
        end_time: End time (timestamp)
        additional_info: Additional information to log
    """
    duration = end_time - start_time
    message = f"Performance - {operation}: {duration:.2f} seconds"
    if additional_info:
        message += f" - {additional_info}"
    logger.info(message)


def log_error_with_context(logger: logging.Logger, error: Exception, 
                          context: str, ticker: str = None) -> None:
    """
    Log errors with additional context information.
    
    Args:
        logger: Logger instance
        error: Exception that occurred
        context: Context where the error occurred
        ticker: Optional ticker symbol for context
    """
    message = f"Error in {context}"
    if ticker:
        message += f" for ticker {ticker}"
    message += f": {str(error)}"
    logger.error(message, exc_info=True) 