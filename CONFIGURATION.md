# BankFlow Configuration Guide

## Development vs Production Setup

### Environment Variables

Create a `.env` file for local configuration:

```
FLASK_ENV=development
SECRET_KEY=your-secret-key-change-in-production
DATABASE_URL=database.db
LOG_LEVEL=INFO
DEBUG=True
```

### Configuration by Environment

#### Development (config.py)
```python
class DevelopmentConfig(Config):
    DEBUG = True
    SESSION_COOKIE_SECURE = False
    TESTING = False
    DATABASE = 'database.db'
```

#### Production (config.py)
```python
class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    TESTING = False
```

#### Testing (config.py)
```python
class TestingConfig(Config):
    TESTING = True
    DATABASE = 'test_database.db'
```

---

## Rate Limiting Configuration

Adjust in `app.py`:

```python
@rate_limit(max_requests=30, window=60)
def example_route():
    pass

# Parameters:
# - max_requests: Maximum requests allowed
# - window: Time window in seconds (default: 60)
```

Current Limits:
```
/register: 10 requests/minute
/login: 20 requests/minute
/transfer: 20 requests/minute
/deposit: 50 requests/minute
/withdraw: 50 requests/minute
/dashboard: 60 requests/minute
```

---

## Logging Configuration

### Log Output

Logs are written to both console and file:

```
Console: Real-time information
File: bank_system.log (persistent)
```

### Log Levels

```
DEBUG: Detailed information (disabled in production)
INFO: General informational messages
WARNING: Warning messages (anomalies, rate limits)
ERROR: Error messages with full traceback
CRITICAL: Critical system errors
```

### Log Format

```
TIMESTAMP - LOGGER_NAME - LEVEL - MESSAGE

Example:
2026-03-18 10:30:15,123 - app - INFO - New user registered: john@example.com
2026-03-18 10:31:00,456 - app - WARNING - Anomaly detected: User 5 attempted Withdraw of ₹50000
```

### Configure Log Level

In `app.py`:

```python
logging.basicConfig(
    level=logging.INFO,  # Change this
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
```

---

## Security Configuration

### Session Security

In `config.py`:

```python
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)
app.config['SESSION_COOKIE_SECURE'] = True      # HTTPS only
app.config['SESSION_COOKIE_HTTPONLY'] = True    # JS cannot access
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'   # CSRF protection
```

### Secret Key

**CRITICAL**: Change in production!

```python
app.secret_key = "your-secret-key-change-in-production"

# For production, use strong random key:
import secrets
SECRET_KEY = secrets.token_hex(32)
```

### Password Security

Password hashing uses Werkzeug's built-in bcrypt:

```python
from werkzeug.security import generate_password_hash, check_password_hash

# Generate hash (automatic in code)
hashed = generate_password_hash(password)

# Verify password
check_password_hash(hashed, password)
```

---

## Database Configuration

### Connection Settings

In `app.py`:

```python
def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn
```

### Database File Location

Default: `database.db` (in project root)

To change:
```python
DATABASE_PATH = "/path/to/your/database.db"
sqlite3.connect(DATABASE_PATH)
```

### Backup Strategy

Regular backups are essential:

```bash
# Simple file copy
cp database.db database_backup_$(date +%Y%m%d).db

# Python backup
import shutil
shutil.copy('database.db', f'backups/database_{timestamp}.db')
```

---

## AI/Analytics Configuration

### Anomaly Detection Sensitivity

Default: Flag if amount > average × 5

Adjust in `app.py`:

```python
def detect_anomaly(user_id, amount, transaction_type):
    # Change multiplier for sensitivity
    if amount > average * 5:  # Default is 5x
        return True
    return False
```

Sensitivity Recommendations:
- Conservative (7x): Less false positives, slower detection
- Default (5x): Balanced approach
- Aggressive (3x): More alerts, better fraud detection

### Health Score Weights

Adjust scoring in `app.py`:

```python
def predict_account_health(user_id):
    score = 50  # Base score (0-100)
    
    # Balance weights (0-30 points)
    if balance > 100000:
        score += 30  # Adjust points
    elif balance > 50000:
        score += 20
    
    # Activity weights (0-20 points)
    if transactions > 50:
        score += 20  # Adjust points
```

---

## Feature Flags

Disable features without removing code:

```python
FEATURES = {
    'transfers_enabled': True,
    'budget_tracking': True,
    'analytics': True,
    'admin_panel': True,
    'ai_insights': True,
    'anomaly_detection': True,
    'csv_export': True
}

# Use in code:
if FEATURES['transfers_enabled']:
    transfer_route_enabled()
```

