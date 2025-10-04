from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
import atexit
import smtplib
from email.mime.text import MIMEText
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///reminders.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
# Email configuration (for sending reminders via email)
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'your_email@gmail.com'
app.config['MAIL_PASSWORD'] = 'your_password'
# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    reminders = db.relationship('Reminder', backref='user', lazy=True)
class Reminder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    due_date = db.Column(db.DateTime, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    notified = db.Column(db.Boolean, default=False)
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))
# Routes
@app.route('/')
def index():
    return render_template('index.html')
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and user.password == password:  # In real app, use password hashing
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password')
    return render_template('login.html')
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        # Check if username or email exists
        if User.query.filter_by(username=username).first():
            flash('Username already taken')
        elif User.query.filter_by(email=email).first():
            flash('Email already registered')
        else:
            new_user = User(username=username, email=email, password=password)
            db.session.add(new_user)
            db.session.commit()
            flash('Account created successfully! Please login.')
            return redirect(url_for('login'))
    return render_template('signup.html')
@app.route('/dashboard')
@login_required
def dashboard():
    reminders = Reminder.query.filter_by(user_id=current_user.id).all()
    return render_template('dashboard.html', reminders=reminders)
@app.route('/add_reminder', methods=['POST'])
@login_required
def add_reminder():
    title = request.form['title']
    description = request.form['description']
    due_date = datetime.strptime(request.form['due_date'], '%Y-%m-%dT%H:%M')
    new_reminder = Reminder(title=title, description=description, due_date=due_date, user_id=current_user.id)
    db.session.add(new_reminder)
    db.session.commit()
    flash('Reminder added successfully!')
    return redirect(url_for('dashboard'))
@app.route('/delete_reminder/<int:id>')
@login_required
def delete_reminder(id):
    reminder = Reminder.query.get_or_404(id)
    if reminder.user_id != current_user.id:
        flash('You are not authorized to delete this reminder!')
        return redirect(url_for('dashboard'))
    db.session.delete(reminder)
    db.session.commit()
    flash('Reminder deleted successfully!')
    return redirect(url_for('dashboard'))
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))
# Function to send email
def send_email(to, subject, body):
    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From'] = app.config['MAIL_USERNAME']
    msg['To'] = to
    try:
        server = smtplib.SMTP(app.config['MAIL_SERVER'], app.config['MAIL_PORT'])
        server.starttls()
        server.login(app.config['MAIL_USERNAME'], app.config['MAIL_PASSWORD'])
        server.sendmail(app.config['MAIL_USERNAME'], [to], msg.as_string())
        server.quit()
        return True
    except Exception as e:
        print(e)
        return False
# Check reminders and send notifications
def check_reminders():
    with app.app_context():
        now = datetime.now()
        due_reminders = Reminder.query.filter(Reminder.due_date <= now, Reminder.notified == False).all()
        for reminder in due_reminders:
            user = User.query.get(reminder.user_id)
            # Send email notification
            subject = f"Reminder: {reminder.title}"
            body = f"Hi {user.username},\n\nThis is a reminder for: {reminder.title}.\nDescription: {reminder.description}"
            if send_email(user.email, subject, body):
                reminder.notified = True
                db.session.commit()
            # We can also add other notification methods (like SMS) here
# Schedule the job
scheduler = BackgroundScheduler()
scheduler.add_job(func=check_reminders, trigger='interval', minutes=1)
scheduler.start()
# Shut down the scheduler when exiting the app
atexit.register(lambda: scheduler.shutdown())
if __name__ == '__main__':
    db.create_all()
    app.run(debug=True)
