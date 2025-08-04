# app.py (Modified for SQLite)
import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3 # Use sqlite3 instead of pymysql
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY') # Required for sessions and flash messages
app.config['UPLOAD_FOLDER'] = os.getenv('UPLOAD_FOLDER') # Still needed for images
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}
SQLITE_DB_FILE = 'book_app.sqlite' # Define SQLite database file name

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# --- Database Connection Helper (Modified for SQLite) ---
def get_db_connection():
    """Establishes and returns an SQLite database connection."""
    conn = sqlite3.connect(SQLITE_DB_FILE)
    # Configure SQLite to return rows as dictionaries (like PyMySQL's DictCursor)
    conn.row_factory = sqlite3.Row # Access columns by name
    # Enable foreign key support (it's off by default sometimes)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

# Note: With SQLite, you typically close the connection in the same block
# where you opened it, or use `with` statements. The PyMySQL helper `close_db_connection`
# isn't strictly needed in the same way if you manage connections properly per request.
# However, we can keep a simplified version if you open/close explicitly.

def close_db_connection(conn, cursor=None):
    """Closes the database connection and cursor if provided (SQLite)."""
    # Cursor is often not explicitly closed with sqlite3 conn.cursor()
    if conn:
        conn.close()


# --- Helper Functions (Same) ---
def is_logged_in():
    """Checks if a user is logged in."""
    return 'loggedin' in session

def is_admin():
    """Checks if the logged-in user is an admin."""
    return is_logged_in() and session.get('is_admin')

