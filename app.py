from flask import Flask, render_template, request, redirect, url_for, jsonify, abort, session, Response, make_response
from flask_mail import Mail, Message
from models import db, Exam, Admin, ExamResult, BannedIP
from utils import extract_text_from_pdf
from ai_client import generate_questions
from datetime import datetime, timedelta
import os
import threading
from dotenv import load_dotenv
import functools
from io import BytesIO
import requests
from fpdf import FPDF
from fpdf.enums import XPos, YPos
import arabic_reshaper
from bidi.algorithm import get_display
from sqlalchemy import text

load_dotenv()

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///exams_v5.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = 'super_secret_key_for_demo'

# Rate Limiting (Simple In-Memory)
# Format: {ip: [timestamp1, timestamp2, ...]}
request_history = {}
DAILY_LIMIT = 10

# Online Users Tracking
# Format: {ip: {'last_seen': datetime, 'page': str}}
online_users = {}

def check_rate_limit():
    ip = request.remote_addr
    now = datetime.now()
    
    if ip not in request_history:
        request_history[ip] = []
    
    # Clean old requests
    request_history[ip] = [t for t in request_history[ip] if t > now - timedelta(days=1)]
    
    if len(request_history[ip]) >= DAILY_LIMIT:
        return False
    
    request_history[ip].append(now)
    return True

# Mail Config
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'True') == 'True'
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER')

mail = Mail(app)
db.init_app(app)

with app.app_context():
    db.create_all()
    
    # Migration: Add 'name' column to Exam if not exists
    try:
        with db.engine.connect() as conn:
            conn.execute(text("ALTER TABLE exam ADD COLUMN name VARCHAR(100)"))
            conn.commit()
            print("Added 'name' column to Exam table.")
    except Exception as e:
        # Column likely exists
        pass

    # Create default admin if not exists
    if not Admin.query.filter_by(username='admin').first():
        default_admin = Admin(username='admin')
        default_admin.set_password('admin123')
        db.session.add(default_admin)
        db.session.commit()

@app.before_request
def before_request_handler():
    # 1. Check Banned IPs
    ip = request.remote_addr
    banned = BannedIP.query.filter_by(ip_address=ip).first()
    if banned:
        return "Your IP has been banned from accessing this service.", 403
    
    # 2. Track Online Users
    # Clean up old entries first (older than 5 mins)
    now = datetime.utcnow()
    to_remove = [k for k, v in online_users.items() if (now - v['last_seen']).total_seconds() > 300]
    for k in to_remove:
        del online_users[k]
    
    online_users[ip] = {
        'last_seen': now,
        'page': request.path
    }

def login_required(f):
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_id' not in session:
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

def async_generate_exam(app, exam_id, text_content, num_questions, language, difficulty, host_url):
    with app.app_context():
        exam = db.session.get(Exam, exam_id)
        if not exam:
            return
            
        try:
            result = generate_questions(text_content, num_questions, language, difficulty)
            
            # Handle new format (dict) or old format (list)
            if isinstance(result, dict):
                questions = result.get('questions', [])
                exam_name = result.get('name', 'exam-Generated')
            else:
                questions = result
                exam_name = 'exam-Generated'

            exam.set_questions(questions)
            exam.name = exam_name
            db.session.commit()
            
            # Send Email
            if exam.user_email:
                # Use test_request_context to allow url_for to work in background thread
                with app.test_request_context(base_url=host_url):
                    exam_url = url_for('take_exam', exam_id=exam.id, _external=True)
                    msg = Message("Your AI Exam is Ready!", recipients=[exam.user_email])
                    msg.body = f"Your exam has been generated successfully.\n\nClick here to take it: {exam_url}\n\nGood luck!"
                    msg.html = f"""
                    <div style="font-family: sans-serif; padding: 20px; background: #f5f5f5; border-radius: 10px;">
                        <h2 style="color: #0070f3;">Your AI Exam is Ready!</h2>
                        <p>You requested an exam generation. It's now ready for you.</p>
                        <a href="{exam_url}" style="display: inline-block; padding: 12px 24px; background: #0070f3; color: white; text-decoration: none; border-radius: 5px; font-weight: bold;">Take Exam Now</a>
                        <p style="margin-top: 20px; font-size: 12px; color: #666;">This link expires in 24 hours.</p>
                    </div>
                    """
                    try:
                        mail.send(msg)
                    except Exception as e:
                        print(f"Failed to send email: {e}")
                    
        except Exception as e:
            print(f"Generation failed: {e}")
            exam.status = 'failed'
            db.session.commit()

