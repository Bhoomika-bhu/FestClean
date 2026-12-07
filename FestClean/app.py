import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from PIL import Image, UnidentifiedImageError

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('FESTCLEAN_SECRET', 'change-this-secret-before-deployment')
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024  # 8 MB; images are processed in memory only
DB_PATH = os.path.join(os.path.dirname(__file__), 'festclean.db')

# AI models load only when the first prediction is requested.
waste_classifier = None
image_validator = None
AI_LOAD_ERROR = None
WASTE_MODEL = 'watersplash/waste-classification'
VALIDATION_MODEL = 'openai/clip-vit-base-patch32'


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('student','admin')),
            created_at TEXT NOT NULL
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            location TEXT NOT NULL,
            details TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Reported',
            assigned_to TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )''')
        admin = conn.execute('SELECT id FROM users WHERE email=?', ('admin@festclean.local',)).fetchone()
        if not admin:
            conn.execute('INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)',
                         ('FestClean Administrator', 'admin@festclean.local',
                          generate_password_hash('FestClean@123'), 'admin', datetime.now().isoformat(timespec='seconds')))


def login_required(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not session.get('user_id'):
                return jsonify({'error': 'Please log in to continue.'}), 401
            if role and session.get('role') != role:
                return jsonify({'error': 'You do not have permission to perform this action.'}), 403
            return fn(*args, **kwargs)
        return wrapped
    return decorator


def load_ai():
    global waste_classifier, image_validator, AI_LOAD_ERROR
    if waste_classifier is not None and image_validator is not None:
        return
    if AI_LOAD_ERROR:
        raise RuntimeError(AI_LOAD_ERROR)
    try:
        import torch
        from transformers import pipeline
        device = 0 if torch.cuda.is_available() else -1
        print('Loading FestClean waste classifier...')
        waste_classifier = pipeline('image-classification', model=WASTE_MODEL, device=device)
        print('Loading image relevance validator (CLIP)...')
        image_validator = pipeline('zero-shot-image-classification', model=VALIDATION_MODEL, device=device)
        print('FestClean AI models loaded.')
    except Exception as exc:
        AI_LOAD_ERROR = f'Could not load AI models: {exc}'
        raise RuntimeError(AI_LOAD_ERROR)


def classify_category(label):
    text = label.lower()
    mapping = [
        (('plastic',), 'Plastic'), (('paper',), 'Paper'),
        (('cardboard',), 'Cardboard'), (('metal',), 'Metal'),
        (('glass',), 'Glass'), (('food',), 'Food Waste'),
        (('organic', 'biological', 'vegetation'), 'Organic Waste'),
        (('trash', 'garbage', 'waste'), 'Mixed Waste')
    ]
    for keys, category in mapping:
        if any(key in text for key in keys):
            return category
    return 'Other / Uncertain'


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json(silent=True) or {}
    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', ''))
    if len(name) < 2 or '@' not in email or len(password) < 8:
        return jsonify({'error': 'Enter a name, valid email and password with at least 8 characters.'}), 400
    try:
        with db() as conn:
            cur = conn.execute('INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)',
                               (name, email, generate_password_hash(password), 'student', datetime.now().isoformat(timespec='seconds')))
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({'error': 'An account with this email already exists.'}), 409
    session.update(user_id=user_id, name=name, email=email, role='student')
    return jsonify({'success': True, 'user': current_user()})


def current_user():
    if not session.get('user_id'):
        return None
    return {key: session.get(key) for key in ('user_id', 'name', 'email', 'role')}


@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get('email', '')).strip().lower()
    password = str(data.get('password', ''))
    with db() as conn:
        user = conn.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    if not user or not check_password_hash(user['password_hash'], password):
        return jsonify({'error': 'Incorrect email or password.'}), 401
    session.clear()
    session.update(user_id=user['id'], name=user['name'], email=user['email'], role=user['role'])
    return jsonify({'success': True, 'user': current_user()})


@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True})


@app.route('/api/me')
def me():
    return jsonify({'user': current_user()})


@app.route('/predict', methods=['POST'])
@login_required('student')
def predict():
    if 'photo' not in request.files or not request.files['photo'].filename:
        return jsonify({'error': 'Choose an image first.'}), 400
    try:
        image = Image.open(request.files['photo'].stream).convert('RGB')
        if image.width < 64 or image.height < 64:
            return jsonify({'error': 'Please upload a clearer image (at least 64 × 64 pixels).'}), 400
        load_ai()
        # CLIP acts as a relevance gate before the specialist waste classifier.
        relevance = image_validator(image, candidate_labels=[
            'a photograph showing discarded waste or rubbish such as plastic, paper, food scraps, glass or metal',
            'a photograph of a clean everyday scene, person, animal, building, vehicle, landscape or other non-waste subject'
        ])
        waste_score = next((x['score'] for x in relevance if 'discarded waste' in x['label']), 0)
        non_waste_score = next((x['score'] for x in relevance if 'clean everyday' in x['label']), 0)
        if waste_score < 0.55 or waste_score <= non_waste_score:
            return jsonify({'success': False, 'is_waste': False,
                            'message': 'This image does not appear to show waste. Please upload a clear photo of waste.'}), 422
        predictions = waste_classifier(image)
        best = predictions[0]
        category = classify_category(best['label'])
        if category == 'Other / Uncertain':
            return jsonify({'success': False, 'is_waste': False,
                            'message': 'The image may contain an object, but its waste category is unclear. Try a closer, clearer photo.'}), 422
        return jsonify({'success': True, 'is_waste': True, 'category': category,
                        'model_label': best['label'], 'confidence': round(float(best['score']) * 100, 2),
                        'validation_score': round(float(waste_score) * 100, 2),
                        'alternatives': [{'category': classify_category(x['label']), 'model_label': x['label'],
                                          'confidence': round(float(x['score']) * 100, 2)} for x in predictions[:3]]})
    except UnidentifiedImageError:
        return jsonify({'error': 'That file is not a valid image. Please choose JPG, PNG or WEBP.'}), 400
    except Exception as exc:
        app.logger.exception('AI prediction failed')
        return jsonify({'error': str(exc)}), 500
    finally:
        # No image is written to disk or stored in the database.
        try:
            image.close()
        except (NameError, AttributeError):
            pass


@app.route('/api/reports', methods=['GET', 'POST'])
@login_required()
def reports():
    if request.method == 'POST':
        if session.get('role') != 'student':
            return jsonify({'error': 'Only student accounts can submit reports.'}), 403
        data = request.get_json(silent=True) or {}
        category = str(data.get('category', '')).strip()
        location = str(data.get('location', '')).strip()
        details = str(data.get('details', '')).strip()[:500]
        allowed = {'Plastic','Paper','Cardboard','Metal','Glass','Food Waste','Organic Waste','Mixed Waste','Other / Uncertain'}
        if category not in allowed or not location:
            return jsonify({'error': 'Select a valid category and campus location.'}), 400
        with db() as conn:
            cur = conn.execute('INSERT INTO reports(user_id,category,location,details,status,created_at) VALUES(?,?,?,?,?,?)',
                               (session['user_id'], category, location, details, 'Reported', datetime.now().isoformat(timespec='seconds')))
            report_id = cur.lastrowid
        return jsonify({'success': True, 'id': report_id})
    with db() as conn:
        if session.get('role') == 'admin':
            rows = conn.execute('''SELECT r.*,u.name AS student_name,u.email AS student_email FROM reports r JOIN users u ON u.id=r.user_id ORDER BY r.id DESC''').fetchall()
        else:
            rows = conn.execute('''SELECT r.*,u.name AS student_name,u.email AS student_email FROM reports r JOIN users u ON u.id=r.user_id WHERE r.user_id=? ORDER BY r.id DESC''', (session['user_id'],)).fetchall()
    return jsonify({'reports': [dict(row) for row in rows]})


@app.route('/api/reports/<int:report_id>', methods=['PATCH'])
@login_required('admin')
def update_report(report_id):
    data = request.get_json(silent=True) or {}
    status = data.get('status')
    assigned_to = str(data.get('assigned_to', '')).strip()[:100]
    if status not in ('Reported', 'Assigned', 'Completed'):
        return jsonify({'error': 'Invalid report status.'}), 400
    if status == 'Assigned' and not assigned_to:
        return jsonify({'error': 'Enter the cleaning staff member or team.'}), 400
    with db() as conn:
        cur = conn.execute('UPDATE reports SET status=?,assigned_to=? WHERE id=?', (status, assigned_to, report_id))
        if cur.rowcount == 0:
            return jsonify({'error': 'Report not found.'}), 404
    return jsonify({'success': True})


@app.errorhandler(413)
def too_large(_error):
    return jsonify({'error': 'Image is too large. Maximum upload size is 8 MB.'}), 413


init_db()

if __name__ == '__main__':
    app.run(debug=False, host='127.0.0.1', port=5000)
