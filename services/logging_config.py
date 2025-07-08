import logging
import os
from typing import Optional


def setup_logging(log_level: str = "INFO", log_file: str = None, 
                 log_format: str = None, date_format: str = None) -> logging.Logger:
    """
    Set up shared logging configuration for the stock analysis system.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional file path to save logs
        log_format: Optional custom log format string
        date_format: Optional custom date format string
        
    Returns:
        Configured logger instance
    """
    # Create logger
    logger = logging.getLogger('stock_analysis')
    logger.setLevel(getattr(logging, log_level.upper()))
    
    # Clear any existing handlers to avoid duplicates
    logger.handlers.clear()
    
    # Set default formats if not provided
    if log_format is None:
        log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    if date_format is None:
        date_format = '%Y-%m-%d %H:%M:%S'
    
    # Create formatter
    formatter = logging.Formatter(log_format, datefmt=date_format)
    
    # Console handler - commented out to disable console logging
    # console_handler = logging.StreamHandler()
    # console_handler.setLevel(getattr(logging, log_level.upper()))
    # console_handler.setFormatter(formatter)
    # logger.addHandler(console_handler)
    
    # File handler (if specified)
    if log_file:
        # Ensure log directory exists
        log_dir = os.path.dirname(log_file)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)
            
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(getattr(logging, log_level.upper()))
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    return logger


def get_logger(name: str = 'stock_analysis') -> logging.Logger:
    """
    Get an existing logger instance.
    
    Args:
        name: Logger name
        
    Returns:
        Logger instance
    """
    return logging.getLogger(name)


def set_log_level(logger: logging.Logger, level: str) -> None:
    """
    Set the log level for a logger.
    
    Args:
        logger: Logger instance
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    logger.setLevel(getattr(logging, level.upper()))
    for handler in logger.handlers:
        handler.setLevel(getattr(logging, level.upper()))


def add_file_handler(logger: logging.Logger, log_file: str, 
                    level: str = "INFO", 
                    log_format: str = None, 
                    date_format: str = None) -> None:
    """
    Add a file handler to an existing logger.
    
    Args:
        logger: Logger instance
        log_file: File path for the log file
        level: Log level for the file handler
        log_format: Optional custom log format string
        date_format: Optional custom date format string
    """
    # Ensure log directory exists
    log_dir = os.path.dirname(log_file)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)
    
    # Set default formats if not provided
    if log_format is None:
        log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    if date_format is None:
        date_format = '%Y-%m-%d %H:%M:%S'
    
    # Create formatter
    formatter = logging.Formatter(log_format, datefmt=date_format)
    
    # Create and add file handler
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(getattr(logging, level.upper()))
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)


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