def cleanup_old_exams():
    # Remove exams older than 24 hours
    expiration_time = datetime.utcnow() - timedelta(hours=24)
    old_exams = Exam.query.filter(Exam.created_at < expiration_time).all()
    for exam in old_exams:
        db.session.delete(exam)
    db.session.commit()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/generate', methods=['POST'])
def generate():
    if not check_rate_limit():
        return jsonify({"error": "Daily limit reached (10 exams/day)."}), 429

    cleanup_old_exams() # Run cleanup on generation
    
    text_content = ""
    
    if 'pdf_file' in request.files and request.files['pdf_file'].filename != '':
        file = request.files['pdf_file']
        
        # Size Limit (e.g., 10MB)
        file.seek(0, os.SEEK_END)
        size = file.tell()
        file.seek(0)
        if size > 10 * 1024 * 1024:
             return jsonify({"error": "File too large. Max 10MB."}), 400

        text_content = extract_text_from_pdf(file)
        
        # Check if PDF is image-based (empty text but valid PDF)
        if not text_content.strip():
             return jsonify({"error": "This PDF appears to be image-based (scanned). Please use a text-based PDF or convert it using an OCR tool first."}), 400
             
    elif 'text_input' in request.form and request.form['text_input'].strip() != '':
        text_content = request.form['text_input']
    
    if not text_content:
        return jsonify({"error": "No content provided"}), 400
        
    # Text Limit
    if len(text_content) > 100000:
         return jsonify({"error": "Text content too long. Max 100,000 characters."}), 400

    try:
        num_questions = int(request.form.get('num_questions', 5))
        if num_questions > 40: num_questions = 40
    except ValueError:
        num_questions = 5
    
    user_email = request.form.get('email')
    language = request.form.get('language', 'english')
    difficulty = request.form.get('difficulty', 'medium')
    
    # Create pending exam
    new_exam = Exam()
    new_exam.user_email = user_email
    new_exam.language = language
    new_exam.difficulty = difficulty
    new_exam.creator_ip = request.remote_addr
    db.session.add(new_exam)
    db.session.commit()
    
    # Start background task
    host_url = request.host_url # Capture host url from current request
    thread = threading.Thread(target=async_generate_exam, args=(app, new_exam.id, text_content, num_questions, language, difficulty, host_url))
    thread.start()
    
    return jsonify({
        "redirect_url": url_for('take_exam', exam_id=new_exam.id),
        "message": "Generation started! We'll email you when it's ready."
    })

@app.route('/exam/<exam_id>')
def take_exam(exam_id):
    cleanup_old_exams()
    exam = db.session.get(Exam, exam_id)
    if not exam:
        return render_template('404.html'), 404
    
    if exam.status == 'pending':
        return render_template('loading.html', exam=exam)
    elif exam.status == 'failed':
        return render_template('error.html', message="Exam generation failed. Please try again.")
        
    return render_template('exam.html', exam=exam, questions=exam.get_questions())

