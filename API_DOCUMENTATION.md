# BankFlow API Documentation

**Version**: 2.0
**Base URL**: `http://localhost:5000`
**Authentication**: Flask Session (Cookie-based)

---

## Authentication Endpoints

### Register User
```
POST /register
Content-Type: application/x-www-form-urlencoded

Parameters:
  - name (required): User's full name
  - email (required): Valid email address
  - password (required): Minimum 6 characters
  - confirm_password (required): Must match password

Response:
  - Success: Redirect to /login with success message
  - Error: Redirect to /register_page with error messages

Validation:
  ✓ Email format validation
  ✓ Password strength check
  ✓ Password confirmation match
  ✓ Unique email constraint
  ✓ Rate limited: 10 requests/minute
```

### Login
```
POST /login
Content-Type: application/x-www-form-urlencoded

Parameters:
  - email (required): Registered email
  - password (required): User password

Response:
  - Success: Session created, redirect to /dashboard
  - Error: Messages displayed on /login

Security:
  ✓ Password hashing verification
  ✓ Session management
  ✓ Rate limited: 20 requests/minute
  ✓ Audit logged
```

### Logout
```
GET /logout

Response:
  - Session cleared
  - Redirect to /

Security:
  ✓ Audit logged
```

---

## User Endpoints

### Get Dashboard
```
GET /dashboard
Authentication: Required
Rate Limit: 60 requests/minute

Response:
  - user: User object with balance
  - transactions: Last 10 transactions
  - stats: Monthly statistics
  - insights: AI spending insights
  - health_score: Account health (0-100)
  - budget: User's budget (if set)

Data Returned:
  {
    "user": {
      "id": int,
      "name": string,
      "email": string,
      "balance": int,
      "created_at": timestamp
    },
    "stats": {
      "total_deposits": int,
      "total_withdraws": int,
      "total_transactions": int
    },
    "insights": {
      "total_withdrawal": int,
      "total_deposit": int,
      "recommendation": string,
      "avg_transaction": int
    },
    "health_score": int (0-100)
  }
```

### Get Profile
```
GET /profile
Authentication: Required

Response:
  - user: User information
  - Editable fields: name, email
  - Read-only: balance, email
```

### Update Profile
```
POST /update_profile
Authentication: Required
Content-Type: application/x-www-form-urlencoded

Parameters:
  - name (required): Updated name
  - email (required): Updated email (must be unique)

Response:
  - Success: Profile updated, session updated
  - Error: Messages displayed on /profile

Validation:
  ✓ Email uniqueness check
  ✓ Email format validation
  ✓ Name required validation
  ✓ Audit logged
```

---

## Banking Endpoints

### Deposit Money
```
POST /deposit
Authentication: Required
Rate Limit: 50 requests/minute
Content-Type: application/x-www-form-urlencoded

Parameters:
  - amount (required): Positive integer

Response:
  - Success: Balance updated, transaction recorded
  - Error: Error message displayed

Validation:
  ✓ Positive amount validation
  ✓ Numeric validation
  ✓ Anomaly detection
  ✓ Transaction stored with timestamp
  ✓ Audit logged

Example:
  POST /deposit
  amount=5000
  
  Response: ₹5000 deposited successfully
```

### Withdraw Money
```
POST /withdraw
Authentication: Required
Rate Limit: 50 requests/minute
Content-Type: application/x-www-form-urlencoded

Parameters:
  - amount (required): Positive integer

Response:
  - Success: Balance updated, transaction recorded
  - Error: Error message displayed

Validation:
  ✓ Positive amount validation
  ✓ Sufficient balance check
  ✓ Anomaly detection
  ✓ Transaction stored with timestamp
  ✓ Audit logged

Example:
  POST /withdraw
  amount=2000
  
  Response: ₹2000 withdrawn successfully
              OR
            Insufficient balance! You have ₹1500
```

### Transfer Money
```
GET /transfer
Authentication: Required

Response:
  - List of all users (except current user)
  - Display name and email for selection
```

