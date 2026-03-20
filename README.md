# BankFlow - Modern Banking System 💰

A secure, professional banking system built with Flask. Perfect for a final year project demonstrating modern web development practices.

## Features

### 🔐 Security Features
- **Password Hashing**: Uses Werkzeug security for encrypted password storage
- **Input Validation**: Email and password validation on all forms
- **Session Management**: Secure user session handling
- **CSRF Protection**: Flash messages for user feedback
- **SQL Injection Prevention**: Parameterized database queries

### 💳 Banking Features
- **User Registration & Login**: Secure account creation and authentication
- **Deposit & Withdraw**: Transfer money with validation
- **Balance Management**: Real-time balance updates
- **Transaction History**: Complete transaction tracking with timestamps
- **Profile Management**: Update user information
- **Statistics Dashboard**: View transaction statistics

### 🎨 UI/UX Features
- **Modern Design**: Professional gradient-based interface
- **Responsive Layout**: Mobile-friendly design
- **Interactive Forms**: User-friendly input validation
- **Navigation**: Easy-to-use navbar and page navigation
- **Flash Messages**: Real-time user feedback with alerts
- **Error Pages**: Custom 404 and 500 error pages

## Project Structure

```
bank-system/
├── app.py                 # Main Flask application
├── models.py              # Database initialization
├── requirements.txt       # Python dependencies
├── static/
│   └── style.css         # Complete styling system
└── templates/
    ├── index.html        # Home page
    ├── login.html        # Login page
    ├── register.html     # Registration page
    ├── dashboard.html    # User dashboard
    ├── profile.html      # Profile management
    ├── transactions.html # Transaction history
    ├── 404.html         # 404 error page
    └── 500.html         # 500 error page
```

## Installation & Setup

### 1. Clone/Download the Project
```bash
cd bank-system
```

### 2. Create Virtual Environment
```bash
python -m venv .venv
.venv\Scripts\activate  # Windows
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Initialize Database
```bash
python models.py
```

### 5. Run the Application
```bash
python app.py
```

The application will be available at `http://localhost:5000`

## Routes (API Endpoints)

### Authentication
- `GET /` - Home page
- `POST /login` - User login
- `POST /register` - Create new account
- `GET /logout` - Logout user

### Dashboard & Banking
- `GET /dashboard` - Main dashboard
- `POST /deposit` - Deposit money
- `POST /withdraw` - Withdraw money
- `GET /transactions` - View all transactions

### Profile
- `GET /profile` - View profile
- `POST /update_profile` - Update profile information

### Error Handling
- `GET /404` - Page not found
- `GET /500` - Server error

## Database Schema

### Users Table
```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    balance INTEGER DEFAULT 0
)
```

### Transactions Table
```sql
CREATE TABLE transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    amount INTEGER NOT NULL,
    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
)
```

## Key Improvements

### Security
✅ Password hashing with Werkzeug
✅ Input validation (email, password length)
✅ SQL injection prevention
✅ Session-based authentication
✅ Secure form handling

### Functionality
✅ User registration and login
✅ Deposit/withdraw with validation
✅ Transaction history tracking
✅ Profile management
✅ Real-time balance updates
✅ Statistics dashboard

### Code Quality
✅ Proper error handling
✅ Flash messages for feedback
✅ Organized project structure
✅ Responsive design
✅ Professional UI/UX

### Frontend
✅ Modern gradient design
✅ Mobile-responsive layout
✅ Interactive forms
✅ Transaction type indicators
✅ Professional typography
✅ Smooth animations

## Technologies Used

- **Backend**: Flask 2.3.3
- **Database**: SQLite3
- **Security**: Werkzeug 2.3.7
- **Frontend**: HTML5, CSS3
- **Features**: Responsive design, gradient UI

## Browser Compatibility

- Chrome (latest)
- Firefox (latest)
- Safari (latest)
- Edge (latest)
- Mobile browsers

## Future Enhancements

- Two-factor authentication (2FA)
- Money transfer between users
- Scheduled transactions
- Transaction categories
- Budget tracking
- Transaction search/filtering
- PDF statement generation
- Admin dashboard
- API rate limiting

## Notes for Final Year Project Evaluation

This project demonstrates:
1. **Secure Coding**: Password hashing, input validation, parameterized queries
2. **Database Design**: Normalized schemas with foreign keys
3. **Modern Web Development**: Flask framework, responsive design
4. **User Experience**: Intuitive interface, professional UI
5. **Error Handling**: Comprehensive exception handling
6. **Best Practices**: Clean code, organized structure, documentation

## License

This project is provided for educational purposes.

## Author

Created as a final year project - Banking System Management

---

**Build with ❤️ for professional banking experience**
