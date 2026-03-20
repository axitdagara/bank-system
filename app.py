from flask import Flask, render_template, request, redirect, session, flash, jsonify, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime, timedelta
import os
import sqlite3
import re
import logging
from io import BytesIO, StringIO
import csv


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("bank_system.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


app = Flask(__name__)
app.secret_key = "your-secret-key-change-in-production"
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16MB max file size


# Rate limiting globals
request_counts = {}

# Dedicated admin account configuration
ADMIN_ACCOUNT_NAME = os.environ.get("ADMIN_ACCOUNT_NAME", "System Admin")
ADMIN_ACCOUNT_EMAIL = os.environ.get("ADMIN_ACCOUNT_EMAIL", "admin@bankflow.local")
ADMIN_ACCOUNT_PASSWORD = os.environ.get("ADMIN_ACCOUNT_PASSWORD", "Admin@123456")


def _column_exists(conn, table_name, column_name):
    """Return True when a column exists on a table."""
    columns = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return any(col[1] == column_name for col in columns)


def _ensure_column(conn, table_name, column_name, column_sql):
    """Add a column if it does not already exist."""
    if not _column_exists(conn, table_name, column_name):
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_sql}")
        logger.info("Database migration: added %s.%s", table_name, column_name)


def _ensure_unique_admin_account(conn):
    """Create one dedicated admin account and demote all other users."""
    reserved_admin = conn.execute(
        "SELECT id FROM users WHERE lower(email)=lower(?) LIMIT 1",
        (ADMIN_ACCOUNT_EMAIL,),
    ).fetchone()

    if reserved_admin:
        admin_id = reserved_admin[0]
    else:
        hashed_password = generate_password_hash(ADMIN_ACCOUNT_PASSWORD)
        conn.execute(
            """
            INSERT INTO users (name, email, password, balance, is_admin, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ADMIN_ACCOUNT_NAME,
                ADMIN_ACCOUNT_EMAIL,
                hashed_password,
                0,
                1,
                1,
                datetime.now().isoformat(),
            ),
        )
        admin_id = conn.execute(
            "SELECT id FROM users WHERE lower(email)=lower(?) LIMIT 1",
            (ADMIN_ACCOUNT_EMAIL,),
        ).fetchone()[0]
        logger.warning(
            "Created default admin account. Email: %s | Password: %s (change immediately).",
            ADMIN_ACCOUNT_EMAIL,
            ADMIN_ACCOUNT_PASSWORD,
        )

    conn.execute("UPDATE users SET is_admin=0 WHERE id != ?", (admin_id,))
    conn.execute("UPDATE users SET is_admin=1, is_active=1 WHERE id=?", (admin_id,))


def initialize_database():
    """Ensure database schema exists and migrate older database files safely."""
    conn = sqlite3.connect("database.db")
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                balance INTEGER DEFAULT 0,
                savings_balance INTEGER DEFAULT 0,
                current_balance INTEGER DEFAULT 0,
                is_admin INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,
                amount INTEGER NOT NULL,
                date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                recipient_id INTEGER,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (recipient_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE NOT NULL,
                amount INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS savings_goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                goal_name TEXT NOT NULL,
                target_amount INTEGER NOT NULL,
                current_amount INTEGER DEFAULT 0,
                deadline DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS loan_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                loan_name TEXT NOT NULL,
                principal_amount INTEGER NOT NULL,
                annual_interest_rate REAL NOT NULL,
                tenure_months INTEGER NOT NULL,
                monthly_emi INTEGER NOT NULL,
                linked_account_type TEXT NOT NULL,
                paid_installments INTEGER DEFAULT 0,
                total_paid INTEGER DEFAULT 0,
                outstanding_amount INTEGER NOT NULL,
                status TEXT DEFAULT 'Active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS loan_emi_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                loan_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                paid_from_account_type TEXT NOT NULL,
                paid_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (loan_id) REFERENCES loan_accounts(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                details TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            """
        )

        # Lightweight migrations for older database files.
        _ensure_column(conn, "users", "is_admin", "INTEGER DEFAULT 0")
        _ensure_column(conn, "users", "is_active", "INTEGER DEFAULT 1")
        _ensure_column(conn, "users", "created_at", "TEXT")
        _ensure_column(conn, "users", "savings_balance", "INTEGER DEFAULT 0")
        _ensure_column(conn, "users", "current_balance", "INTEGER DEFAULT 0")
        _ensure_column(conn, "transactions", "recipient_id", "INTEGER")

        conn.execute("UPDATE users SET created_at = COALESCE(created_at, CURRENT_TIMESTAMP)")
        conn.execute("UPDATE users SET is_active = COALESCE(is_active, 1)")
        conn.execute(
            """
            UPDATE users
            SET savings_balance = CASE
                WHEN COALESCE(savings_balance, 0) = 0 AND COALESCE(current_balance, 0) = 0 AND COALESCE(balance, 0) > 0
                    THEN balance
                ELSE COALESCE(savings_balance, 0)
            END
            """
        )
        conn.execute("UPDATE users SET current_balance = COALESCE(current_balance, 0)")
        conn.execute("UPDATE users SET balance = COALESCE(savings_balance, 0) + COALESCE(current_balance, 0)")

        _ensure_unique_admin_account(conn)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_user_id ON transactions(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON audit_logs(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_loans_user_id ON loan_accounts(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_loan_payments_loan_id ON loan_emi_payments(loan_id)")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_single_admin ON users(is_admin) WHERE is_admin = 1"
        )

        conn.commit()
    finally:
        conn.close()


initialize_database()


def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


def validate_email(email):
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return re.match(pattern, email) is not None


def validate_password(password):
    return len(password) >= 6


def is_logged_in():
    return "user_id" in session


def is_reserved_admin_email(email):
    return email.lower() == ADMIN_ACCOUNT_EMAIL.lower()


def get_unique_admin_id(db):
    admin = db.execute("SELECT id FROM users WHERE is_admin=1 LIMIT 1").fetchone()
    return admin["id"] if admin else None


def normalize_account_type(account_type):
    return "current" if account_type == "current" else "savings"


def account_column_for_type(account_type):
    return "current_balance" if normalize_account_type(account_type) == "current" else "savings_balance"


def synchronize_user_total_balance(db, user_id):
    db.execute(
        """
        UPDATE users
        SET balance = COALESCE(savings_balance, 0) + COALESCE(current_balance, 0)
        WHERE id=?
        """,
        (user_id,),
    )


def calculate_monthly_emi(principal_amount, annual_interest_rate, tenure_months):
    if tenure_months <= 0:
        return 0

    monthly_rate = annual_interest_rate / 1200
    if monthly_rate == 0:
        return int(round(principal_amount / tenure_months))

    emi = (
        principal_amount
        * monthly_rate
        * ((1 + monthly_rate) ** tenure_months)
        / (((1 + monthly_rate) ** tenure_months) - 1)
    )
    return int(round(emi))


def log_activity(user_id, action, details=""):
    """Log user activities for audit trail."""
    db = get_db()

    # Map system events to the unique admin account to keep foreign keys valid.
    if user_id is None:
        user_id = get_unique_admin_id(db)

    if user_id is None:
        logger.warning("Skipped audit log because no admin account exists for action: %s", action)
        return

    db.execute(
        """
        INSERT INTO audit_logs (user_id, action, details, timestamp)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, action, details, datetime.now().isoformat()),
    )
    db.commit()
    logger.info("User %s: %s - %s", user_id, action, details)


def rate_limit(max_requests=30, window=60):
    """Rate limiting decorator (requests per time window)."""

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user_id = session.get("user_id", request.remote_addr)
            key = f"{user_id}:{f.__name__}"
            now = datetime.now()

            if key not in request_counts:
                request_counts[key] = []

            request_counts[key] = [t for t in request_counts[key] if (now - t).seconds < window]

            if len(request_counts[key]) >= max_requests:
                logger.warning("Rate limit exceeded for %s", key)
                return jsonify({"error": "Too many requests. Please try again later."}), 429

            request_counts[key].append(now)
            return f(*args, **kwargs)

        return decorated_function

    return decorator


def login_required(f):
    """Login required decorator."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first", "error")
            return redirect("/login")

        db = get_db()
        user = db.execute("SELECT is_active FROM users WHERE id=?", (session["user_id"],)).fetchone()
        if not user or not user["is_active"]:
            session.clear()
            flash("Your account is inactive. Please contact admin.", "error")
            return redirect("/login")

        return f(*args, **kwargs)

    return decorated_function


def require_admin(f):
    """Admin required decorator."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect("/login")

        db = get_db()
        user = db.execute(
            "SELECT is_admin, is_active FROM users WHERE id=?", (session["user_id"],)
        ).fetchone()

        if not user or not user["is_active"]:
            session.clear()
            flash("Your account is inactive. Please login again.", "error")
            return redirect("/login")

        if not user["is_admin"]:
            flash("Admin access required", "error")
            return redirect("/dashboard")

        return f(*args, **kwargs)

    return decorated_function


# AI & Analytics Functions

def detect_anomaly(user_id, amount, transaction_type):
    """Detect anomalous transactions using simple statistical analysis."""
    db = get_db()

    thirty_days_ago = datetime.now() - timedelta(days=30)
    transactions = db.execute(
        """
        SELECT amount FROM transactions
        WHERE user_id=? AND type=? AND date > ?
        LIMIT 30
        """,
        (user_id, transaction_type, thirty_days_ago.isoformat()),
    ).fetchall()

    if len(transactions) < 5:
        return False

    amounts = [t["amount"] for t in transactions]
    average = sum(amounts) / len(amounts)

    if amount > average * 5:
        logger.warning(
            "Anomaly detected: User %s attempted %s of Rs%s (avg: Rs%s)",
            user_id,
            transaction_type,
            amount,
            average,
        )
        return True

    return False


def get_spending_insights(user_id):
    """Generate spending insights."""
    db = get_db()

    thirty_days_ago = datetime.now() - timedelta(days=30)
    transactions = db.execute(
        """
        SELECT type, amount, date FROM transactions
        WHERE user_id=? AND date > ?
        ORDER BY date DESC
        """,
        (user_id, thirty_days_ago.isoformat()),
    ).fetchall()

    insights = {
        "total_withdrawal": 0,
        "total_deposit": 0,
        "withdrawal_count": 0,
        "deposit_count": 0,
        "avg_transaction": 0,
        "highest_transaction": 0,
        "recommendation": "",
    }

    for tx in transactions:
        if tx["type"] in ("Withdraw", "Transfer", "Loan EMI"):
            insights["total_withdrawal"] += tx["amount"]
            insights["withdrawal_count"] += 1
        elif tx["type"] == "Deposit":
            insights["total_deposit"] += tx["amount"]
            insights["deposit_count"] += 1

        insights["highest_transaction"] = max(insights["highest_transaction"], tx["amount"])

    if transactions:
        insights["avg_transaction"] = (
            insights["total_withdrawal"] + insights["total_deposit"]
        ) // len(transactions)

    if insights["withdrawal_count"] > insights["deposit_count"] * 2:
        insights["recommendation"] = (
            "Consider increasing deposits. Your withdrawals exceed deposits significantly."
        )
    elif insights["avg_transaction"] > 10000:
        insights["recommendation"] = "High average transaction detected. Consider budgeting strategies."
    else:
        insights["recommendation"] = "Your spending patterns look balanced. Keep it up."

    return insights


def predict_account_health(user_id):
    """Predict account health score (0-100)."""
    db = get_db()
    user = db.execute("SELECT balance FROM users WHERE id=?", (user_id,)).fetchone()

    if not user:
        return 0

    balance = user["balance"]
    transactions = db.execute(
        "SELECT COUNT(*) as count FROM transactions WHERE user_id=?", (user_id,)
    ).fetchone()

    score = 50

    if balance > 100000:
        score += 30
    elif balance > 50000:
        score += 20
    elif balance > 10000:
        score += 10

    if transactions["count"] > 50:
        score += 20
    elif transactions["count"] > 20:
        score += 15
    elif transactions["count"] > 5:
        score += 10

    return min(100, score)


@app.route("/")
def home():
    if is_logged_in():
        db = get_db()
        user = db.execute("SELECT is_admin FROM users WHERE id=?", (session["user_id"],)).fetchone()
        if user and user["is_admin"]:
            return redirect("/admin/dashboard")
        return redirect("/dashboard")
    return render_template("index.html")


@app.route("/register_page")
def register_page():
    if is_logged_in():
        db = get_db()
        user = db.execute("SELECT is_admin FROM users WHERE id=?", (session["user_id"],)).fetchone()
        return redirect("/admin/dashboard" if user and user["is_admin"] else "/dashboard")
    return render_template("register.html")


@app.route("/register", methods=["POST"])
@rate_limit(max_requests=10)
def register():
    try:
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()

        errors = []

        if not name:
            errors.append("Name is required")
        if not email:
            errors.append("Email is required")
        elif not validate_email(email):
            errors.append("Invalid email format")
        elif is_reserved_admin_email(email):
            errors.append("This email is reserved for the system admin account")

        if not password:
            errors.append("Password is required")
        elif not validate_password(password):
            errors.append("Password must be at least 6 characters")

        if password != confirm_password:
            errors.append("Passwords do not match")

        if errors:
            for error in errors:
                flash(error, "error")
            return redirect("/register_page")

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if existing:
            flash("Email already registered", "error")
            log_activity(None, "registration_failed", f"Email {email} already exists")
            return redirect("/register_page")

        hashed_password = generate_password_hash(password)
        db.execute(
            """
            INSERT INTO users (name, email, password, balance, savings_balance, current_balance, is_admin, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, email, hashed_password, 0, 0, 0, 0, 1),
        )
        db.commit()

        flash("Account created successfully! Please login.", "success")
        logger.info("New user registered: %s", email)
        return redirect("/")
    except Exception as e:
        flash("An error occurred during registration", "error")
        logger.error("Registration error: %s", str(e))
        return redirect("/register_page")


@app.route("/login", methods=["GET", "POST"])
@rate_limit(max_requests=20)
def login():
    if request.method == "GET":
        if is_logged_in():
            db = get_db()
            user = db.execute("SELECT is_admin FROM users WHERE id=?", (session["user_id"],)).fetchone()
            return redirect("/admin/dashboard" if user and user["is_admin"] else "/dashboard")
        return render_template("login.html")

    try:
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()

        if not email or not password:
            flash("Email and password are required", "error")
            return redirect("/login")

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()

        if user and not user["is_active"]:
            flash("Your account is inactive. Please contact admin.", "error")
            log_activity(user["id"], "login_blocked_inactive")
            return redirect("/login")

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session.permanent = True

            flash(f"Welcome back, {user['name']}!", "success")
            log_activity(user["id"], "login")
            logger.info("User %s logged in", user["email"])

            return redirect("/admin/dashboard" if user["is_admin"] else "/dashboard")

        flash("Invalid email or password", "error")
        logger.warning("Failed login attempt for %s", email)
        return redirect("/login")
    except Exception as e:
        flash("An error occurred during login", "error")
        logger.error("Login error: %s", str(e))
        return redirect("/login")


@app.route("/dashboard")
@login_required
@rate_limit(max_requests=60)
def dashboard():
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

    transactions = db.execute(
        "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC LIMIT 10",
        (session["user_id"],),
    ).fetchall()

    stats = db.execute(
        """
        SELECT
            SUM(CASE WHEN type='Deposit' THEN amount ELSE 0 END) as total_deposits,
            SUM(CASE WHEN type='Withdraw' THEN amount ELSE 0 END) as total_withdraws,
            COUNT(*) as total_transactions
        FROM transactions WHERE user_id=?
        """,
        (session["user_id"],),
    ).fetchone()

    insights = get_spending_insights(session["user_id"])
    health_score = predict_account_health(session["user_id"])

    budget = db.execute(
        "SELECT * FROM budgets WHERE user_id=? ORDER BY id DESC LIMIT 1",
        (session["user_id"],),
    ).fetchone()

    loan_summary = db.execute(
        """
        SELECT
            COUNT(*) as total_loans,
            COALESCE(SUM(CASE WHEN status='Active' THEN 1 ELSE 0 END), 0) as active_loans,
            COALESCE(SUM(CASE WHEN status='Active' THEN monthly_emi ELSE 0 END), 0) as monthly_emi_total
        FROM loan_accounts
        WHERE user_id=?
        """,
        (session["user_id"],),
    ).fetchone()

    log_activity(session["user_id"], "dashboard_view")

    return render_template(
        "dashboard.html",
        user=user,
        transactions=transactions,
        stats=stats,
        insights=insights,
        health_score=health_score,
        budget=budget,
        loan_summary=loan_summary,
    )


@app.route("/profile")
@login_required
def profile():
    db = get_db()
    user = db.execute(
        "SELECT id, name, email, balance FROM users WHERE id=?", (session["user_id"],)
    ).fetchone()
    return render_template("profile.html", user=user)


@app.route("/update_profile", methods=["POST"])
@login_required
def update_profile():
    try:
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()

        if not name:
            flash("Name is required", "error")
            return redirect("/profile")

        if not email or not validate_email(email):
            flash("Invalid email format", "error")
            return redirect("/profile")

        db = get_db()
        if is_reserved_admin_email(email):
            admin_id = get_unique_admin_id(db)
            if admin_id != session["user_id"]:
                flash("This email is reserved for the system admin account", "error")
                return redirect("/profile")

        existing = db.execute(
            "SELECT id FROM users WHERE email=? AND id!=?", (email, session["user_id"])
        ).fetchone()
        if existing:
            flash("Email already in use", "error")
            return redirect("/profile")

        db.execute("UPDATE users SET name=?, email=? WHERE id=?", (name, email, session["user_id"]))
        db.commit()

        session["user_name"] = name
        flash("Profile updated successfully", "success")
        log_activity(session["user_id"], "profile_updated")
        return redirect("/profile")
    except Exception as e:
        flash("An error occurred", "error")
        logger.error("Profile update error: %s", str(e))
        return redirect("/profile")


@app.route("/transactions")
@login_required
def transactions():
    db = get_db()
    user = db.execute("SELECT name FROM users WHERE id=?", (session["user_id"],)).fetchone()
    tx_rows = db.execute(
        "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC",
        (session["user_id"],),
    ).fetchall()

    return render_template("transactions.html", user=user, transactions=tx_rows)


@app.route("/deposit", methods=["POST"])
@login_required
@rate_limit(max_requests=50)
def deposit():
    try:
        amount = request.form.get("amount", "").strip()
        account_type = normalize_account_type(request.form.get("account_type", "savings"))
        account_column = account_column_for_type(account_type)

        if not amount or not amount.isdigit() or int(amount) <= 0:
            flash("Please enter a valid amount", "error")
            return redirect("/dashboard")

        amount = int(amount)

        if detect_anomaly(session["user_id"], amount, "Deposit"):
            flash("Unusual amount detected, but transaction processed", "warning")

        uid = session["user_id"]

        db = get_db()
        db.execute(f"UPDATE users SET {account_column} = {account_column} + ? WHERE id=?", (amount, uid))
        synchronize_user_total_balance(db, uid)
        db.execute(
            "INSERT INTO transactions (user_id, type, amount, date) VALUES (?, ?, ?, ?)",
            (uid, "Deposit", amount, datetime.now()),
        )
        db.commit()

        flash(f"Rs{amount} deposited to {account_type} account successfully", "success")
        log_activity(uid, "deposit", f"Rs{amount} in {account_type} account")
        return redirect("/dashboard")
    except Exception as e:
        flash("An error occurred during deposit", "error")
        logger.error("Deposit error: %s", str(e))
        return redirect("/dashboard")


@app.route("/withdraw", methods=["POST"])
@login_required
@rate_limit(max_requests=50)
def withdraw():
    try:
        amount = request.form.get("amount", "").strip()
        account_type = normalize_account_type(request.form.get("account_type", "savings"))
        account_column = account_column_for_type(account_type)

        if not amount or not amount.isdigit() or int(amount) <= 0:
            flash("Please enter a valid amount", "error")
            return redirect("/dashboard")

        amount = int(amount)
        uid = session["user_id"]

        db = get_db()
        user = db.execute(
            "SELECT balance, savings_balance, current_balance FROM users WHERE id=?",
            (uid,),
        ).fetchone()
        account_balance = user[account_column]

        if account_balance < amount:
            flash(
                f"Insufficient {account_type} balance! You have Rs{account_balance}",
                "error",
            )
            log_activity(
                uid,
                "withdraw_failed",
                f"Insufficient {account_type} funds - tried Rs{amount}",
            )
            return redirect("/dashboard")

        if detect_anomaly(uid, amount, "Withdraw"):
            flash("Unusual amount detected, but transaction processed", "warning")

        db.execute(f"UPDATE users SET {account_column} = {account_column} - ? WHERE id=?", (amount, uid))
        synchronize_user_total_balance(db, uid)
        db.execute(
            "INSERT INTO transactions (user_id, type, amount, date) VALUES (?, ?, ?, ?)",
            (uid, "Withdraw", amount, datetime.now()),
        )
        db.commit()

        flash(f"Rs{amount} withdrawn from {account_type} account successfully", "success")
        log_activity(uid, "withdraw", f"Rs{amount} from {account_type} account")
        return redirect("/dashboard")
    except Exception as e:
        flash("An error occurred during withdrawal", "error")
        logger.error("Withdraw error: %s", str(e))
        return redirect("/dashboard")


@app.route("/logout")
def logout():
    current_user_id = session.get("user_id")
    if current_user_id:
        log_activity(current_user_id, "logout")
    session.clear()
    flash("Logged out successfully", "success")
    return redirect("/")


# ===== USER FEATURES =====

@app.route("/transfer", methods=["GET", "POST"])
@login_required
@rate_limit(max_requests=20)
def transfer():
    """Transfer money to other users."""
    if request.method == "GET":
        db = get_db()
        users = db.execute(
            "SELECT id, name, email FROM users WHERE id != ? AND is_active=1 ORDER BY name",
            (session["user_id"],),
        ).fetchall()
        return render_template("transfer.html", users=users)

    try:
        recipient_id = request.form.get("recipient_id")
        amount = request.form.get("amount", "").strip()
        source_account_type = normalize_account_type(request.form.get("source_account_type", "savings"))
        source_account_column = account_column_for_type(source_account_type)

        if not amount or not amount.isdigit() or int(amount) <= 0:
            flash("Please enter a valid amount", "error")
            return redirect("/transfer")

        amount = int(amount)
        sender_id = session["user_id"]

        db = get_db()
        sender = db.execute(
            "SELECT balance, savings_balance, current_balance FROM users WHERE id=?",
            (sender_id,),
        ).fetchone()
        recipient = db.execute(
            "SELECT id, name, is_active FROM users WHERE id=?", (recipient_id,)
        ).fetchone()

        if not recipient or not recipient["is_active"]:
            flash("Recipient not found or inactive", "error")
            return redirect("/transfer")

        if sender[source_account_column] < amount:
            flash(
                f"Insufficient {source_account_type} balance! You have Rs{sender[source_account_column]}",
                "error",
            )
            log_activity(
                sender_id,
                "transfer_failed",
                f"Insufficient {source_account_type} funds to {recipient_id}",
            )
            return redirect("/transfer")

        if detect_anomaly(sender_id, amount, "Transfer"):
            flash("Unusual transaction detected. Please verify this transfer.", "warning")

        db.execute(
            f"UPDATE users SET {source_account_column} = {source_account_column} - ? WHERE id=?",
            (amount, sender_id),
        )
        db.execute("UPDATE users SET savings_balance = savings_balance + ? WHERE id=?", (amount, recipient_id))
        synchronize_user_total_balance(db, sender_id)
        synchronize_user_total_balance(db, recipient_id)
        db.execute(
            """
            INSERT INTO transactions (user_id, type, amount, date, recipient_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (sender_id, "Transfer", amount, datetime.now(), recipient_id),
        )
        db.commit()

        flash(f"Rs{amount} transferred to {recipient['name']} successfully!", "success")
        log_activity(
            sender_id,
            "transfer_sent",
            f"Rs{amount} to user {recipient_id} from {source_account_type} account",
        )
        return redirect("/dashboard")
    except Exception as e:
        flash(f"An error occurred during transfer: {str(e)}", "error")
        logger.error("Transfer error: %s", str(e))
        return redirect("/transfer")


@app.route("/loans")
@login_required
def loans():
    """Create and manage user loan accounts."""
    db = get_db()
    user = db.execute(
        "SELECT id, name, balance, savings_balance, current_balance FROM users WHERE id=?",
        (session["user_id"],),
    ).fetchone()

    loans_data = db.execute(
        """
        SELECT *
        FROM loan_accounts
        WHERE user_id=?
        ORDER BY created_at DESC
        """,
        (session["user_id"],),
    ).fetchall()

    return render_template("loans.html", user=user, loans=loans_data)


@app.route("/loans/create", methods=["POST"])
@login_required
@rate_limit(max_requests=20)
def create_loan_account():
    """Create a loan account linked with savings/current account for EMI."""
    try:
        loan_name = request.form.get("loan_name", "").strip()
        principal_raw = request.form.get("principal_amount", "").strip()
        interest_raw = request.form.get("annual_interest_rate", "").strip()
        tenure_raw = request.form.get("tenure_months", "").strip()
        linked_account_type = normalize_account_type(request.form.get("linked_account_type", "savings"))

        if not loan_name:
            flash("Loan name is required", "error")
            return redirect("/loans")

        if not principal_raw.isdigit() or int(principal_raw) <= 0:
            flash("Principal amount must be a positive number", "error")
            return redirect("/loans")

        if not tenure_raw.isdigit() or int(tenure_raw) <= 0:
            flash("Tenure must be a positive number of months", "error")
            return redirect("/loans")

        try:
            annual_interest_rate = float(interest_raw)
        except ValueError:
            flash("Interest rate must be a valid number", "error")
            return redirect("/loans")

        if annual_interest_rate < 0 or annual_interest_rate > 60:
            flash("Interest rate should be between 0 and 60", "error")
            return redirect("/loans")

        principal_amount = int(principal_raw)
        tenure_months = int(tenure_raw)
        monthly_emi = calculate_monthly_emi(principal_amount, annual_interest_rate, tenure_months)
        total_payable = monthly_emi * tenure_months

        db = get_db()
        db.execute(
            """
            INSERT INTO loan_accounts (
                user_id,
                loan_name,
                principal_amount,
                annual_interest_rate,
                tenure_months,
                monthly_emi,
                linked_account_type,
                paid_installments,
                total_paid,
                outstanding_amount,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                loan_name,
                principal_amount,
                annual_interest_rate,
                tenure_months,
                monthly_emi,
                linked_account_type,
                0,
                0,
                total_payable,
                "Active",
                datetime.now().isoformat(),
            ),
        )
        db.commit()

        log_activity(
            session["user_id"],
            "loan_created",
            f"Loan {loan_name} linked to {linked_account_type}, EMI Rs{monthly_emi}",
        )
        flash(
            f"Loan account created. Monthly EMI is Rs{monthly_emi} from {linked_account_type} account.",
            "success",
        )
        return redirect("/loans")
    except Exception as e:
        logger.error("Create loan account error: %s", str(e))
        flash("Could not create loan account", "error")
        return redirect("/loans")


@app.route("/loans/<int:loan_id>/pay-emi", methods=["POST"])
@login_required
@rate_limit(max_requests=40)
def pay_loan_emi(loan_id):
    """Pay one EMI for the selected loan from linked account."""
    try:
        db = get_db()
        loan = db.execute(
            """
            SELECT *
            FROM loan_accounts
            WHERE id=? AND user_id=?
            """,
            (loan_id, session["user_id"]),
        ).fetchone()

        if not loan:
            flash("Loan account not found", "error")
            return redirect("/loans")

        if loan["status"] != "Active":
            flash("This loan is already closed", "warning")
            return redirect("/loans")

        if loan["paid_installments"] >= loan["tenure_months"]:
            flash("All EMIs are already paid", "warning")
            return redirect("/loans")

        account_type = normalize_account_type(loan["linked_account_type"])
        account_column = account_column_for_type(account_type)
        user = db.execute(
            "SELECT savings_balance, current_balance FROM users WHERE id=?",
            (session["user_id"],),
        ).fetchone()

        emi_amount = int(loan["monthly_emi"])
        if user[account_column] < emi_amount:
            flash(
                f"Insufficient {account_type} balance for EMI. Required Rs{emi_amount}, available Rs{user[account_column]}",
                "error",
            )
            return redirect("/loans")

        db.execute(
            f"UPDATE users SET {account_column} = {account_column} - ? WHERE id=?",
            (emi_amount, session["user_id"]),
        )
        synchronize_user_total_balance(db, session["user_id"])

        new_paid_installments = loan["paid_installments"] + 1
        new_total_paid = loan["total_paid"] + emi_amount
        new_outstanding = max(loan["outstanding_amount"] - emi_amount, 0)
        new_status = "Closed" if new_paid_installments >= loan["tenure_months"] else "Active"

        db.execute(
            """
            UPDATE loan_accounts
            SET paid_installments=?, total_paid=?, outstanding_amount=?, status=?
            WHERE id=?
            """,
            (new_paid_installments, new_total_paid, new_outstanding, new_status, loan_id),
        )

        db.execute(
            """
            INSERT INTO loan_emi_payments (loan_id, user_id, amount, paid_from_account_type, paid_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (loan_id, session["user_id"], emi_amount, account_type, datetime.now().isoformat()),
        )

        db.execute(
            """
            INSERT INTO transactions (user_id, type, amount, date, recipient_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session["user_id"], "Loan EMI", emi_amount, datetime.now(), None),
        )
        db.commit()

        log_activity(
            session["user_id"],
            "loan_emi_paid",
            f"Loan {loan_id}, EMI Rs{emi_amount}, account {account_type}",
        )
        flash(
            f"EMI paid successfully from {account_type} account. Remaining outstanding: Rs{new_outstanding}",
            "success",
        )
        return redirect("/loans")
    except Exception as e:
        logger.error("Loan EMI payment error: %s", str(e))
        flash("Could not process EMI payment", "error")
        return redirect("/loans")


@app.route("/budget", methods=["GET", "POST"])
@login_required
def budget():
    """Create and manage budget."""
    db = get_db()

    if request.method == "POST":
        try:
            budget_amount = request.form.get("budget_amount", "").strip()

            if not budget_amount or not budget_amount.isdigit() or int(budget_amount) <= 0:
                flash("Please enter a valid budget amount", "error")
                return redirect("/budget")

            budget_amount = int(budget_amount)

            db.execute(
                """
                INSERT OR REPLACE INTO budgets (user_id, amount, created_at)
                VALUES (?, ?, ?)
                """,
                (session["user_id"], budget_amount, datetime.now().isoformat()),
            )
            db.commit()

            flash(f"Budget set to Rs{budget_amount}", "success")
            log_activity(session["user_id"], "budget_set", f"Rs{budget_amount}")
        except Exception as e:
            flash("Error setting budget", "error")
            logger.error("Budget error: %s", str(e))

    budget_row = db.execute("SELECT * FROM budgets WHERE user_id=?", (session["user_id"],)).fetchone()
    spending = db.execute(
        """
        SELECT SUM(amount) as total FROM transactions
        WHERE user_id=? AND type='Withdraw' AND date > date('now', '-1 month')
        """,
        (session["user_id"],),
    ).fetchone()

    total_spent = spending["total"] or 0 if spending else 0
    remaining = (budget_row["amount"] - total_spent) if budget_row else 0

    return render_template("budget.html", budget=budget_row, total_spent=total_spent, remaining=remaining)


@app.route("/analytics")
@login_required
def analytics():
    """View detailed analytics and reports."""
    db = get_db()

    monthly_data = db.execute(
        """
        SELECT
            strftime('%Y-%m', date) as month,
            SUM(CASE WHEN type='Deposit' THEN amount ELSE 0 END) as deposits,
            SUM(CASE WHEN type='Withdraw' THEN amount ELSE 0 END) as withdraws
        FROM transactions
        WHERE user_id=?
        GROUP BY strftime('%Y-%m', date)
        ORDER BY month DESC
        LIMIT 12
        """,
        (session["user_id"],),
    ).fetchall()

    category_data = db.execute(
        """
        SELECT type, COUNT(*) as count, SUM(amount) as total
        FROM transactions
        WHERE user_id=?
        GROUP BY type
        """,
        (session["user_id"],),
    ).fetchall()

    insights = get_spending_insights(session["user_id"])

    log_activity(session["user_id"], "analytics_view")

    return render_template(
        "analytics.html",
        monthly_data=monthly_data,
        category_data=category_data,
        insights=insights,
    )


@app.route("/export-statement")
@login_required
def export_statement():
    """Export user transactions as CSV."""
    try:
        db = get_db()
        tx_rows = db.execute(
            "SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC",
            (session["user_id"],),
        ).fetchall()

        user = db.execute("SELECT name FROM users WHERE id=?", (session["user_id"],)).fetchone()

        text_output = StringIO(newline="")
        writer = csv.writer(text_output)
        writer.writerow(["ID", "Type", "Amount", "Date", "Balance"])

        for tx in tx_rows:
            writer.writerow([tx["id"], tx["type"], tx["amount"], tx["date"], ""])

        output = BytesIO(text_output.getvalue().encode("utf-8-sig"))
        output.seek(0)

        log_activity(session["user_id"], "statement_exported")

        return send_file(
            output,
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"statement_{user['name']}_{datetime.now().strftime('%Y%m%d')}.csv",
        )
    except Exception as e:
        flash("Error exporting statement", "error")
        logger.error("Export error: %s", str(e))
        return redirect("/dashboard")


@app.route("/api/account-health")
@login_required
def api_account_health():
    """API endpoint for account health score."""
    health_score = predict_account_health(session["user_id"])
    insights = get_spending_insights(session["user_id"])

    return jsonify({"health_score": health_score, "insights": insights})


# ===== ADMIN ROUTES =====

@app.route("/admin")
@require_admin
def admin_landing():
    return redirect("/admin/dashboard")


@app.route("/admin/dashboard")
@require_admin
def admin_dashboard():
    """Admin panel dashboard."""
    db = get_db()
    admin_user = db.execute("SELECT id, name, email FROM users WHERE is_admin=1 LIMIT 1").fetchone()

    stats = {
        "total_users": db.execute("SELECT COUNT(*) as count FROM users").fetchone()["count"],
        "total_transactions": db.execute("SELECT COUNT(*) as count FROM transactions").fetchone()["count"],
        "total_volume": db.execute("SELECT COALESCE(SUM(amount), 0) as total FROM transactions").fetchone()[
            "total"
        ],
        "active_users": db.execute(
            "SELECT COUNT(DISTINCT user_id) as count FROM transactions WHERE date > datetime('now', '-7 days')"
        ).fetchone()["count"],
        "inactive_users": db.execute("SELECT COUNT(*) as count FROM users WHERE is_active=0").fetchone()[
            "count"
        ],
    }

    recent_transactions = db.execute(
        """
        SELECT t.*, u.name, r.name as recipient_name
        FROM transactions t
        JOIN users u ON t.user_id = u.id
        LEFT JOIN users r ON r.id = t.recipient_id
        ORDER BY t.date DESC
        LIMIT 20
        """
    ).fetchall()

    users = db.execute(
        """
        SELECT id, name, email, balance, is_active, created_at
        FROM users
        ORDER BY created_at DESC
        LIMIT 20
        """
    ).fetchall()

    log_activity(session["user_id"], "admin_dashboard_view")

    return render_template(
        "admin_dashboard.html",
        stats=stats,
        recent_transactions=recent_transactions,
        users=users,
        admin_user=admin_user,
    )


@app.route("/admin/users")
@require_admin
def admin_users():
    """Manage users."""
    db = get_db()
    users = db.execute(
        """
        SELECT
            u.id,
            u.name,
            u.email,
            u.balance,
            u.is_admin,
            u.is_active,
            u.created_at,
            (SELECT COUNT(*) FROM transactions t WHERE t.user_id = u.id) as transaction_count,
            (SELECT MAX(timestamp) FROM audit_logs a WHERE a.user_id = u.id) as last_activity
        FROM users u
        ORDER BY u.created_at DESC
        """
    ).fetchall()
    return render_template("admin_users.html", users=users)


@app.route("/admin/user/<int:user_id>/toggle-admin", methods=["POST"])
@require_admin
def admin_toggle_admin(user_id):
    """Keep admin identity unique to the dedicated admin account."""
    flash("Admin privileges are locked to the unique system admin account", "warning")
    return redirect("/admin/users")


@app.route("/admin/user/<int:user_id>/update", methods=["POST"])
@require_admin
def admin_update_user(user_id):
    """Admin can update user profile and balance."""
    try:
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        balance_raw = request.form.get("balance", "").strip()

        if not name:
            flash("Name is required", "error")
            return redirect("/admin/users")

        if not email or not validate_email(email):
            flash("Valid email is required", "error")
            return redirect("/admin/users")

        if not balance_raw.isdigit() or int(balance_raw) < 0:
            flash("Balance must be a non-negative number", "error")
            return redirect("/admin/users")

        db = get_db()
        target = db.execute("SELECT id, is_admin FROM users WHERE id=?", (user_id,)).fetchone()
        if not target:
            flash("User not found", "error")
            return redirect("/admin/users")

        if target["is_admin"] and not is_reserved_admin_email(email):
            flash("Unique admin email cannot be changed", "error")
            return redirect("/admin/users")

        if not target["is_admin"] and is_reserved_admin_email(email):
            flash("This email is reserved for the admin account", "error")
            return redirect("/admin/users")

        existing = db.execute("SELECT id FROM users WHERE email=? AND id!=?", (email, user_id)).fetchone()
        if existing:
            flash("Email already in use", "error")
            return redirect("/admin/users")

        new_total_balance = int(balance_raw)
        existing_balances = db.execute(
            "SELECT current_balance FROM users WHERE id=?",
            (user_id,),
        ).fetchone()
        preserved_current = min(existing_balances["current_balance"], new_total_balance)
        recalculated_savings = new_total_balance - preserved_current

        db.execute(
            """
            UPDATE users
            SET name=?, email=?, balance=?, savings_balance=?, current_balance=?
            WHERE id=?
            """,
            (name, email, new_total_balance, recalculated_savings, preserved_current, user_id),
        )
        db.commit()

        if user_id == session["user_id"]:
            session["user_name"] = name

        log_activity(session["user_id"], "admin_user_updated", f"Updated user {user_id}")
        flash("User details updated", "success")
    except Exception as e:
        logger.error("Admin update user error: %s", str(e))
        flash("Could not update user", "error")

    return redirect("/admin/users")


@app.route("/admin/user/<int:user_id>/toggle-status", methods=["POST"])
@require_admin
def admin_toggle_user_status(user_id):
    """Activate or deactivate a user account."""
    db = get_db()
    user = db.execute("SELECT id, name, is_admin, is_active FROM users WHERE id=?", (user_id,)).fetchone()

    if not user:
        flash("User not found", "error")
        return redirect("/admin/users")

    if user["is_admin"]:
        flash("Unique admin account cannot be deactivated", "error")
        return redirect("/admin/users")

    new_status = 0 if user["is_active"] else 1
    db.execute("UPDATE users SET is_active=? WHERE id=?", (new_status, user_id))
    db.commit()

    state_text = "activated" if new_status else "deactivated"
    log_activity(session["user_id"], "admin_user_status", f"{state_text} user {user_id}")
    flash(f"User {user['name']} {state_text}", "success")
    return redirect("/admin/users")


@app.route("/admin/user/<int:user_id>/reset-password", methods=["POST"])
@require_admin
def admin_reset_user_password(user_id):
    """Reset password for any existing user."""
    new_password = request.form.get("new_password", "").strip()
    if not validate_password(new_password):
        flash("Password must be at least 6 characters", "error")
        return redirect("/admin/users")

    db = get_db()
    user = db.execute("SELECT id, name FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        flash("User not found", "error")
        return redirect("/admin/users")

    db.execute("UPDATE users SET password=? WHERE id=?", (generate_password_hash(new_password), user_id))
    db.commit()

    log_activity(session["user_id"], "admin_password_reset", f"Reset password for user {user_id}")
    flash(f"Password reset for {user['name']}", "success")
    return redirect("/admin/users")


@app.route("/admin/user/<int:user_id>/delete", methods=["POST"])
@require_admin
def admin_delete_user(user_id):
    """Delete user and related records from the system."""
    db = get_db()
    user = db.execute("SELECT id, name, is_admin FROM users WHERE id=?", (user_id,)).fetchone()

    if not user:
        flash("User not found", "error")
        return redirect("/admin/users")

    if user["is_admin"]:
        flash("Unique admin account cannot be deleted", "error")
        return redirect("/admin/users")

    try:
        db.execute("BEGIN")
        db.execute("UPDATE transactions SET recipient_id=NULL WHERE recipient_id=?", (user_id,))
        db.execute("DELETE FROM transactions WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM loan_emi_payments WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM loan_emi_payments WHERE loan_id IN (SELECT id FROM loan_accounts WHERE user_id=?)", (user_id,))
        db.execute("DELETE FROM loan_accounts WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM budgets WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM savings_goals WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM audit_logs WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM users WHERE id=?", (user_id,))
        db.commit()

        log_activity(session["user_id"], "admin_user_deleted", f"Deleted user {user_id}")
        flash(f"User {user['name']} deleted", "success")
    except Exception as e:
        db.rollback()
        logger.error("Admin delete user error: %s", str(e))
        flash("Could not delete user", "error")

    return redirect("/admin/users")


@app.route("/admin/transactions")
@require_admin
def admin_transactions():
    """View all transactions with filtering."""
    db = get_db()
    query = request.args.get("q", "").strip()
    tx_type = request.args.get("type", "all").strip()

    where_clauses = []
    params = []

    if tx_type and tx_type != "all":
        where_clauses.append("t.type = ?")
        params.append(tx_type)

    if query:
        like_query = f"%{query}%"
        where_clauses.append(
            "(u.name LIKE ? OR u.email LIKE ? OR COALESCE(r.name, '') LIKE ? OR COALESCE(r.email, '') LIKE ?)"
        )
        params.extend([like_query, like_query, like_query, like_query])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    transactions = db.execute(
        f"""
        SELECT
            t.id,
            t.type,
            t.amount,
            t.date,
            t.recipient_id,
            u.id as user_id,
            u.name as user_name,
            u.email as user_email,
            r.name as recipient_name,
            r.email as recipient_email
        FROM transactions t
        JOIN users u ON u.id = t.user_id
        LEFT JOIN users r ON r.id = t.recipient_id
        {where_sql}
        ORDER BY t.date DESC
        LIMIT 400
        """,
        params,
    ).fetchall()

    stats = db.execute(
        f"""
        SELECT COUNT(*) as total_count, COALESCE(SUM(t.amount), 0) as total_volume
        FROM transactions t
        JOIN users u ON u.id = t.user_id
        LEFT JOIN users r ON r.id = t.recipient_id
        {where_sql}
        """,
        params,
    ).fetchone()

    tx_types = db.execute("SELECT DISTINCT type FROM transactions ORDER BY type").fetchall()

    return render_template(
        "admin_transactions.html",
        transactions=transactions,
        stats=stats,
        tx_types=tx_types,
        selected_type=tx_type,
        query=query,
    )


@app.route("/admin/export/users")
@require_admin
def admin_export_users():
    """Export all users data as CSV for admin audits."""
    db = get_db()
    users = db.execute(
        """
        SELECT id, name, email, balance, is_admin, is_active, created_at
        FROM users
        ORDER BY created_at DESC
        """
    ).fetchall()

    text_output = StringIO(newline="")
    writer = csv.writer(text_output)
    writer.writerow(["ID", "Name", "Email", "Balance", "Is Admin", "Is Active", "Created At"])
    for user in users:
        writer.writerow(
            [
                user["id"],
                user["name"],
                user["email"],
                user["balance"],
                user["is_admin"],
                user["is_active"],
                user["created_at"],
            ]
        )

    output = BytesIO(text_output.getvalue().encode("utf-8-sig"))
    output.seek(0)

    log_activity(session["user_id"], "admin_export_users")
    return send_file(
        output,
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"admin_users_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
    )


@app.route("/admin/export/transactions")
@require_admin
def admin_export_transactions():
    """Export all transactions as CSV."""
    db = get_db()
    transactions = db.execute(
        """
        SELECT
            t.id,
            u.name as sender_name,
            u.email as sender_email,
            t.type,
            t.amount,
            t.date,
            COALESCE(r.name, '') as recipient_name,
            COALESCE(r.email, '') as recipient_email
        FROM transactions t
        JOIN users u ON u.id = t.user_id
        LEFT JOIN users r ON r.id = t.recipient_id
        ORDER BY t.date DESC
        """
    ).fetchall()

    text_output = StringIO(newline="")
    writer = csv.writer(text_output)
    writer.writerow(["ID", "Sender", "Sender Email", "Type", "Amount", "Date", "Recipient", "Recipient Email"])
    for tx in transactions:
        writer.writerow(
            [
                tx["id"],
                tx["sender_name"],
                tx["sender_email"],
                tx["type"],
                tx["amount"],
                tx["date"],
                tx["recipient_name"],
                tx["recipient_email"],
            ]
        )

    output = BytesIO(text_output.getvalue().encode("utf-8-sig"))
    output.seek(0)

    log_activity(session["user_id"], "admin_export_transactions")
    return send_file(
        output,
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"admin_transactions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
    )


@app.route("/admin/audit-logs")
@require_admin
def admin_audit_logs():
    """View audit logs with filters."""
    db = get_db()
    query = request.args.get("q", "").strip()
    selected_action = request.args.get("action", "all").strip()

    where_clauses = []
    params = []

    if selected_action and selected_action != "all":
        where_clauses.append("a.action = ?")
        params.append(selected_action)

    if query:
        like_query = f"%{query}%"
        where_clauses.append(
            "(COALESCE(u.name, '') LIKE ? OR COALESCE(u.email, '') LIKE ? OR COALESCE(a.details, '') LIKE ?)"
        )
        params.extend([like_query, like_query, like_query])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    logs = db.execute(
        f"""
        SELECT a.*, u.name, u.email
        FROM audit_logs a
        LEFT JOIN users u ON u.id = a.user_id
        {where_sql}
        ORDER BY a.timestamp DESC
        LIMIT 300
        """,
        params,
    ).fetchall()

    actions = db.execute("SELECT DISTINCT action FROM audit_logs ORDER BY action ASC").fetchall()

    return render_template(
        "admin_audit_logs.html",
        logs=logs,
        actions=actions,
        selected_action=selected_action,
        query=query,
    )


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("500.html"), 500


if __name__ == "__main__":
    app.run(debug=True)
