from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from datetime import datetime, timedelta
import json, os
import ollama
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'astranova-secret-2025')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///astranova.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
CORS(app)

# ─────────────────────────────────────────────
# MODELS
# ─────────────────────────────────────────────

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    first_name = db.Column(db.String(80))
    last_name = db.Column(db.String(80))
    # Education
    university = db.Column(db.String(200))
    faculty = db.Column(db.String(150))        # e.g. "Faculty of Engineering"
    field_of_study = db.Column(db.String(100)) # e.g. "Computer Science"
    degree = db.Column(db.String(50))          # Bachelor / Master / PhD
    year_of_study = db.Column(db.String(20))
    gpa = db.Column(db.Float)
    weekly_hours = db.Column(db.String(20))
    # Path
    path_type = db.Column(db.String(20))       # 'focused' | 'explorer'
    target_role = db.Column(db.String(150))
    target_industry = db.Column(db.String(100))
    # Personality
    personality_type = db.Column(db.String(50))
    personality_traits = db.Column(db.Text, default='[]')
    habit_score = db.Column(db.Text, default='{}')  # JSON: {focus, consistency, curiosity}
    # Gamification
    xp = db.Column(db.Integer, default=0)
    level = db.Column(db.Integer, default=1)
    streak = db.Column(db.Integer, default=0)
    avatar = db.Column(db.String(10), default='🧙‍♀️')
    badges = db.Column(db.Text, default='[]')
    # Status
    is_premium = db.Column(db.Boolean, default=False)
    onboarding_step = db.Column(db.Integer, default=0)  # 0-6
    onboarding_completed = db.Column(db.Boolean, default=False)
    # CV & LinkedIn
    cv_data = db.Column(db.Text, default='{}')
    linkedin_token = db.Column(db.String(500))
    # Relationships
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    roadmap_nodes = db.relationship('RoadmapNode', backref='user', lazy=True)
    skills = db.relationship('UserSkill', backref='user', lazy=True)
    notifications = db.relationship('Notification', backref='user', lazy=True)


class RoadmapNode(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200))
    description = db.Column(db.Text)
    category = db.Column(db.String(50))  # 'career' | 'academic' | 'soft'
    status = db.Column(db.String(20), default='locked')
    order_index = db.Column(db.Integer)
    xp_reward = db.Column(db.Integer, default=100)
    resources = db.Column(db.Text, default='[]')
    skills_list = db.Column(db.Text, default='[]')
    progress = db.Column(db.Integer, default=0)
    test_score = db.Column(db.Integer)
    completed_at = db.Column(db.DateTime)
    difficulty = db.Column(db.String(20), default='medium')
    planet_type = db.Column(db.String(30), default='rocky')  # visual style


class AcademicPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    subject = db.Column(db.String(150))
    importance = db.Column(db.String(20))   # critical / high / medium / low
    career_relevance = db.Column(db.Text)
    study_tips = db.Column(db.Text)
    weight_in_degree = db.Column(db.Float)
    ai_recommendation = db.Column(db.Text)


class UserSkill(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100))
    level = db.Column(db.String(20), default='beginner')
    score = db.Column(db.Integer, default=0)
    verified = db.Column(db.Boolean, default=False)
    certified = db.Column(db.Boolean, default=False)
    certification_name = db.Column(db.String(200))
    added_at = db.Column(db.DateTime, default=datetime.utcnow)


class Opportunity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200))
    company = db.Column(db.String(100))
    location = db.Column(db.String(100))
    type = db.Column(db.String(50))
    required_skills = db.Column(db.Text, default='[]')
    is_premium = db.Column(db.Boolean, default=False)
    url = db.Column(db.String(500))
    salary = db.Column(db.String(100))
    posted_at = db.Column(db.DateTime, default=datetime.utcnow)


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    type = db.Column(db.String(50))
    title = db.Column(db.String(200))
    message = db.Column(db.Text)
    read = db.Column(db.Boolean, default=False)
    is_premium = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class WeeklyMeeting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    scheduled_at = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='pending')
    trigger_reason = db.Column(db.String(200))
    notes = db.Column(db.Text)


