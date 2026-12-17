#!/usr/bin/env python3
"""
Test script to demonstrate the logging functionality.
"""

import time
from logging_config import setup_logging, get_logger, log_performance, log_error_with_context


def test_logging_functionality():
    """Test various logging features."""
    
    # Set up logging with different levels
    logger = setup_logging(log_level="DEBUG", log_file="test_logging.log")
    
    logger.info("Starting logging test")
    logger.debug("This is a debug message")
    logger.info("This is an info message")
    logger.warning("This is a warning message")
    logger.error("This is an error message")
    
    # Test performance logging
    start_time = time.time()
    time.sleep(1)  # Simulate some work
    end_time = time.time()
    
    log_performance(logger, "test operation", start_time, end_time, "simulated work")
    
    # Test error logging with context
    try:
        # Simulate an error
        raise ValueError("This is a test error")
    except Exception as e:
        log_error_with_context(logger, e, "test function", "TEST_TICKER")
    
    logger.info("Logging test completed")


def test_different_log_levels():
    """Test logging with different levels."""
    
    # Test INFO level
    logger_info = setup_logging(log_level="INFO", log_file="test_info.log")
    logger_info.debug("This debug message should not appear")
    logger_info.info("This info message should appear")
    logger_info.warning("This warning message should appear")
    
    # Test DEBUG level
    logger_debug = setup_logging(log_level="DEBUG", log_file="test_debug.log")
    logger_debug.debug("This debug message should appear")
    logger_debug.info("This info message should appear")
    
    print("Check the log files to see different log levels in action (no console output)")


if __name__ == "__main__":
    print("Testing logging functionality...")
    test_logging_functionality()
    
    print("\nTesting different log levels...")
    test_different_log_levels()
    
    print("\nLogging test completed. Check the generated log files (all logging is file-only, no console output).") 