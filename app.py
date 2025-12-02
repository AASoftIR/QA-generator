from flask import Flask, render_template, request, redirect, url_for, jsonify, abort
from flask_mail import Mail, Message
from models import db, Exam
from utils import extract_text_from_pdf
from ai_client import generate_questions
from datetime import datetime, timedelta
import os
import threading
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///exams_v2.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = 'super_secret_key_for_demo'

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

def async_generate_exam(app, exam_id, text_content, num_questions, host_url):
    with app.app_context():
        exam = db.session.get(Exam, exam_id)
        if not exam:
            return
            
        try:
            questions = generate_questions(text_content, num_questions)
            exam.set_questions(questions)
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
    cleanup_old_exams() # Run cleanup on generation
    
    text_content = ""
    
    if 'pdf_file' in request.files and request.files['pdf_file'].filename != '':
        file = request.files['pdf_file']
        text_content = extract_text_from_pdf(file)
    elif 'text_input' in request.form and request.form['text_input'].strip() != '':
        text_content = request.form['text_input']
    
    if not text_content:
        return jsonify({"error": "No content provided"}), 400
        
    try:
        num_questions = int(request.form.get('num_questions', 5))
    except ValueError:
        num_questions = 5
    
    user_email = request.form.get('email')
    
    # Create pending exam
    new_exam = Exam()
    new_exam.user_email = user_email
    db.session.add(new_exam)
    db.session.commit()
    
    # Start background task
    host_url = request.host_url # Capture host url from current request
    thread = threading.Thread(target=async_generate_exam, args=(app, new_exam.id, text_content, num_questions, host_url))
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
        
    return jsonify({
        "score": score,
        "total": len(questions),
        "results": results
    })

if __name__ == '__main__':
    app.run(debug=True)