```
POST /transfer
Authentication: Required
Rate Limit: 20 requests/minute
Content-Type: application/x-www-form-urlencoded

Parameters:
  - recipient_id (required): ID of recipient user
  - amount (required): Positive integer

Response:
  - Success: Money transferred, transactions recorded for both users
  - Error: Error message displayed

Validation:
  ✓ Valid recipient check
  ✓ Sufficient balance check
  ✓ Positive amount validation
  ✓ Anomaly detection
  ✓ Atomic transaction (both succeed or both fail)
  ✓ Audit logged

Example:
  POST /transfer
  recipient_id=2&amount=1000
  
  Response: ₹1000 transferred to John Smith successfully!
```

### Get Transactions
```
GET /transactions
Authentication: Required

Response:
  - Complete transaction history
  - Sorted by date (newest first)
  - Includes: ID, type, amount, timestamp

Data Format:
  [
    {
      "id": int,
      "user_id": int,
      "type": string (Deposit/Withdraw/Transfer),
      "amount": int,
      "date": timestamp,
      "recipient_id": int (nullable)
    },
    ...
  ]
```

### Export Statement
```
GET /export-statement
Authentication: Required

Response:
  - CSV file download
  - Filename: statement_{name}_{date}.csv
  - Columns: ID, Type, Amount, Date, Balance

Content:
  ID,Type,Amount,Date,Balance
  1,Deposit,5000,2026-03-18 10:30:00,
  2,Withdraw,1000,2026-03-18 11:15:00,
  ...

Security:
  ✓ User-specific data only
  ✓ Audit logged
```

---

## Budget Endpoints

### Get Budget
```
GET /budget
Authentication: Required

Response:
  - Current budget (if set)
  - Current month spending
  - Remaining budget
  - Progress percentage

Data:
  {
    "budget": {
      "id": int,
      "amount": int,
      "created_at": timestamp
    },
    "total_spent": int,
    "remaining": int,
    "percentage": float
  }
```

### Set/Update Budget
```
POST /budget
Authentication: Required
Content-Type: application/x-www-form-urlencoded

Parameters:
  - budget_amount (required): Monthly budget in rupees

Response:
  - Success: Budget set/updated
  - Error: Error message displayed

Validation:
  ✓ Positive amount validation
  ✓ Numeric validation
  ✓ Audit logged

Example:
  POST /budget
  budget_amount=50000
  
  Response: Budget set to ₹50000
```

---

## Analytics Endpoints

### Get Analytics
```
GET /analytics
Authentication: Required

Response:
  - Monthly trends (deposits vs withdrawals)
  - Category breakdown (transaction types)
  - AI insights and recommendations
  - Charts data formatted for Chart.js

Data:
  {
    "monthly_data": [
      {
        "month": "2026-03",
        "deposits": int,
        "withdraws": int
      },
      ...
    ],
    "category_data": [
      {
        "type": string,
        "count": int,
        "total": int
      },
      ...
    ],
    "insights": { ... }
  }
```

### Account Health Score API
```
GET /api/account-health
Authentication: Required
Content-Type: application/json

Response:
  {
    "health_score": int (0-100),
    "insights": {
      "recommendation": string,
      "total_deposits": int,
      "total_withdraws": int,
      "avg_transaction": int
    }
  }

Score Breakdown:
  - 80-100: Excellent
  - 60-79: Good
  - 40-59: Average
  - 0-39: New/Inactive
```

---

## Admin Endpoints

### Admin Dashboard
```
GET /admin/dashboard
Authentication: Required (Admin only)

Response:
  - Total users count
  - Total transactions count
  - Total transaction volume
  - Active users (7 days)
  - Recent transactions (20)
  - Recent users (20)

Data:
  {
    "stats": {
      "total_users": int,
      "total_transactions": int,
      "total_volume": int,
      "active_users": int
    },
    "recent_transactions": [...],
    "users": [...]
  }
```

### Manage Users
```
GET /admin/users
Authentication: Required (Admin only)

Response:
  - All users with details
  - Sortable by creation date
  - Admin status visible
```