def allowed_file(filename):
    """Checks if a file's extension is allowed."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# --- Decorators (Same) ---
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_logged_in():
            flash('Please login to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_admin():
            flash('You do not have admin privileges.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- Routes (Adjusted for SQLite) ---

@app.route('/')
def index():
    conn = get_db_connection()
    cursor = conn.cursor() # SQLite cursor
    books = []
    try:
        # Adjust syntax if needed, but LIMIT works in both
        cursor.execute("SELECT id, title, author, cover_image FROM books ORDER BY created_at DESC LIMIT 10")
        books = cursor.fetchall()
    except sqlite3.Error as e:
        flash(f"Error fetching books: {e}", "danger")
    finally:
        close_db_connection(conn) # Close connection
    return render_template('index.html', books=books)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if is_logged_in():
        flash('You are already logged in.', 'info')
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            # Check if username or email already exists
            cursor.execute("SELECT * FROM users WHERE username = ? OR email = ?", (username, email))
            existing_user = cursor.fetchone()

            if existing_user:
                flash('Username or email already exists.', 'danger')
            else:
                # SQLite AUTOINCREMENT handles the ID automatically
                # Use NULL for the ID column, or just omit it in the INSERT statement
                # Omitting is cleaner if ID is the first column
                cursor.execute("INSERT INTO users (username, password, email, is_admin) VALUES (?, ?, ?, ?)",
                               (username, hashed_password, email, False)) # False becomes 0 in SQLite INTEGER
                conn.commit()
                flash('Registration successful! You can now log in.', 'success')
                return redirect(url_for('login'))

        except sqlite3.Error as e:
            conn.rollback() # Rollback changes if something goes wrong
            flash(f"An error occurred during registration: {e}", 'danger')
        finally:
            close_db_connection(conn)

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if is_logged_in():
        flash('You are already logged in.', 'info')
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
            user = cursor.fetchone() # Fetchone returns a Row object (like dict)

            if user and check_password_hash(user['password'], password):
                # Create session data
                session['loggedin'] = True
                session['id'] = user['id']
                session['username'] = user['username']
                # user['is_admin'] will be 0 or 1 from SQLite INTEGER, convert to boolean
                session['is_admin'] = bool(user['is_admin'])

                flash('Logged in successfully!', 'success')
                if session['is_admin']: # Use session value
                    return redirect(url_for('admin_dashboard'))
                else:
                    return redirect(url_for('user_profile'))

            else:
                flash('Invalid username or password.', 'danger')

        except sqlite3.Error as e:
             flash(f"An error occurred during login: {e}", 'danger')
        finally:
            close_db_connection(conn)

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    session.pop('loggedin', None)
    session.pop('id', None)
    session.pop('username', None)
    session.pop('is_admin', None)
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))

# --- Admin Routes (Adjusted for SQLite) ---

@app.route('/admin')
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html')

@app.route('/admin/users')
@admin_required
def admin_users():
    conn = get_db_connection()
    cursor = conn.cursor()
    users = []
    try:
        cursor.execute("SELECT id, username, email, is_admin, created_at FROM users")
        users = cursor.fetchall()
    except sqlite3.Error as e:
        flash(f"Error fetching users: {e}", "danger")
    finally:
        close_db_connection(conn)
    return render_template('admin_users.html', users=users)

@app.route('/admin/books')
@admin_required
def admin_books():
    conn = get_db_connection()
    cursor = conn.cursor()
    books = []
    try:
        cursor.execute("SELECT id, title, author, isbn, description, cover_image FROM books")
        books = cursor.fetchall()
    except sqlite3.Error as e:
        flash(f"Error fetching books: {e}", "danger")
    finally:
        close_db_connection(conn)
    return render_template('admin_books.html', books=books)

@app.route('/admin/add_book', methods=['GET', 'POST'])
@admin_required
def admin_add_book():
    if request.method == 'POST':
        title = request.form['title']
        author = request.form['author']
        isbn = request.form.get('isbn')
        description = request.form.get('description')
        cover_image = None

        # Handle file upload (no change needed as it uses Flask config)
        if 'cover_image' in request.files:
            file = request.files['cover_image']
            if file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                # Create unique filename
                # Note: getmtime might not be unique if multiple uploads happen quickly
                # A timestamp or UUID would be better.
                base, ext = os.path.splitext(filename)
                unique_filename = f"{base}_{int(os.time())}{ext}" # Use timestamp
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                try:
                    file.save(filepath)
                    cover_image = os.path.join('uploads/book_covers', unique_filename).replace('\\', '/') # Store relative path
                except Exception as e:
                    flash(f"Error saving file: {e}", "danger")
                    # Decide whether to continue or abort if file save fails
                    cover_image = None # Ensure cover_image is None if save fails

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            # Check if ISBN already exists (if provided)
            if isbn:
                 cursor.execute("SELECT id FROM books WHERE isbn = ?", (isbn,))
                 if cursor.fetchone():
                     flash('A book with this ISBN already exists.', 'danger')
                     return render_template('admin_add_book.html', form_data=request.form)

            # SQLite AUTOINCREMENT handles the ID
            cursor.execute("INSERT INTO books (title, author, isbn, description, cover_image) VALUES (?, ?, ?, ?, ?)",
                           (title, author, isbn, description, cover_image))
            conn.commit()
            flash('Book added successfully!', 'success')
            return redirect(url_for('admin_books'))

        except sqlite3.Error as e:
            conn.rollback()
            # Clean up uploaded file if DB insert fails
            if cover_image and os.path.exists(os.path.join('static', cover_image)):
                 os.remove(os.path.join('static', cover_image))
            flash(f"An error occurred while adding the book: {e}", 'danger')
        finally:
            close_db_connection(conn)

    return render_template('admin_add_book.html')

# --- User Routes (Adjusted for SQLite) ---

@app.route('/user/profile')
@login_required
def user_profile():
    user_id = session['id']
    conn = get_db_connection()
    cursor = conn.cursor()
    user = None
    try:
        cursor.execute("SELECT id, username, email, is_admin, created_at FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        if not user:
             flash("User not found.", "danger")
             return redirect(url_for('logout'))
    except sqlite3.Error as e:
        flash(f"Error fetching profile data: {e}", "danger")
    finally:
        close_db_connection(conn)
    return render_template('user_profile.html', user=user)


@app.route('/user/profile/edit', methods=['GET', 'POST'])
@login_required
def user_edit_profile():
    user_id = session['id']
    conn = get_db_connection()
    cursor = conn.cursor()
    user = None

    # Fetch current user data for GET request or form pre-fill on error
    try:
        cursor.execute("SELECT id, username, email FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        if not user:
            flash("User not found.", "danger")
            return redirect(url_for('logout'))
    except sqlite3.Error as e:
        flash(f"Error fetching profile data: {e}", "danger")
        close_db_connection(conn)
        return redirect(url_for('user_profile'))

    # Close connection used for fetching the initial user data if this is a GET request
    # If it's a POST, we'll need a new connection below if updates happen.
    if request.method == 'GET':
         close_db_connection(conn)
         conn = None # Set conn to None so finally block doesn't close it again

    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        update_fields = []
        update_values = []

        # Check for changes and add to update lists
        # Note: Use the 'user' object fetched earlier for comparison
        if username != user['username']:
            update_fields.append('username = ?') # Use placeholder
            update_values.append(username)
        if email != user['email']:
            update_fields.append('email = ?')    # Use placeholder
            update_values.append(email)

        # Handle password change if provided
        if password:
            if password != confirm_password:
                flash('New passwords do not match.', 'danger')
                 # Return to edit page with potentially new username/email
                return render_template('user_edit_profile.html', user={'id': user_id, 'username': username, 'email': email})

            hashed_password = generate_password_hash(password)
            update_fields.append('password = ?') # Use placeholder
            update_values.append(hashed_password)

        # Only update if there are changes
        if update_fields:
             # Re-open connection for POST request processing
             conn = get_db_connection() # Open new connection
             cursor = conn.cursor()
             try:
                # Check if new username/email conflicts (excluding current user)
                if 'username = ?' in update_fields:
                    cursor.execute("SELECT id FROM users WHERE username = ? AND id != ?", (username, user_id))
                    if cursor.fetchone():
                        flash('Username already exists.', 'danger')
                        return render_template('user_edit_profile.html', user={'id': user_id, 'username': username, 'email': email})

                if 'email = ?' in update_fields:
                     cursor.execute("SELECT id FROM users WHERE email = ? AND id != ?", (email, user_id))
                     if cursor.fetchone():
                        flash('Email already exists.', 'danger')
                        return render_template('user_edit_profile.html', user={'id': user_id, 'username': username, 'email': email})

                # Construct and execute the update query
                query = "UPDATE users SET " + ", ".join(update_fields) + " WHERE id = ?"
                update_values.append(user_id) # Add the user ID to the values list

                cursor.execute(query, tuple(update_values)) # Use tuple for execute() values
                conn.commit()

                # Update session username if changed
                if 'username = ?' in update_fields:
                    session['username'] = username

                flash('Profile updated successfully!', 'success')
                return redirect(url_for('user_profile'))

             except sqlite3.Error as e:
                 conn.rollback()
                 flash(f"An error occurred while updating profile: {e}", 'danger')
                 # Keep the user dictionary updated with attempted changes for form pre-fill
                 # user['username'] = username # These were already updated at the top of POST
                 # user['email'] = email
             finally:
                close_db_connection(conn) # Close the connection used in POST
                conn = None # Set to None to prevent final close
        else:
             # No changes were made
             flash('No changes detected.', 'info')


    # This part is for GET requests or if POST fails validation/DB error
    # 'user' variable holds the data fetched initially or updated after failed POST attempt
    return render_template('user_edit_profile.html', user=user)


# --- Error Handlers (Same) ---
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template('403.html'), 403


# --- Running the App (Same) ---
if __name__ == '__main__':
    # Debug=True allows autoreload and debugging info - REMOVE IN PRODUCTION
    app.run(debug=True)