---

## Performance Tuning

### Database Indexes

Existing indexes in `models.py`:

```sql
CREATE INDEX idx_transactions_user_id ON transactions(user_id)
CREATE INDEX idx_transitions_date ON transactions(date)
CREATE INDEX idx_audit_logs_user_id ON audit_logs(user_id)
CREATE INDEX idx_users_email ON users(email)
```

Add more if needed:

```python
cursor.execute("CREATE INDEX IF NOT EXISTS idx_name ON table(column)")
```

### Query Optimization

Recommended practices:

```python
# Good: Limit results
SELECT * FROM transactions WHERE user_id=? LIMIT 10

# Bad: No limit
SELECT * FROM transactions

# Good: Use indexes in WHERE
SELECT * FROM transactions WHERE date > ?

# Bad: No index
SELECT * FROM transactions WHERE description LIKE '%test%'
```

### Caching Strategy

Consider caching for production:

```python
from functools import lru_cache

@lru_cache(maxsize=128)
def get_user_stats(user_id):
    db = get_db()
    return db.execute("SELECT ... WHERE id=?", (user_id,)).fetchone()
```

---

## API Rate Limiting Configuration

In `app.py`:

```python
request_counts = {}
RATE_LIMIT_ENABLED = True

def rate_limit(max_requests=30, window=60):
    # Adjust default in decorator
    pass
```

### Per-Route Configuration

```python
@rate_limit(max_requests=100, window=60)  # Custom limit
@app.route("/important-endpoint")
def important_endpoint():
    pass
```

---

## Email Configuration (Future)

When implementing email:

```python
MAIL_SERVER = 'smtp.gmail.com'
MAIL_PORT = 587
MAIL_USE_TLS = True
MAIL_USERNAME = 'your-email@gmail.com'
MAIL_PASSWORD = 'app-specific-password'
MAIL_DEFAULT_SENDER = 'noreply@bankflow.com'
```

---

## File Upload Configuration

For profile pictures, statements, etc:

```python
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
app.config['UPLOAD_FOLDER'] = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'csv', 'jpg', 'png', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
```

---

## Monitoring & Alerts

### Key Metrics to Monitor

```
1. Active Users (daily/weekly)
2. Transaction Volume (daily)
3. Server Response Time (avg)
4. Error Rate (percentage)
5. Rate Limit Triggers
6. Failed Logins
7. Anomalies Detected
```

### Log Monitoring Script

```python
def get_system_health():
    return {
        'status': 'healthy' if check_db() else 'down',
        'transactions_today': get_transaction_count(),
        'active_users_today': get_active_users(),
        'errors_last_hour': count_errors()
    }
```

---

## Production Deployment Checklist

- [ ] Change SECRET_KEY to strong random value
- [ ] Set DEBUG = False
- [ ] Set SESSION_COOKIE_SECURE = True
- [ ] Use HTTPS only
- [ ] Set up database backups
- [ ] Configure email (if needed)
- [ ] Set up monitoring
- [ ] Configure log rotation
- [ ] Test all features
- [ ] Load test the system
- [ ] Set up admin accounts
- [ ] Configure rate limits appropriately
- [ ] Enable CSRF protection
- [ ] Set strong password requirements
- [ ] Regular security audits

---

## Environment Variables Template

Create `.env.example`:

```
FLASK_ENV=production
SECRET_KEY=your-strong-secret-key
DATABASE_URL=database.db
LOG_LEVEL=INFO
DEBUG=False
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=your-email@gmail.com
MAIL_PASSWORD=your-app-password
RATE_LIMIT_ENABLED=True
MAX_CONTENT_LENGTH=16777216
```

---

## Troubleshooting

### Database Locked
```
Solution: Ensure no other instance is running
         Restart Flask application
         Delete database.db and reinit (loses data!)
```

### Rate Limit False Positives
```
Solution: Increase max_requests in decorator
         Increase window time
         Add feature flag to disable temporarily
```

### High Memory Usage
```
Solution: Clear old request_counts
         Implement cache expiration
         Reduce log verbosity
```

### Slow Queries
```
Solution: Check indexes exist
         Add new indexes if needed
         Optimize SQL queries
         Use EXPLAIN QUERY PLAN
```

---

**Configuration Version**: 2.0
**Last Updated**: March 2026
**Status**: Production Ready
