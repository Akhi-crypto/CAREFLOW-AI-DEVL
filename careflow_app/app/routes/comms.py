"""
CareFlow AI - Communications Routes
Internal staff chat channels, announcements
"""

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, or_, desc
from datetime import datetime, timedelta
from app import db
from app.models import ChatMessage, Notification, User, ActivityLog

comms_bp = Blueprint('comms', __name__)

# Predefined channels
CHANNELS = [
    {'id': 'er-triage', 'name': '#ER-Triage', 'description': 'Emergency triage coordination', 'color': 'red'},
    {'id': 'icu-floor', 'name': '#ICU-Floor', 'description': 'ICU patient updates', 'color': 'purple'},
    {'id': 'pharmacy-sync', 'name': '#Pharmacy-Sync', 'description': 'Medication coordination', 'color': 'blue'},
    {'id': 'general', 'name': '#General-Broadcast', 'description': 'Hospital-wide announcements', 'color': 'green'},
    {'id': 'nursing-handover', 'name': '#Nursing-Handover', 'description': 'Shift handover communications', 'color': 'orange'},
    {'id': 'admin-alerts', 'name': '#Admin-Alerts', 'description': 'Administrative alerts', 'color': 'indigo'}
]

@comms_bp.route('/')
@login_required
def index():
    """Communications hub"""
    if current_user.role == 'family':
        return redirect(url_for('dashboard.family_portal'))
    
    active_channel = request.args.get('channel', 'er-triage')
    
    # Get messages for active channel
    messages = ChatMessage.query.filter_by(channel=active_channel).order_by(ChatMessage.timestamp.desc()).limit(50).all()
    messages.reverse()  # Show oldest first
    
    # Unread counts per channel
    unread_counts = {}
    for ch in CHANNELS:
        count = ChatMessage.query.filter(
            ChatMessage.channel == ch['id'],
            ChatMessage.timestamp > (current_user.last_login or datetime.utcnow() - timedelta(days=1))
        ).count()
        unread_counts[ch['id']] = count
    
    return render_template('comms/index.html',
        channels=CHANNELS,
        active_channel=active_channel,
        messages=messages,
        unread_counts=unread_counts)

@comms_bp.route('/channel/<channel_id>')
@login_required
def channel(channel_id):
    """Specific channel view"""
    if channel_id not in [c['id'] for c in CHANNELS]:
        return redirect(url_for('comms.index'))
    
    messages = ChatMessage.query.filter_by(channel=channel_id).order_by(ChatMessage.timestamp.desc()).limit(100).all()
    messages.reverse()
    
    return render_template('comms/channel.html',
        channels=CHANNELS,
        active_channel=channel_id,
        messages=messages,
        channel_info=next(c for c in CHANNELS if c['id'] == channel_id))

@comms_bp.route('/send', methods=['POST'])
@login_required
def send_message():
    """Send message to channel"""
    channel_id = request.form.get('channel')
    message_text = request.form.get('message', '').strip()
    
    if not message_text:
        return jsonify({'error': 'Message cannot be empty'}), 400
    
    if channel_id not in [c['id'] for c in CHANNELS]:
        return jsonify({'error': 'Invalid channel'}), 400
    
    msg = ChatMessage(
        msg_id=f'MSG{ChatMessage.query.count() + 1:06d}',
        channel=channel_id,
        sender_id=current_user.id,
        message=message_text,
        timestamp=datetime.utcnow()
    )
    
    db.session.add(msg)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': msg.to_dict()
    })

@comms_bp.route('/api/messages/<channel_id>')
@login_required
def api_messages(channel_id):
    """Get messages for channel (for polling)"""
    if channel_id not in [c['id'] for c in CHANNELS]:
        return jsonify({'error': 'Invalid channel'}), 400
    
    since = request.args.get('since')
    query = ChatMessage.query.filter_by(channel=channel_id)
    
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
            query = query.filter(ChatMessage.timestamp > since_dt)
        except:
            pass
    
    messages = query.order_by(ChatMessage.timestamp.desc()).limit(50).all()
    messages.reverse()
    
    return jsonify([m.to_dict() for m in messages])

@comms_bp.route('/announcements')
@login_required
def announcements():
    """System announcements page"""
    if current_user.role not in ['admin', 'head_nurse']:
        flash('Not authorized', 'error')
        return redirect(url_for('comms.index'))
    
    announcements = Notification.query.filter(
        Notification.type.in_(['critical', 'warning']),
        Notification.user_id.is_(None)  # Broadcast
    ).order_by(Notification.created_at.desc()).limit(50).all()
    
    return render_template('comms/announcements.html', announcements=announcements)

@comms_bp.route('/announcements/new', methods=['GET', 'POST'])
@login_required
def new_announcement():
    """Create system announcement"""
    if current_user.role not in ['admin', 'head_nurse']:
        return jsonify({'error': 'Not authorized'}), 403
    
    if request.method == 'POST':
        title = request.form.get('title')
        message = request.form.get('message')
        ann_type = request.form.get('type', 'info')  # info, warning, critical
        target_roles = request.form.getlist('target_roles')  # Empty = all
        
        if target_roles:
            # Send to specific roles
            users = User.query.filter(User.role.in_(target_roles), User.status == 'Active').all()
            for user in users:
                notif = Notification(
                    notif_id=f'NOTIF{Notification.query.count() + 1:06d}',
                    user_id=user.id,
                    title=title,
                    message=message,
                    type=ann_type
                )
                db.session.add(notif)
        else:
            # Broadcast to all
            notif = Notification(
                notif_id=f'NOTIF{Notification.query.count() + 1:06d}',
                user_id=None,  # Broadcast
                title=title,
                message=message,
                type=ann_type
            )
            db.session.add(notif)
        
        db.session.commit()
        flash('Announcement sent', 'success')
        return redirect(url_for('comms.announcements'))
    
    roles = ['admin', 'head_nurse', 'doctor', 'assistant_doctor', 'nurse']
    types = ['info', 'warning', 'critical']
    
    return render_template('comms/new_announcement.html', roles=roles, types=types)

# Real-time notification API
@comms_bp.route('/api/unread-count')
@login_required
def api_unread_count():
    """Get unread notification count"""
    count = Notification.query.filter(
        or_(Notification.user_id == current_user.id, Notification.user_id.is_(None)),
        Notification.is_read == False
    ).count()
    
    return jsonify({'count': count})

@comms_bp.route('/api/recent-notifications')
@login_required
def api_recent_notifications():
    """Get recent notifications for dropdown"""
    notifications = Notification.query.filter(
        or_(Notification.user_id == current_user.id, Notification.user_id.is_(None))
    ).order_by(Notification.created_at.desc()).limit(10).all()
    
    return jsonify([n.to_dict() for n in notifications])