@app.route('/exam/<exam_id>/status')
def exam_status(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam:
        return jsonify({"status": "unknown"}), 404
    return jsonify({"status": exam.status})

@app.route('/submit/<exam_id>', methods=['POST'])
def submit_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam:
        abort(404)
    questions = exam.get_questions()
    user_answers = request.json.get('answers', {})
    
    score = 0
    results = []
    
    for i, q in enumerate(questions):
        user_choice = int(user_answers.get(str(i), -1))
        correct_choice = q['correct_index']
        is_correct = (user_choice == correct_choice)
        if is_correct:
            score += 1
            
        results.append({
            "question": q['question'],
            "options": q['options'],
            "user_choice": user_choice,
            "correct_choice": correct_choice,
            "is_correct": is_correct
        })
    
    # Save Result
    result = ExamResult(
        exam_id=exam.id,
        score=score,
        total_questions=len(questions),
        ip_address=request.remote_addr,
        time_taken=request.json.get('time_taken', 0)
    )
    db.session.add(result)
    db.session.commit()
        
    return jsonify({
        "score": score,
        "total": len(questions),
        "results": results
    })

def download_font():
    font_path = os.path.join('static', 'fonts', 'Vazirmatn-Regular.ttf')
    # Check if file exists and is not empty (less than 1KB is suspicious)
    if not os.path.exists(font_path) or os.path.getsize(font_path) < 1024:
        try:
            os.makedirs(os.path.dirname(font_path), exist_ok=True)
            # Using a more reliable raw URL
            url = "https://raw.githubusercontent.com/rastikerdar/vazirmatn/master/fonts/ttf/Vazirmatn-Regular.ttf"
            print(f"Downloading font from {url}...")
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            with open(font_path, 'wb') as f:
                f.write(response.content)
            print(f"Font downloaded successfully. Size: {len(response.content)} bytes")
        except Exception as e:
            print(f"Error downloading font: {e}")
            # Remove empty file if created
            if os.path.exists(font_path):
                os.remove(font_path)

import qrcode
import tempfile

# ... imports ...

class PDF(FPDF):
    def __init__(self, font_available=False):
        super().__init__()
        self.font_available = font_available

    def header(self):
        # Background Pattern (Light Grey Dots)
        self.set_fill_color(245, 245, 245)
        self.rect(0, 0, 210, 297, 'F')
        
        font = 'Vazirmatn' if self.font_available else 'Helvetica'
        try:
            self.set_font(font, '', 10)
        except:
            self.set_font('Helvetica', '', 10)
            
        self.cell(0, 10, 'AI Exam Generator', 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C')
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        font = 'Vazirmatn' if self.font_available else 'Helvetica'
        try:
            self.set_font(font, '', 8)
        except:
            self.set_font('Helvetica', '', 8)
            
        self.cell(0, 10, f'Page {self.page_no()}/{{nb}}', 0, new_x=XPos.RIGHT, new_y=YPos.TOP, align='C')

@app.route('/exam/<exam_id>/export/pdf')
def export_pdf(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam:
        abort(404)
    
    # Ensure font exists
    download_font()
    font_path = os.path.join('static', 'fonts', 'Vazirmatn-Regular.ttf')
    font_available = False
    
    if os.path.exists(font_path) and os.path.getsize(font_path) > 1024:
        font_available = True

    pdf = PDF(font_available=font_available)
    
    # Add Font
    if font_available:
        try:
            pdf.add_font('Vazirmatn', '', font_path)
            # Only enable text shaping for Persian if needed, but since we use manual reshaping,
            # we should keep it disabled to avoid conflicts.
            # For other languages, standard rendering is safer.
            pdf.set_text_shaping(False) 
        except Exception as e:
            print(f"Font error: {e}")
            font_available = False
            pdf.font_available = False

    pdf.add_page()
    
    try:
        # Use Vazirmatn for Persian, but maybe Helvetica for English if available?
        # Actually Vazirmatn is fine for English too, but let's be safe.
        if font_available:
            pdf.set_font('Vazirmatn', '', 12)
        else:
            pdf.set_font('Helvetica', '', 12)
    except Exception as e:
        print(f"Set font error: {e}")
        pdf.set_font('Helvetica', '', 12)

    # QR Code Generation
    qr_img_path = None
    try:
        qr = qrcode.QRCode(box_size=10, border=4)
        exam_url = url_for('take_exam', exam_id=exam.id, _external=True)
        qr.add_data(exam_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as tmp:
            img.save(tmp.name)
            qr_img_path = tmp.name
            
        # Add QR to top right
        pdf.image(qr_img_path, x=170, y=10, w=30)
    except Exception as e:
        print(f"QR Code error: {e}")

    # Title
    pdf.set_font_size(16)
    title_text = f'Exam: {exam.name}' if exam.name else f'Exam #{exam.id}'
    if exam.language == 'persian':
        try:
            title_text = get_display(arabic_reshaper.reshape(title_text))
        except:
            pass
    pdf.cell(0, 10, title_text, 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C')
    
    pdf.set_font_size(10)
    meta_text = f'Date: {exam.created_at.strftime("%Y-%m-%d")} | Language: {exam.language} | Difficulty: {exam.difficulty}'
    pdf.cell(0, 10, meta_text, 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C')
    pdf.ln(10)

    questions = exam.get_questions()
    
    for i, q in enumerate(questions):
        question_text = q['question']
        options = q['options']
        
        is_persian = exam.language == 'persian'
        align = 'R' if is_persian else 'L'
        
        # Manual Reshaping Logic
        if is_persian:
            try:
                reshaped_text = arabic_reshaper.reshape(question_text)
                question_text = get_display(reshaped_text)
            except Exception as e:
                print(f"Reshaping error: {e}")

        # Question
        pdf.set_font_size(12)
        
        try:
            full_q = f"Q{i+1}: {question_text}"
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 10, full_q, border=0, align=align, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            
        except Exception as e:
            print(f"Error rendering question: {e}")
            pdf.set_x(pdf.l_margin)
            pdf.cell(0, 10, "Error rendering question", 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align=align)
        
        # Options
        pdf.set_font_size(11)
        for j, opt in enumerate(options):
            letter = ['A', 'B', 'C', 'D'][j]
            
            opt_text = f"{letter}. {opt}"
            if is_persian:
                 try:
                    reshaped_opt = arabic_reshaper.reshape(opt)
                    display_opt = get_display(reshaped_opt)
                    opt_text = f"{letter}. {display_opt}"
                 except:
                    pass

            try:
                # Ensure LTR languages don't get messed up by any residual state
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 8, opt_text, border=0, align=align, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            except Exception as e:
                print(f"Error rendering option: {e}")
                # Fallback for overflow or other errors
                pdf.set_x(pdf.l_margin)
                pdf.cell(0, 8, opt_text[:50] + "...", 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align=align)
        
        pdf.ln(5)
    
    # Cleanup QR
    if qr_img_path and os.path.exists(qr_img_path):
        try:
            os.remove(qr_img_path)
        except:
            pass
            
    # Answer Key
    pdf.add_page()
    pdf.set_font_size(14)
    pdf.cell(0, 10, "Answer Key 🔑", 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C')
    pdf.ln(5)
    pdf.set_font_size(11)
    
    for i, q in enumerate(questions):
        correct_idx = q.get('correct_index', 0)
        correct_letter = ['A', 'B', 'C', 'D'][correct_idx]
        pdf.cell(0, 8, f"Q{i+1}: {correct_letter} ✅", 0, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L')

    filename = f"{exam.name}.pdf" if exam.name else f"exam_{exam.id}.pdf"
    filename = "".join([c for c in filename if c.isalpha() or c.isdigit() or c in (' ', '-', '_', '.')]).strip()
    
    return Response(
        bytes(pdf.output()),
        mimetype='application/pdf',
        headers={"Content-disposition": f"attachment; filename={filename}"}
    )

@app.route('/exam/<exam_id>/export/md')
def export_md(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam:
        abort(404)
    
    questions = exam.get_questions()
    title = f"Exam: {exam.name}" if exam.name else f"Exam {exam.id}"
    md_content = f"# {title}\n\n"
    md_content += f"**Date:** {exam.created_at.strftime('%Y-%m-%d')} | **Language:** {exam.language} | **Difficulty:** {exam.difficulty}\n\n"
    
    for i, q in enumerate(questions):
        md_content += f"## Q{i+1}: {q['question']}\n"
        for j, opt in enumerate(q['options']):
            letter = ['A', 'B', 'C', 'D'][j]
            md_content += f"- **{letter}**: {opt}\n"
        md_content += "\n"
    
    md_content += "\n# Answer Key\n\n"
    for i, q in enumerate(questions):
        correct_idx = q.get('correct_index', 0)
        correct_letter = ['A', 'B', 'C', 'D'][correct_idx]
        md_content += f"- **Q{i+1}**: {correct_letter}\n"

    filename = f"{exam.name}.md" if exam.name else f"exam_{exam.id}.md"
    filename = "".join([c for c in filename if c.isalpha() or c.isdigit() or c in (' ', '-', '_', '.')]).strip()

    return Response(
        md_content,
        mimetype="text/markdown",
        headers={"Content-disposition": f"attachment; filename={filename}"}
    )

# Admin Routes
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        admin = Admin.query.filter_by(username=username).first()
        if admin and admin.check_password(password):
            session['admin_id'] = admin.id
            return redirect(url_for('admin_dashboard'))
        return render_template('admin/login.html', error="Invalid credentials")
    return render_template('admin/login.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_id', None)
    return redirect(url_for('admin_login'))

@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    return redirect(url_for('admin_exams'))

@app.route('/admin/exams')
@login_required
def admin_exams():
    exams = Exam.query.order_by(Exam.created_at.desc()).all()
    return render_template('admin/exams.html', exams=exams)

@app.route('/admin/admins')
@login_required
def admin_admins():
    admins = Admin.query.all()
    return render_template('admin/admins.html', admins=admins)

@app.route('/admin/stats/<exam_id>')
@login_required
def admin_exam_stats(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam:
        return "Exam not found", 404
    results = ExamResult.query.filter_by(exam_id=exam_id).order_by(ExamResult.completed_at.desc()).all()
    return render_template('admin/stats.html', exam=exam, results=results)

@app.route('/admin/create_admin', methods=['POST'])
@login_required
def create_admin():
    username = request.form['username']
    password = request.form['password']
    if Admin.query.filter_by(username=username).first():
        return "Username already exists", 400
    new_admin = Admin(username=username)
    new_admin.set_password(password)
    db.session.add(new_admin)
    db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete_exam/<exam_id>')
@login_required
def delete_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if exam:
        db.session.delete(exam)
        db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/banned_ips', methods=['GET', 'POST'])
@login_required
def admin_banned_ips():
    if request.method == 'POST':
        ip = request.form['ip']
        reason = request.form.get('reason', 'Banned by admin')
        if not BannedIP.query.filter_by(ip_address=ip).first():
            banned = BannedIP(ip_address=ip, reason=reason)
            db.session.add(banned)
            db.session.commit()
    
    banned_ips = BannedIP.query.order_by(BannedIP.banned_at.desc()).all()
    return render_template('admin/banned_ips.html', banned_ips=banned_ips)

@app.route('/admin/unban_ip/<int:id>')
@login_required
def unban_ip(id):
    banned = db.session.get(BannedIP, id)
    if banned:
        db.session.delete(banned)
        db.session.commit()
    return redirect(url_for('admin_banned_ips'))

@app.route('/admin/online_users')
@login_required
def admin_online_users():
    # Convert online_users dict to list for template
    users_list = []
    now = datetime.utcnow()
    # Filter and format
    active_ips = [ip for ip, data in online_users.items() if (now - data['last_seen']).total_seconds() < 300]
    
    for ip in active_ips:
        data = online_users[ip]
        users_list.append({
            'ip': ip,
            'last_seen': data['last_seen'],
            'page': data['page'],
            'status': 'Making Exam' if 'generate' in data['page'] or 'exam' in data['page'] else 'Browsing'
        })
    return render_template('admin/online_users.html', users=users_list)

if __name__ == '__main__':
    app.run(debug=True)