class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    role = db.Column(db.String(10))
    content = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ─────────────────────────────────────────────
# AUTH
# ─────────────────────────────────────────────

@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json()
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'error': 'Email already registered'}), 409
    pw = bcrypt.generate_password_hash(data['password']).decode('utf-8')
    user = User(email=data['email'], password_hash=pw,
                first_name=data.get('first_name',''), last_name=data.get('last_name',''))
    db.session.add(user)
    db.session.commit()
    session['user_id'] = user.id
    return jsonify({'success': True, 'redirect': '/onboarding'}), 201


@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    user = User.query.filter_by(email=data['email']).first()
    if not user or not bcrypt.check_password_hash(user.password_hash, data['password']):
        return jsonify({'error': 'Invalid credentials'}), 401
    session['user_id'] = user.id
    dest = '/dashboard' if user.onboarding_completed else '/onboarding'
    return jsonify({'success': True, 'redirect': dest, 'user': _user_dict(user)})


@app.route('/api/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True})


# ─────────────────────────────────────────────
# ONBOARDING (6 steps)
# ─────────────────────────────────────────────

@app.route('/api/onboarding/step', methods=['POST'])
def onboarding_step():
    """Universal onboarding step handler."""
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    data = request.get_json()
    step = data.get('step')
    xp_earned = 0

    if step == 1:  # Basic profile
        user.first_name = data.get('first_name', user.first_name)
        user.last_name = data.get('last_name', user.last_name)
        user.avatar = data.get('avatar', user.avatar)
        xp_earned = 30

    elif step == 2:  # Education details
        user.university = data.get('university')
        user.faculty = data.get('faculty')
        user.field_of_study = data.get('field_of_study')
        user.degree = data.get('degree')
        user.year_of_study = data.get('year_of_study')
        gpa_val = data.get('gpa')
        user.gpa = float(gpa_val) if gpa_val else None
        user.weekly_hours = data.get('weekly_hours')
        xp_earned = 50

    elif step == 3:  # Habit & personality quiz
        user.personality_type = data.get('personality_type')
        user.personality_traits = json.dumps(data.get('traits', []))
        user.habit_score = json.dumps(data.get('habit_scores', {}))
        xp_earned = 150

    elif step == 4:  # Skills self-assessment
        for skill_data in data.get('skills', []):
            existing = UserSkill.query.filter_by(
                user_id=user.id, name=skill_data['name']).first()
            if existing:
                existing.level = skill_data['level']
                existing.score = skill_data.get('score', 50)
            else:
                s = UserSkill(user_id=user.id, name=skill_data['name'],
                              level=skill_data['level'], score=skill_data.get('score', 50))
                db.session.add(s)
        xp_earned = 80

    elif step == 5:  # Path choice
        user.path_type = data.get('path_type')
        user.target_role = data.get('target_role', '')
        user.target_industry = data.get('target_industry', '')
        xp_earned = 50

    elif step == 6:  # Finalize — generate everything
        _generate_roadmap(user)
        _generate_academic_plan(user)
        user.onboarding_completed = True
        xp_earned = 200
        # Welcome notification
        n = Notification(user_id=user.id, type='achievement',
            title='🚀 Welcome to ASTRANOVA!',
            message=f'Your personalized roadmap is ready, {user.first_name}! Start your first mission.')
        db.session.add(n)

    user.xp += xp_earned
    user.level = max(1, user.xp // 500 + 1)
    user.onboarding_step = step
    db.session.commit()
    return jsonify({'success': True, 'xp': user.xp, 'xp_earned': xp_earned,
                    'redirect': '/dashboard' if step == 6 else None})


@app.route('/api/onboarding/career-analysis', methods=['POST'])
def career_analysis():
    """For 'explorer' users: AI job market analysis based on profile."""
    data = request.get_json() or {}
    
    class DummyUser:
        def __init__(self, field_of_study, personality_type):
            self.field_of_study = field_of_study
            self.personality_type = personality_type
    
    # Check if session user exists for additional context, otherwise use dummy user
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
        user.field_of_study = data.get('field_of_study', user.field_of_study)
        user.personality_type = data.get('personality_type', user.personality_type)
        analysis = _generate_career_analysis(user)
    else:
        dummy = DummyUser(data.get('field_of_study', 'Computer Science'), data.get('personality_type', 'Analytical'))
        analysis = _generate_career_analysis(dummy)
        
    return jsonify({'analysis': analysis})


@app.route('/api/onboarding/generate-skills', methods=['POST'])
def generate_skills():
    """Generate relevant skills based on field of study using AI."""
    data = request.get_json()
    field = data.get('field_of_study', 'Computer Science')
    
    prompt = f"""
    List exactly 8 key technical skills required for a student studying {field}.
    Return ONLY a JSON list of strings.
    """
    
    response = ollama.generate(model='llama3.2:1b', prompt=prompt, format='json')
    skills = json.loads(response['response'])
    
    # Ensure it's a list
    if isinstance(skills, dict):
        for v in skills.values():
            if isinstance(v, list):
                skills = v
                break
        else:
            skills = list(skills.values())
            
    return jsonify({'skills': skills[:8] if isinstance(skills, list) else []})


def _generate_career_analysis(user):
    field = user.field_of_study or 'Computer Science'
    personality = user.personality_type or 'Analytical'
    prompt = f"""
    You are an AI career advisor. The user is a student exploring careers.
    Field of Study: {field}
    Personality Type: {personality}
    
    Generate a highly realistic job market and career analysis based on this profile.
    Return ONLY a JSON object with these keys: 
    - "top_careers": list of exactly 3 objects with "role" (string), "match" (int 0-100), "demand" (string, e.g. "Very High"), "avg_salary" (string), "reason" (string explaining why it fits).
    - "market_summary": string describing the current tech/job market demand for this field.
    - "personality_insight": string describing how their personality fits these roles.
    - "recommended_role": string (the best role).
    """

    response = ollama.generate(model='llama3.2:1b', prompt=prompt, format='json')
    return json.loads(response['response'])


# ─────────────────────────────────────────────
# ROADMAP GENERATION
# ─────────────────────────────────────────────


def _generate_roadmap(user):
    role = user.target_role or 'Junior Developer'
    existing_skills = [s.name for s in user.skills]
    
    # 1. Craft the Prompt
    prompt = f"""
    Generate a 5-step learning roadmap for a {role}.
    The user already knows: {', '.join(existing_skills)}.
    Return ONLY a JSON list of objects with these keys: 
    'title', 'description', 'skills' (list), 'xp' (int), 'planet' (string).
    """

    # 2. Call Ollama & Parse
    response = ollama.generate(model='llama3.2:1b', prompt=prompt, format='json')
    dynamic_template = json.loads(response['response'])
    
    if isinstance(dynamic_template, dict):
        # Sometimes the LLM returns {"roadmap": [...]} instead of [...]
        for v in dynamic_template.values():
            if isinstance(v, list):
                dynamic_template = v
                break
        else:
            dynamic_template = [dynamic_template]
            
    if not isinstance(dynamic_template, list):
        dynamic_template = []

    # 3. Process and Save to DB
    for i, t in enumerate(dynamic_template):
        if not isinstance(t, dict): 
            continue
            
        # Check if user already possesses the skills for this specific node
        skills_list = t.get('skills', [])
        has_all_skills = all(s.lower() in [es.lower() for es in existing_skills] for s in skills_list) if skills_list else False
        
        # Logic: First node is 'done' if skills met, or 'active'. Others are 'locked'.
        if i == 0:
            status = 'done' if has_all_skills else 'active'
        else:
            status = 'locked'

        node = RoadmapNode(
            user_id=user.id,
            title=t.get('title', 'Mission Objective'),
            description=t.get('description', ''),
            skills_list=json.dumps(skills_list),
            status=status,
            order_index=i,
            xp_reward=t.get('xp', 100),
            planet_type=t.get('planet', 'rocky'),
            progress=100 if status == 'done' else 0
        )
        db.session.add(node)
    
    db.session.commit()

def _generate_academic_plan(user):
    """Generate academic subject importance plan via AI."""
    field = user.field_of_study or 'Computer Science'
    role = user.target_role or 'Software Engineer'
    
    prompt = f"""
    Generate an academic plan for a student studying {field} whose career goal is to become a {role}.
    List exactly 5 key academic subjects that are important for this career path.
    Return ONLY a JSON list of objects with these keys:
    - "subject": string (name of the class/subject)
    - "importance": string (choose from "critical", "high", "medium", "low")
    - "career_relevance": string (short description)
    - "study_tips": string (short specific actionable tip)
    - "weight": number (between 0.0 and 1.0)
    """

    response = ollama.generate(model='llama3.2:1b', prompt=prompt, format='json')
    plans = json.loads(response['response'])
    for plan_data in plans:
        # Ensure plan_data is a dict; if it's a JSON string, parse it
        if isinstance(plan_data, str):
            try:
                plan_data = json.loads(plan_data)
            except Exception:
                # Skip malformed entries
                continue
        if not isinstance(plan_data, dict):
            # Skip unexpected formats
            continue
        plan = AcademicPlan(
            user_id=user.id,
            subject=plan_data.get('subject', 'Unknown'),
            importance=plan_data.get('importance', 'medium'),
            career_relevance=plan_data.get('career_relevance', ''),
            study_tips=plan_data.get('study_tips', ''),
            weight_in_degree=float(plan_data.get('weight', 0.5)),
            ai_recommendation=f"For your goal of becoming a {role}, this subject is rated {plan_data.get('importance', 'medium')}."
        )
        db.session.add(plan)


# ─────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────

@app.route('/api/dashboard', methods=['GET'])
def get_dashboard():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    nodes = RoadmapNode.query.filter_by(user_id=user.id).order_by(RoadmapNode.order_index).all()
    skills = UserSkill.query.filter_by(user_id=user.id).all()
    notifs = Notification.query.filter_by(user_id=user.id, read=False).limit(10).all()
    academic = AcademicPlan.query.filter_by(user_id=user.id).all()
    opps = _get_opportunities(user)
    return jsonify({
        'user': _user_dict(user),
        'roadmap': [_node_dict(n) for n in nodes],
        'skills': [_skill_dict(s) for s in skills],
        'notifications': [_notif_dict(n) for n in notifs],
        'academic_plan': [_academic_dict(a) for a in academic],
        'opportunities': opps
    })


# ─────────────────────────────────────────────
# ROADMAP ACTIONS
# ─────────────────────────────────────────────

@app.route('/api/roadmap/update', methods=['POST'])
def update_roadmap():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.get_json()
    node = RoadmapNode.query.get(data['node_id'])
    if node.user_id != session['user_id']:
        return jsonify({'error': 'Forbidden'}), 403
    node.progress = min(100, data.get('progress', node.progress))
    if node.progress >= 100:
        node.status = 'done'
        node.completed_at = datetime.utcnow()
        user = User.query.get(session['user_id'])
        user.xp += node.xp_reward
        user.level = user.xp // 500 + 1
        _unlock_next(node)
        _update_cv(user, node)
        _check_weekly_meeting(user)
    db.session.commit()
    return jsonify({'success': True, 'xp': User.query.get(session['user_id']).xp})


@app.route('/api/roadmap/test', methods=['POST'])
def submit_test():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.get_json()
    node = RoadmapNode.query.get(data['node_id'])
    score = data['score']
    node.test_score = score
    user = User.query.get(session['user_id'])
    new_opps = 0
    if score >= 70:
        node.status = 'done'
        node.progress = 100
        node.completed_at = datetime.utcnow()
        user.xp += node.xp_reward
        user.level = user.xp // 500 + 1
        _unlock_next(node)
        _update_cv(user, node)
        new_opps = _match_and_notify(user)
    db.session.commit()
    return jsonify({'success': True, 'passed': score >= 70, 'score': score,
                    'xp': user.xp, 'new_opportunities': new_opps})


@app.route('/api/roadmap/difficulty', methods=['POST'])
def change_difficulty():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    data = request.get_json()
    difficulty = data.get('difficulty', 'medium')
    # Adjust locked nodes
    locked = RoadmapNode.query.filter_by(user_id=user.id, status='locked').all()
    for node in locked:
        node.difficulty = difficulty
        if difficulty == 'easy':
            node.xp_reward = int(node.xp_reward * 0.7)
        elif difficulty == 'hard':
            node.xp_reward = int(node.xp_reward * 1.4)
    db.session.commit()
    return jsonify({'success': True, 'difficulty': difficulty})


# ─────────────────────────────────────────────
# ALI CHATBOT
# ─────────────────────────────────────────────

@app.route('/api/ali/chat', methods=['POST'])
def ali_chat():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    data = request.get_json()
    msg = data.get('message', '')
    db.session.add(ChatMessage(user_id=user.id, role='user', content=msg))
    response = _ali_respond(user, msg)
    db.session.add(ChatMessage(user_id=user.id, role='ali', content=response))
    db.session.commit()
    return jsonify({'response': response, 'xp_reward': 5})


def _ali_respond(user, message):
    name = user.first_name or 'Explorer'
    msg = message.lower()
    active_node = next((n for n in user.roadmap_nodes if n.status == 'active'), None)
    node_title = active_node.title if active_node else 'your next mission'
    
    prompt = f"""You are Ali, an AI co-pilot for the ASTRANOVA learning platform.
    The user's name is {name}, their level is {user.level}, and they have {user.xp} XP.
    Their current learning mission is: {node_title}.
    The user is asking/saying: "{message}"
    Reply briefly as an encouraging and helpful AI co-pilot. Use an enthusiastic and motivating tone. Do NOT output JSON. Keep it under 3 sentences. Do not use quotes."""
    
    response = ollama.generate(model='llama3.2:1b', prompt=prompt)
    return response['response'].strip()


# ─────────────────────────────────────────────
# CV
# ─────────────────────────────────────────────

def _update_cv(user, node):
    cv = json.loads(user.cv_data or '{}')
    cv.setdefault('skills', [])
    for s in json.loads(node.skills_list or '[]'):
        if s not in cv['skills']:
            cv['skills'].append(s)
    cv['last_updated'] = datetime.utcnow().isoformat()
    user.cv_data = json.dumps(cv)


@app.route('/api/cv/add-cert', methods=['POST'])
def add_cert():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    data = request.get_json()
    cv = json.loads(user.cv_data or '{}')
    cv.setdefault('certifications', [])
    cert = {'name': data['name'], 'issuer': data.get('issuer',''), 'date': datetime.utcnow().strftime('%b %Y')}
    cv['certifications'].append(cert)
    cv.setdefault('skills', [])
    for s in data.get('skills', []):
        if s not in cv['skills']:
            cv['skills'].append(s)
    user.cv_data = json.dumps(cv)
    skill = UserSkill(user_id=user.id, name=data['name'], certified=True,
                      certification_name=data['name'], verified=True, level='intermediate')
    db.session.add(skill)
    _match_and_notify(user)
    db.session.commit()
    return jsonify({'success': True, 'cv': cv,
                    'linkedin_post': _gen_li_post(user, cert)})


@app.route('/api/cv', methods=['GET'])
def get_cv():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    return jsonify(json.loads(user.cv_data or '{}'))


# ─────────────────────────────────────────────
# OPPORTUNITIES
# ─────────────────────────────────────────────

def _get_opportunities(user):
    skills = [s.name for s in user.skills]
    opps = Opportunity.query.all()
    result = []
    for o in opps:
        req = json.loads(o.required_skills)
        match = int(len(set(skills) & set(req)) / max(len(req), 1) * 100) if req else 50
        result.append({**_opp_dict(o), 'match_score': match})
    return sorted(result, key=lambda x: x['match_score'], reverse=True)[:10]


def _match_and_notify(user):
    opps = _get_opportunities(user)
    high = [o for o in opps if o['match_score'] >= 75]
    for o in high[:2]:
        db.session.add(Notification(user_id=user.id, type='opportunity',
            title=f"🎯 {o['match_score']}% match: {o['title']}",
            message=f"{o['company']} is hiring and your skills fit perfectly!",
            is_premium=o['is_premium']))
    return len(high)


@app.route('/api/opportunities/apply', methods=['POST'])
def auto_apply():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    if not user.is_premium:
        return jsonify({'error': 'Premium feature'}), 403
    return jsonify({'success': True, 'message': 'Applied with your latest CV! 🚀'})


# ─────────────────────────────────────────────
# NOTIFICATIONS
# ─────────────────────────────────────────────

@app.route('/api/notifications', methods=['GET'])
def get_notifs():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    notifs = Notification.query.filter_by(user_id=session['user_id']).order_by(
        Notification.created_at.desc()).limit(20).all()
    return jsonify([_notif_dict(n) for n in notifs])


@app.route('/api/notifications/<int:nid>/read', methods=['POST'])
def mark_read(nid):
    n = Notification.query.get(nid)
    if n and n.user_id == session.get('user_id'):
        n.read = True
        db.session.commit()
    return jsonify({'success': True})


# ─────────────────────────────────────────────
# WEEKLY MEETING
# ─────────────────────────────────────────────

def _check_weekly_meeting(user):
    if not user.is_premium:
        return
    week_ago = datetime.utcnow() - timedelta(days=7)
    completions = RoadmapNode.query.filter(
        RoadmapNode.user_id == user.id,
        RoadmapNode.completed_at >= week_ago).count()
    if completions == 0:
        meeting = WeeklyMeeting(user_id=user.id,
            scheduled_at=datetime.utcnow() + timedelta(days=1),
            trigger_reason='No tasks completed this week')
        db.session.add(meeting)
        db.session.add(Notification(user_id=user.id, type='meeting',
            title='⏰ Ali wants to check in',
            message="You haven't completed tasks this week. Ali scheduled a motivational session!",
            is_premium=True))


@app.route('/api/meetings', methods=['GET'])
def get_meetings():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    if not user.is_premium:
        return jsonify({'error': 'Premium feature'}), 403
    meetings = WeeklyMeeting.query.filter_by(user_id=user.id).all()
    return jsonify([{'id': m.id, 'scheduled_at': m.scheduled_at.isoformat(),
                     'status': m.status, 'reason': m.trigger_reason} for m in meetings])


# ─────────────────────────────────────────────
# PREMIUM
# ─────────────────────────────────────────────

@app.route('/api/upgrade', methods=['POST'])
def upgrade():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    user = User.query.get(session['user_id'])
    user.is_premium = True
    user.xp += 500
    db.session.commit()
    return jsonify({'success': True})


# ─────────────────────────────────────────────
# LINKEDIN
# ─────────────────────────────────────────────

def _gen_li_post(user, cert):
    role = user.target_role or 'tech professional'
    field = user.field_of_study or 'Tech'
    cert_name = cert['name']
    prompt = f"""
    Write a brief, enthusiastic, professional LinkedIn post for a user who just earned the '{cert_name}' certification.
    Their field is {field} and their target role is {role}.
    Include a couple emojis and relevant hashtags. Maximum 4 sentences. Do NOT output JSON. Do not include introductory text like "Here is your post:".
    """
    response = ollama.generate(model='llama3.2:1b', prompt=prompt)
    text = response['response'].strip()
    return {
        'text': text,
        'ready': True
    }


@app.route('/api/linkedin/post', methods=['POST'])
def li_post():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    # In production: use LinkedIn OAuth API
    return jsonify({'success': True, 'message': 'Posted to LinkedIn! 🎉'})


# ─────────────────────────────────────────────
# PAGE ROUTES
# ─────────────────────────────────────────────

@app.route('/') 
def index():
    return render_template('login.html')

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/onboarding')
def onboarding_page():
    return render_template('onboarding.html')

@app.route('/dashboard')
def dashboard_page():
    return render_template('dashboard.html')


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def _user_dict(u):
    return {'id': u.id, 'email': u.email, 'first_name': u.first_name, 'last_name': u.last_name,
            'university': u.university, 'faculty': u.faculty, 'field_of_study': u.field_of_study,
            'degree': u.degree, 'year_of_study': u.year_of_study, 'target_role': u.target_role,
            'xp': u.xp, 'level': u.level, 'streak': u.streak, 'avatar': u.avatar,
            'is_premium': u.is_premium, 'personality_type': u.personality_type,
            'path_type': u.path_type, 'onboarding_completed': u.onboarding_completed,
            'onboarding_step': u.onboarding_step}

def _node_dict(n):
    return {'id': n.id, 'title': n.title, 'description': n.description, 'status': n.status,
            'order_index': n.order_index, 'xp_reward': n.xp_reward, 'progress': n.progress,
            'test_score': n.test_score, 'difficulty': n.difficulty, 'planet_type': n.planet_type,
            'skills': json.loads(n.skills_list or '[]'),
            'completed_at': n.completed_at.isoformat() if n.completed_at else None}

def _skill_dict(s):
    return {'id': s.id, 'name': s.name, 'level': s.level, 'score': s.score,
            'verified': s.verified, 'certified': s.certified}

def _opp_dict(o):
    return {'id': o.id, 'title': o.title, 'company': o.company, 'location': o.location,
            'type': o.type, 'salary': o.salary, 'is_premium': o.is_premium,
            'required_skills': json.loads(o.required_skills or '[]'),
            'posted_at': o.posted_at.strftime('%b %d') if o.posted_at else ''}

def _notif_dict(n):
    return {'id': n.id, 'type': n.type, 'title': n.title, 'message': n.message,
            'read': n.read, 'is_premium': n.is_premium,
            'created_at': n.created_at.strftime('%b %d')}

def _academic_dict(a):
    return {'id': a.id, 'subject': a.subject, 'importance': a.importance,
            'career_relevance': a.career_relevance, 'study_tips': a.study_tips,
            'weight': a.weight_in_degree, 'recommendation': a.ai_recommendation}

def _unlock_next(node):
    nxt = RoadmapNode.query.filter_by(
        user_id=node.user_id, order_index=node.order_index + 1).first()
    if nxt and nxt.status == 'locked':
        nxt.status = 'active'


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if Opportunity.query.count() == 0:
            opps = [
                Opportunity(title='Frontend Developer Intern', company='Vermeg', location='Tunis',
                    type='internship', required_skills=json.dumps(['React','JavaScript','CSS3']),
                    is_premium=False, salary='600 TND/mo'),
                Opportunity(title='React Developer', company='Instadeep', location='Tunis',
                    type='job', required_skills=json.dumps(['React','TypeScript','Redux']),
                    is_premium=True, salary='2,500–3,500 TND/mo'),
                Opportunity(title='Junior Frontend Engineer', company='Sofrecom', location='Tunis',
                    type='job', required_skills=json.dumps(['React','JavaScript','Git']),
                    is_premium=True, salary='2,000–3,000 TND/mo'),
                Opportunity(title='UI Developer (Remote)', company='Remote First', location='Remote',
                    type='freelance', required_skills=json.dumps(['HTML5','CSS3','JavaScript']),
                    is_premium=False, salary='Negotiable'),
            ]
            for o in opps: db.session.add(o)
            db.session.commit()
    app.run(debug=True, port=5000)
