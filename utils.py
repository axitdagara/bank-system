# Utility functions for BankFlow Banking System

import re
from datetime import datetime

def validate_email(email):
    """
    Validate email format
    
    Args:
        email (str): Email address to validate
        
    Returns:
        bool: True if valid, False otherwise
    """
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def validate_password(password):
    """
    Validate password strength
    
    Args:
        password (str): Password to validate
        
    Returns:
        bool: True if valid (minimum 6 characters), False otherwise
    """
    return len(password) >= 6

def validate_amount(amount):
    """
    Validate transaction amount
    
    Args:
        amount (str): Amount to validate
        
    Returns:
        tuple: (is_valid, amount_int) where is_valid is bool and amount_int is int or None
    """
    try:
        if not amount or not str(amount).isdigit():
            return False, None
        
        amount_int = int(amount)
        if amount_int <= 0:
            return False, None
            
        return True, amount_int
    except (ValueError, TypeError):
        return False, None

def format_currency(amount):
    """
    Format amount as currency
    
    Args:
        amount (int): Amount to format
        
    Returns:
        str: Formatted currency string
    """
    return f"₹{amount:,}"

def format_datetime(dt_string):
    """
    Format datetime string for display
    
    Args:
        dt_string (str): Datetime string from database
        
    Returns:
        str: Formatted datetime string
    """
    try:
        if not dt_string:
            return "N/A"
        return dt_string[:16]  # YYYY-MM-DD HH:MM
    except:
        return "N/A"

def get_transaction_icon(transaction_type):
    """
    Get icon for transaction type
    
    Args:
        transaction_type (str): Type of transaction (Deposit/Withdraw)
        
    Returns:
        str: Emoji icon for transaction type
    """
    if transaction_type == "Deposit":
        return "💳"
    return "💸"

def sanitize_input(input_str):
    """
    Sanitize user input
    
    Args:
        input_str (str): Input string to sanitize
        
    Returns:
        str: Sanitized input
    """
    if not input_str:
        return ""
    return str(input_str).strip()