### Toggle Admin Status
```
POST /admin/user/<user_id>/toggle-admin
Authentication: Required (Admin only)

Parameters:
  - user_id (URL): Target user ID

Response:
  - Success: Admin status toggled
  - Redirect to /admin/users
  
Security:
  ✓ Admin-only access
  ✓ Audit logged
```

### View Audit Logs
```
GET /admin/audit-logs
Authentication: Required (Admin only)

Response:
  - Last 100 audit log entries
  - Sorted by timestamp (newest first)
  - Includes: user ID, action, details, timestamp

Data:
  [
    {
      "id": int,
      "user_id": int,
      "action": string,
      "details": string,
      "timestamp": datetime
    },
    ...
  ]

Tracked Actions:
  - login
  - logout
  - register
  - deposit
  - withdraw
  - transfer_sent
  - transfer_failed
  - profile_updated
  - budget_set
  - statement_exported
  - analytics_view
```

---

## Error Responses

### 400 Bad Request
```json
{
  "error": "Invalid input format",
  "message": "Please enter a valid amount"
}
```

### 401 Unauthorized
```
Redirect to /login
Message: "Please login first"
```

### 403 Forbidden
```
Redirect to /dashboard
Message: "Admin access required"
```

### 404 Not Found
```
Status: 404
Page: 404.html
Message: "Page not found"
```

### 429 Too Many Requests
```json
{
  "error": "Too many requests. Please try again later."
}
```

### 500 Internal Server Error
```
Status: 500
Page: 500.html
Message: "Something went wrong on our end"
```

---

## Rate Limiting

All endpoints have rate limits to prevent abuse:

```
/login: 20 requests/minute (per user)
/register: 10 requests/minute (per user)
/deposit: 50 requests/minute (per user)
/withdraw: 50 requests/minute (per user)
/transfer: 20 requests/minute (per user)
/dashboard: 60 requests/minute (per user)
```

Exceeding limits returns: `429 Too Many Requests`

---

## Session Management

### Session Properties
```
Key: session["user_id"]     -> int (user identifier)
Key: session["user_name"]   -> string (user's name)
Duration: 24 hours (configurable)
Storage: Secure HTTP cookies
```

### Session Timeout
- Default: 24 hours
- Configurable in config.py
- Days until session expires: 1

---

## Data Types

### Amount
- Type: Integer
- Unit: Rupees (₹)
- Valid Range: > 0
- Example: 5000

### Timestamp
- Format: ISO 8601
- Example: "2026-03-18T10:30:00"
- Timezone: Server local

### Health Score
- Type: Integer
- Range: 0-100
- Calculation: Proprietary algorithm
- Updated: Real-time

---

## Example Requests

### Complete Login Flow
```
1. GET / 
   → See registration/login options

2. POST /register
   name=John Doe
   email=john@example.com
   password=secure123
   confirm_password=secure123
   → Account created

3. POST /login
   email=john@example.com
   password=secure123
   → Session created, redirected to dashboard

4. GET /dashboard
   → View balance, transactions, insights, health score

5. POST /deposit
   amount=5000
   → Balance updated to ₹5000

6. GET /transactions
   → View deposit transaction

7. GET /export-statement
   → Download CSV with transaction

8. GET /logout
   → Session cleared
```

---

## Best Practices

### Security
- ✓ Always hash passwords
- ✓ Validate all inputs
- ✓ Use HTTPS in production
- ✓ Change secret key in production
- ✓ Monitor audit logs regularly

### Performance
- ✓ Use rate limiting
- ✓ Index database columns
- ✓ Cache frequently accessed data
- ✓ Optimize queries
- ✓ Use connection pooling

### Reliability
- ✓ Log all activities
- ✓ Handle errors gracefully
- ✓ Validate data integrity
- ✓ Test thoroughly
- ✓ Monitor system health

---

**API Version**: 2.0
**Last Updated**: March 2026
**Status**: Production Ready
