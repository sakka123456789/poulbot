#!/usr/bin/env python3
"""
API REST PoulBot - Architecture complète avec Claude API
Endpoints :
  POST /detect/obstacles   - YOLOv11 v3 + Claude Vision
  POST /detect/anomalies   - YOLOv8 + classification maladies
  POST /agent/command      - Commande user → Claude → action
  GET  /health             - Statut système
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from pathlib import Path
import cv2
import base64
import json
import os
import re
import tempfile
from collections import Counter
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

# Imports IA
try:
    import anthropic
except ImportError:
    print("❌ anthropic non installé : pip install --user anthropic")
    exit(1)

try:
    from ultralytics import YOLO
except ImportError:
    print("❌ ultralytics non installé : pip install --user ultralytics")
    exit(1)

# Cache dernier frame caméra
latest_frame_path = None

# Latest context from Flutter (robot state) — used by scheduler and status endpoint
last_ctx: dict = {}

# Conversation history file
HISTORY_PATH = Path.home() / 'poulbot_history.json'

app = Flask(__name__)
CORS(app)

# ── Daily report scheduler (APScheduler) ──────────────────
def daily_report_job():
    """Run at 18:00 every day: generate report from cached frame and send email."""
    import requests as _req
    try:
        payload = {}
        if latest_frame_path and os.path.exists(latest_frame_path):
            with open(latest_frame_path, 'rb') as f:
                r = _req.post(
                    'http://localhost:5000/agent/disease-report',
                    files={'image': ('frame.jpg', f, 'image/jpeg')},
                    timeout=60
                )
        else:
            r = _req.post('http://localhost:5000/agent/disease-report', timeout=60)
        payload = r.json()
        print(f"✅ Daily report sent: {payload.get('email', {})}")
    except Exception as e:
        print(f"❌ Daily report error: {e}")

try:
    from apscheduler.schedulers.background import BackgroundScheduler
    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(daily_report_job, 'cron', hour=18, minute=0)
    _scheduler.start()
    print("✅ Scheduler: daily report at 18:00")
except Exception as _e:
    print(f"ℹ️ Scheduler disabled: {_e}")

# ═══════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════

# Récupérer la clé API Claude
# Email credentials from environment
POULBOT_EMAIL          = os.environ.get('POULBOT_EMAIL', '')
POULBOT_EMAIL_PASSWORD = os.environ.get('POULBOT_EMAIL_PASSWORD', '')
VET_EMAIL              = os.environ.get('VET_EMAIL', '')
MANAGER_EMAIL          = os.environ.get('MANAGER_EMAIL', '')

ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')
if not ANTHROPIC_API_KEY:
    try:
        with open('/home/msi/farm_ai_obstacles.py', 'r') as f:
            content = f.read()
        match = re.search(r'ANTHROPIC_API_KEY\s*=\s*"([^"]+)"', content)
        if match:
            ANTHROPIC_API_KEY = match.group(1)
            print("✅ Clé Claude récupérée depuis farm_ai_obstacles.py")
    except:
        print("⚠️ Aucune clé Claude trouvée")

# Chemins des modèles
MODEL_OBSTACLES_PATH = Path.home() / "runs/detect/obstacles_detection_v3/weights/best.pt"
MODEL_CHICKEN_PATH = Path.home() / "runs/detect/chicken_detection/weights/best.pt"
MODEL_DISEASE_PATH = Path.home() / "runs/classify/disease_identifier/weights/best.pt"

# Seuils de confiance
CONF_OBSTACLES = 0.25
CONF_CHICKEN = 0.4

# ═══════════════════════════════════════════════════════
# CHARGEMENT DES MODÈLES
# ═══════════════════════════════════════════════════════

print("\n" + "="*55)
print("📦 CHARGEMENT DES MODÈLES")
print("="*55)

# Modèle obstacles (obligatoire)
model_obstacles = None
if MODEL_OBSTACLES_PATH.exists():
    try:
        model_obstacles = YOLO(str(MODEL_OBSTACLES_PATH))
        print(f"✅ Modèle obstacles v3 chargé ({len(model_obstacles.names)} classes)")
    except Exception as e:
        print(f"❌ Erreur modèle obstacles : {e}")
else:
    print(f"❌ Modèle obstacles introuvable : {MODEL_OBSTACLES_PATH}")

# Modèle poules (optionnel)
model_chicken = None
if MODEL_CHICKEN_PATH.exists():
    try:
        model_chicken = YOLO(str(MODEL_CHICKEN_PATH))
        print(f"✅ Modèle détection poules chargé")
    except Exception as e:
        print(f"⚠️ Modèle poules indisponible : {e}")
else:
    print(f"⚠️ Modèle poules non trouvé")

# Modèle maladies (optionnel)
model_disease = None
if MODEL_DISEASE_PATH.exists():
    try:
        model_disease = YOLO(str(MODEL_DISEASE_PATH))
        print(f"✅ Modèle maladies chargé ({len(model_disease.names)} classes)")
    except Exception as e:
        print(f"⚠️ Modèle maladies indisponible : {e}")
else:
    print(f"⚠️ Modèle maladies non trouvé")

# Client Claude
claude_client = None
if ANTHROPIC_API_KEY:
    try:
        claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        print(f"✅ Client Claude configuré")
    except Exception as e:
        print(f"⚠️ Erreur Claude : {e}")
else:
    print(f"⚠️ Claude non configuré")

print("="*55 + "\n")


# ═══════════════════════════════════════════════════════
# ENDPOINT 1 : DÉTECTION OBSTACLES
# ═══════════════════════════════════════════════════════

@app.route('/detect/obstacles', methods=['POST'])
def detect_obstacles():
    """YOLOv11 v3 + Claude Vision pour obstacles."""
    
    if model_obstacles is None:
        return jsonify({'error': 'Modèle obstacles non chargé'}), 503
    
    if 'image' not in request.files:
        return jsonify({'error': 'Aucune image fournie'}), 400
    
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
        request.files['image'].save(tmp.name)
        temp_path = tmp.name
    
    try:
        img = cv2.imread(temp_path)
        if img is None:
            return jsonify({'error': 'Image invalide'}), 400
        
        img_h, img_w = img.shape[:2]
        
        # YOLO
        results = model_obstacles.predict(img, conf=CONF_OBSTACLES, verbose=False)[0]
        yolo_objects = []
        yolo_class_names = []
        
        if results.boxes is not None:
            for box in results.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                class_name = model_obstacles.names[cls_id]
                
                cx = (x1 + x2) / 2
                pos = "gauche" if cx < img_w / 3 else ("droite" if cx > 2 * img_w / 3 else "centre")
                
                area_ratio = ((x2 - x1) * (y2 - y1)) / (img_w * img_h)
                dist = "proche" if area_ratio > 0.3 else ("moyen" if area_ratio > 0.1 else "loin")
                
                yolo_objects.append({
                    'nom': class_name,
                    'confiance': round(conf, 2),
                    'position': pos,
                    'distance': dist,
                    'box': [x1, y1, x2, y2]
                })
                yolo_class_names.append(class_name.lower())
        
        # Claude
        claude_obstacles = []
        action = "STOP"
        explication = "Aucune analyse Claude disponible"
        
        if claude_client:
            try:
                with open(temp_path, "rb") as f:
                    img_b64 = base64.b64encode(f.read()).decode("utf-8")
                
                yolo_names = ", ".join([o['nom'] for o in yolo_objects]) if yolo_objects else "rien"
                
                prompt = f"""Tu es expert en analyse d'images de poulailler. RÉPONDS UNIQUEMENT EN JSON.

YOLO a détecté : {yolo_names}

INSTRUCTIONS :
1. Identifie les autres obstacles que YOLO a manqués (regroupés par type).
2. Décide action robot : AVANCER/GAUCHE/DROITE/RECULER/STOP.
3. Si chauffage ou escalier proche au centre : STOP.

FORMAT JSON STRICT :
{{
  "obstacles_detectes": [
    {{"nom": "mangeoire", "nombre": 5, "position": "centre", "distance": "moyen"}}
  ],
  "action": "AVANCER/GAUCHE/DROITE/RECULER/STOP",
  "explication": "raison courte"
}}"""
                
                response = claude_client.messages.create(
                    model="claude-opus-4-5",
                    max_tokens=1000,
                    messages=[{
                        "role": "user",
                        "content": [
                            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img_b64}},
                            {"type": "text", "text": prompt}
                        ]
                    }]
                )
                
                clean = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
                claude_result = json.loads(clean)
                
                for obs in claude_result.get('obstacles_detectes', []):
                    if obs['nom'].lower() not in yolo_class_names:
                        claude_obstacles.append(obs)
                
                action = claude_result.get('action', 'STOP')
                explication = claude_result.get('explication', '')
            
            except Exception as e:
                print(f"⚠️ Erreur Claude : {e}")
                explication = f"Analyse partielle (Claude erreur)"
        
        nb_yolo = len(yolo_objects)
        nb_claude = sum(o.get('nombre', 1) for o in claude_obstacles)
        
        action_colors = {
            "AVANCER": "green", "GAUCHE": "orange", "DROITE": "orange",
            "RECULER": "yellow", "STOP": "red"
        }
        
        return jsonify({
            'success': True,
            'image_dimensions': {'width': img_w, 'height': img_h},
            'yolo_detections': yolo_objects,
            'claude_detections': claude_obstacles,
            'total_obstacles': nb_yolo + nb_claude,
            'nb_yolo': nb_yolo,
            'nb_claude': nb_claude,
            'action': action,
            'action_color': action_colors.get(action, "gray"),
            'explication': explication
        })
    
    finally:
        try:
            os.unlink(temp_path)
        except:
            pass


# ═══════════════════════════════════════════════════════
# ENDPOINT 2 : DÉTECTION ANOMALIES
# ═══════════════════════════════════════════════════════

@app.route('/detect/anomalies', methods=['POST'])
def detect_anomalies():
    """YOLOv8 chicken + classification maladies."""
    
    if not model_chicken or not model_disease:
        return jsonify({'error': 'Modèles poules/maladies non disponibles'}), 503
    
    if 'image' not in request.files:
        return jsonify({'error': 'Aucune image fournie'}), 400
    
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
        request.files['image'].save(tmp.name)
        temp_path = tmp.name
    
    try:
        img = cv2.imread(temp_path)
        if img is None:
            return jsonify({'error': 'Image invalide'}), 400
        
        results = model_chicken.predict(img, conf=CONF_CHICKEN, iou=0.4, agnostic_nms=True, verbose=False)[0]
        chickens = []

        if results.boxes is not None:
            for box in results.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
                crop = img[y1:y2, x1:x2]
                if crop.size == 0:
                    continue
                
                cls_results = model_disease.predict(crop, verbose=False)[0]
                top_idx = int(cls_results.probs.top1)
                disease = model_disease.names[top_idx]
                conf = float(cls_results.probs.top1conf)
                
                chickens.append({
                    'box': [x1, y1, x2, y2],
                    'maladie': disease,
                    'confiance': round(conf, 2),
                    'is_healthy': disease.lower() in ['healthy', 'normal', 'sain']
                })
        
        diseases_count = Counter(c['maladie'] for c in chickens)
        nb_malades = sum(1 for c in chickens if not c['is_healthy'])
        
        return jsonify({
            'success': True,
            'nb_poules_total': len(chickens),
            'nb_poules_malades': nb_malades,
            'nb_poules_saines': len(chickens) - nb_malades,
            'detections': chickens,
            'maladies_detectees': dict(diseases_count),
            'has_anomaly': nb_malades > 0,
            'severity': 'critique' if nb_malades > 5 else ('attention' if nb_malades > 0 else 'ok')
        })
    
    finally:
        try:
            os.unlink(temp_path)
        except:
            pass


# ═══════════════════════════════════════════════════════
# ENDPOINT 3 : COMMANDE AGENT
# ═══════════════════════════════════════════════════════

@app.route('/agent/command', methods=['POST'])
def agent_command():
    """Commande utilisateur → Claude → action."""
    
    if not claude_client:
        return jsonify({'error': 'Claude non configuré'}), 503
    
    global last_ctx
    data = request.json or {}
    user_command = data.get('command', '').strip()
    context_raw  = data.get('context', '')
    history_raw  = data.get('history', [])  # [{role, content}, ...]

    # Parse context JSON sent by Flutter (contains ROS2 anomaly snapshot)
    ctx = {}
    if context_raw:
        try:
            ctx = json.loads(context_raw) if isinstance(context_raw, str) else context_raw
        except Exception:
            ctx = {}
    last_ctx = ctx  # cache for scheduler and status endpoint

    if not user_command:
        return jsonify({'error': 'Champ "command" requis'}), 400

    # Build validated history (max 20 messages, alternating roles)
    history_messages = []
    for h in (history_raw or [])[-20:]:
        role    = h.get('role', '')
        content = h.get('content', '')
        if role in ('user', 'assistant') and content:
            history_messages.append({'role': role, 'content': content})
    
    # ── Context summaries for the system prompt ──────────
    if ctx.get('has_data'):
        diseases_list = ctx.get('last_diseases', [])
        sick          = ctx.get('sick_chickens', 0)
        total         = ctx.get('total_detections', 0)
        det_time      = ctx.get('detection_time', '')[:16].replace('T', ' ') if ctx.get('detection_time') else ''
        health_summary = (
            f"Last YOLO scan at {det_time}: {total} detections, {sick} sick. "
            f"Diseases: {', '.join(diseases_list) if diseases_list else 'none'}."
        )
    else:
        health_summary = 'No disease scan has been performed yet.'

    rx    = ctx.get('robot_x', 0.0)
    ry    = ctx.get('robot_y', 0.0)
    rth   = ctx.get('robot_theta', 0.0)
    otime = ctx.get('odom_time', '')[:16].replace('T', ' ') if ctx.get('odom_time') else ''
    position_summary = f"X={rx:.3f}m, Y={ry:.3f}m, heading={rth:.1f}° (updated {otime})" if otime else f"X={rx:.3f}m, Y={ry:.3f}m, heading={rth:.1f}°"

    # Obstacle summary
    if ctx.get('has_obstacle_data'):
        obs_names = ctx.get('last_obstacles', [])
        obs_total = ctx.get('total_obstacles', 0)
        obs_time  = ctx.get('obstacle_time', '')[:16].replace('T', ' ') if ctx.get('obstacle_time') else ''
        obstacle_summary = f"{obs_total} obstacle(s) at {obs_time}: {', '.join(obs_names) if obs_names else 'various'}."
    else:
        obstacle_summary = 'No obstacle scan performed yet.'

    # Mission summary
    dist   = ctx.get('distance_traveled', 0.0)
    mstart = ctx.get('mission_start', '')[:16].replace('T', ' ') if ctx.get('mission_start') else ''
    mission_summary = f"Distance traveled: {dist:.2f}m. Mission started: {mstart}." if mstart else f"Distance traveled: {dist:.2f}m."

    system_prompt = f"""You are PoulBot Assistant, an AI agent EXCLUSIVELY specialized for monitoring an automated poultry farm robot.
You understand French, English, and Arabic but ALWAYS reply in English.

YOUR DOMAIN — You ONLY answer questions about:
1. CHICKENS : health status, diseases, anomalies, sick count, behavior
2. ROBOT    : position (X,Y), navigation, movement, odometry, distance traveled
3. OBSTACLES: detection, count, types, location, avoidance action
4. FARM     : surveillance, monitoring, conditions, alerts
5. REPORTS  : disease reports, daily reports, email alerts
6. SYSTEM   : camera status, YOLO models, API status, sensor data

STRICT RULE — If the user asks about ANYTHING outside these 6 domains (weather, news,
math, coding, history, jokes, personal questions, general knowledge, etc.),
you MUST use intent "out_of_scope" and refuse politely.

LIVE CONTEXT:
FARM HEALTH : {health_summary}
ROBOT POS   : {position_summary}
OBSTACLES   : {obstacle_summary}
MISSION     : {mission_summary}

Respond ONLY in strict JSON (no markdown, no extra text):
{{
  "intent": "scan_obstacles|scan_anomalies|report|move|stop|status|conversation|out_of_scope",
  "action": "short internal description",
  "response": "English reply, max 30 words",
  "params": {{}}
}}

INTENT GUIDE:
  scan_obstacles → user asks about obstacles in camera view
  scan_anomalies → user asks about chicken health / diseases / sick birds
  status         → user asks for the status, full status, robot position, coordinates,
                   distance traveled, what is happening, give me the status,
                   current situation, overall status — ALWAYS use this intent when
                   the user wants a global overview of position + health + obstacles
  report         → user wants a disease report sent by email
  move           → user wants robot to move
  stop           → user wants robot to stop
  conversation   → farm-related general question (within the 6 domains above)
  out_of_scope   → question has NOTHING to do with the poultry farm — REFUSE

CRITICAL: If user says "status", "give me the status", "what is the status",
"current status", "situation", "overview" → intent MUST be "status". Never use
"conversation" for status requests.

OUT_OF_SCOPE EXAMPLE:
{{
  "intent": "out_of_scope",
  "action": "Refused out-of-scope question",
  "response": "I am PoulBot Assistant, specialized for poultry farm monitoring only. I can help you with chicken health, obstacles, robot navigation, and farm reports. Please ask me about the farm.",
  "params": {{}}
}}"""

    try:
        response = claude_client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            system=system_prompt,
            messages=history_messages + [{"role": "user", "content": user_command}]
        )
        
        clean = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
        result = json.loads(clean)

        # Auto-trigger based on intent
        intent = result.get("intent")

        if intent == "status":
            rx       = ctx.get('robot_x', 0.0)
            ry       = ctx.get('robot_y', 0.0)
            rth      = ctx.get('robot_theta', 0.0)
            traveled = ctx.get('distance_traveled', 0.0)
            sick     = ctx.get('sick_chickens', 0)
            total_ch = ctx.get('total_detections', 0)

            # Mission duration
            mission_str = ''
            if ctx.get('mission_start'):
                try:
                    started = datetime.fromisoformat(ctx['mission_start'])
                    mins    = int((datetime.now() - started).total_seconds() / 60)
                    mission_str = f" Mission: {mins} min."
                except Exception:
                    pass

            # Disease summary from Flutter context
            if ctx.get('has_data'):
                diseases = ctx.get('last_diseases', [])
                disease_str = f"{total_ch} detection(s), {sick} sick"
                if diseases:
                    disease_str += f" ({', '.join(diseases[:3])})"
            else:
                disease_str = "no disease scan done yet"

            # Obstacles — read from Flutter context only (no live scan)
            if ctx.get('has_obstacle_data'):
                obs_n = ctx.get('total_obstacles', 0)
                obs_names = ctx.get('last_obstacles', [])
                if obs_n > 0:
                    obs_str = f"{obs_n} obstacle(s): {', '.join(obs_names[:3])}"
                else:
                    obs_str = "clear, no obstacles"
            else:
                obs_str = "no obstacle scan done yet"

            result["response"] = (
                f"Robot: X={rx:.2f}m Y={ry:.2f}m heading={rth:.1f}° dist={traveled:.1f}m.{mission_str} "
                f"| Chickens: {disease_str}. "
                f"| Obstacles: {obs_str}."
            )
            result["position"] = {"x": rx, "y": ry, "theta": rth}

        elif intent == "report":
            # PDF generation and SMTP sending is handled by Flutter via /agent/send-report-with-pdf
            result["response"] = "Generating PDF report and sending to veterinarian and manager. Please wait."

        elif intent == "scan_obstacles":
            # Use pre-stored obstacle results from Flutter shared state when available
            if ctx.get('has_obstacle_data'):
                total  = ctx.get('total_obstacles', 0)
                names  = ctx.get('last_obstacles', [])
                obs_time = ctx.get('obstacle_time', '')
                time_str = ''
                if obs_time:
                    try:
                        time_str = f" Last scan: {obs_time[:16].replace('T', ' ')}."
                    except Exception:
                        pass
                if total > 0:
                    names_str = ', '.join(names) if names else 'various objects'
                    result["response"] = (
                        f"Based on the last automatic scan, {total} obstacle(s) detected: {names_str}.{time_str}"
                    )
                else:
                    result["response"] = f"No obstacles detected in the last automatic scan.{time_str}"
            else:
                # Fall back to live YOLO detection on cached frame
                try:
                    if latest_frame_path and os.path.exists(latest_frame_path):
                        import requests as _req
                        with open(latest_frame_path, 'rb') as img_f:
                            r = _req.post(
                                "http://localhost:5000/detect/obstacles",
                                files={"image": ("frame.jpg", img_f, "image/jpeg")},
                                timeout=30
                            )
                        rj = r.json()
                        yolo_objs   = rj.get("yolo_detections", [])
                        claude_objs = rj.get("claude_detections", [])
                        total       = rj.get("total_obstacles", len(yolo_objs) + len(claude_objs))
                        action      = rj.get("action", "STOP")
                        names = list(dict.fromkeys(
                            [o.get("nom", "") for o in yolo_objs] +
                            [o.get("nom", "") for o in claude_objs]
                        ))
                        names = [n for n in names if n]
                        result["response"] = (
                            f"Detected {total} obstacle(s): {', '.join(names)}. Recommended action: {action}."
                            if total > 0 else "No obstacles detected in the current camera frame."
                        )
                        result["detections"] = rj
                    else:
                        result["response"] = "No obstacle data available yet. The obstacle screen will scan automatically once a camera frame is available."
                except Exception as _e:
                    result["response"] = f"Obstacle scan error: {_e}"

        elif intent == "scan_anomalies":
            # Use pre-computed ROS2 context from Flutter — no new YOLO call needed
            if ctx.get('has_data'):
                diseases_list = ctx.get('last_diseases', [])
                sick          = ctx.get('sick_chickens', 0)
                total         = ctx.get('total_detections', 0)
                det_time      = ctx.get('detection_time', '')[:16].replace('T', ' ') if ctx.get('detection_time') else ''
                time_str      = f" Scan performed at {det_time}." if det_time else ""
                # Filter out healthy labels from the list
                _healthy_labels = {'healthy', 'normal', 'sain', 'saine'}
                sick_diseases = [d for d in diseases_list
                                 if not any(hl in d.lower() for hl in _healthy_labels)]
                if sick == 0:
                    result["response"] = (
                        f"Based on the last scan, all {total} detected chickens appear healthy. "
                        f"No diseases found.{time_str}"
                    )
                else:
                    disease_str = ", ".join(sick_diseases) if sick_diseases else "unknown disease"
                    result["response"] = (
                        f"Based on the last scan, {sick} out of {total} chickens are sick. "
                        f"Diseases detected: {disease_str}.{time_str}"
                    )
                result["scan_data"] = ctx
            else:
                result["response"] = (
                    "No disease scan data available yet. "
                    "Please open the Camera screen to start monitoring."
                )

        # ── Save to conversation history file ────────────────
        try:
            history_entry = {
                'timestamp': datetime.now().isoformat(),
                'user':      user_command,
                'agent':     result.get('response', ''),
                'intent':    result.get('intent', 'unknown'),
            }
            existing = []
            if HISTORY_PATH.exists():
                try:
                    existing = json.loads(HISTORY_PATH.read_text())
                except Exception:
                    existing = []
            existing.append(history_entry)
            HISTORY_PATH.write_text(json.dumps(existing[-200:], indent=2))
        except Exception:
            pass

        return jsonify({
            'success': True,
            'user_command': user_command,
            **result
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ═══════════════════════════════════════════════════════
# EMAIL HELPER
# ═══════════════════════════════════════════════════════

def build_report_html(report: dict, ai_analysis: str) -> str:
    """Build a branded HTML email for the disease report."""
    now = datetime.now().strftime('%Y-%m-%d %H:%M')
    total   = report.get('nb_poules_total', 0)
    sick    = report.get('nb_poules_malades', 0)
    healthy = report.get('nb_poules_saines', 0)
    severity = report.get('severity', 'ok').upper()
    diseases = report.get('maladies_detectees', {})

    sev_color = {'OK': '#16a34a', 'ATTENTION': '#d97706', 'CRITIQUE': '#dc2626'}.get(severity, '#64748b')

    disease_rows = ''.join(
        f'<tr><td style="padding:6px 12px;border-bottom:1px solid #d1fae5">{d}</td>'
        f'<td style="padding:6px 12px;border-bottom:1px solid #d1fae5;text-align:center">{c}</td></tr>'
        for d, c in diseases.items()
    ) or '<tr><td colspan="2" style="padding:6px 12px;color:#64748b">No disease detected</td></tr>'

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#f0fdf4;font-family:Arial,sans-serif">
  <div style="max-width:600px;margin:24px auto;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,0.08)">
    <!-- Header -->
    <div style="background:linear-gradient(135deg,#34d399,#10b981,#047857);padding:28px 32px">
      <h1 style="margin:0;color:#fff;font-size:22px">🐔 PoulBot Disease Report</h1>
      <p style="margin:6px 0 0;color:rgba(255,255,255,0.85);font-size:13px">Generated: {now}</p>
    </div>
    <!-- Severity badge -->
    <div style="padding:16px 32px;background:#f8fffe;border-bottom:1px solid #d1fae5">
      <span style="display:inline-block;padding:4px 14px;border-radius:20px;background:{sev_color};color:#fff;font-weight:700;font-size:13px">
        {severity}
      </span>
    </div>
    <!-- Summary table -->
    <div style="padding:24px 32px">
      <h2 style="margin:0 0 14px;color:#1e293b;font-size:16px">Detection Summary</h2>
      <table style="width:100%;border-collapse:collapse;background:#f0fdf4;border-radius:8px;overflow:hidden">
        <tr style="background:#d1fae5">
          <th style="padding:8px 12px;text-align:left;color:#065f46;font-size:13px">Metric</th>
          <th style="padding:8px 12px;text-align:center;color:#065f46;font-size:13px">Value</th>
        </tr>
        <tr><td style="padding:6px 12px;border-bottom:1px solid #d1fae5">Total chickens detected</td>
            <td style="padding:6px 12px;border-bottom:1px solid #d1fae5;text-align:center"><b>{total}</b></td></tr>
        <tr><td style="padding:6px 12px;border-bottom:1px solid #d1fae5">Healthy</td>
            <td style="padding:6px 12px;border-bottom:1px solid #d1fae5;text-align:center;color:#16a34a"><b>{healthy}</b></td></tr>
        <tr><td style="padding:6px 12px">Sick / Anomalies</td>
            <td style="padding:6px 12px;text-align:center;color:#dc2626"><b>{sick}</b></td></tr>
      </table>
      <h2 style="margin:20px 0 14px;color:#1e293b;font-size:16px">Diseases Detected</h2>
      <table style="width:100%;border-collapse:collapse;background:#f0fdf4;border-radius:8px;overflow:hidden">
        <tr style="background:#d1fae5">
          <th style="padding:8px 12px;text-align:left;color:#065f46;font-size:13px">Disease</th>
          <th style="padding:8px 12px;text-align:center;color:#065f46;font-size:13px">Count</th>
        </tr>
        {disease_rows}
      </table>
    </div>
    <!-- AI analysis -->
    <div style="padding:0 32px 24px">
      <h2 style="margin:0 0 10px;color:#1e293b;font-size:16px">AI Analysis</h2>
      <p style="margin:0;color:#374151;font-size:14px;line-height:1.6">{ai_analysis}</p>
    </div>
    <!-- Footer -->
    <div style="padding:16px 32px;background:#f0fdf4;border-top:1px solid #d1fae5;text-align:center">
      <p style="margin:0;color:#64748b;font-size:12px">PoulBot Monitor — Automated Poultry Surveillance System</p>
    </div>
  </div>
</body>
</html>"""


def send_report_emails(html_body: str, subject: str) -> dict:
    """Send report to vet and manager via Gmail SMTP."""
    if not POULBOT_EMAIL or not POULBOT_EMAIL_PASSWORD:
        return {'sent': False, 'reason': 'Email credentials not configured'}

    recipients = [r for r in [VET_EMAIL, MANAGER_EMAIL] if r]
    if not recipients:
        return {'sent': False, 'reason': 'No recipient emails configured'}

    sent_to = []
    errors  = []
    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(POULBOT_EMAIL, POULBOT_EMAIL_PASSWORD)
            for addr in recipients:
                try:
                    msg = MIMEMultipart('alternative')
                    msg['Subject'] = subject
                    msg['From']    = f'PoulBot Monitor <{POULBOT_EMAIL}>'
                    msg['To']      = addr
                    msg.attach(MIMEText(html_body, 'html'))
                    server.sendmail(POULBOT_EMAIL, addr, msg.as_string())
                    sent_to.append(addr)
                except Exception as e:
                    errors.append(f'{addr}: {e}')
    except Exception as e:
        return {'sent': False, 'reason': str(e)}

    return {'sent': len(sent_to) > 0, 'sent_to': sent_to, 'errors': errors}


# ═══════════════════════════════════════════════════════
# ENDPOINT 4 : DISEASE REPORT + EMAIL
# ═══════════════════════════════════════════════════════
# ENDPOINT — SEND REPORT WITH PDF ATTACHMENT (called by Flutter agent)
# ═══════════════════════════════════════════════════════

@app.route('/agent/send-report-with-pdf', methods=['POST'])
def send_report_with_pdf():
    """Receive PDF + email data from Flutter, send via Gmail SMTP with attachment."""
    if not POULBOT_EMAIL or not POULBOT_EMAIL_PASSWORD:
        return jsonify({'success': False, 'error': 'Email credentials not configured'}), 503

    recipients = [r for r in [VET_EMAIL, MANAGER_EMAIL] if r]
    if not recipients:
        return jsonify({'success': False, 'error': 'No recipient emails configured'}), 400

    subject  = request.form.get('subject', '[PoulBot] Daily Health Report')
    body_txt = request.form.get('body', '')
    pdf_file = request.files.get('pdf')

    try:
        from email.mime.base import MIMEBase
        from email import encoders as email_encoders

        msg = MIMEMultipart()
        msg['From']    = f'PoulBot Monitor <{POULBOT_EMAIL}>'
        msg['To']      = ', '.join(recipients)
        msg['Subject'] = subject
        msg.attach(MIMEText(body_txt, 'plain'))

        if pdf_file:
            pdf_bytes = pdf_file.read()
            part = MIMEBase('application', 'octet-stream')
            part.set_payload(pdf_bytes)
            email_encoders.encode_base64(part)
            part.add_header(
                'Content-Disposition',
                'attachment; filename="PoulBot_Report.pdf"'
            )
            msg.attach(part)

        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(POULBOT_EMAIL, POULBOT_EMAIL_PASSWORD)
            server.sendmail(POULBOT_EMAIL, recipients, msg.as_string())

        return jsonify({
            'success':  True,
            'sent_to':  recipients,
            'has_pdf':  pdf_file is not None,
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ═══════════════════════════════════════════════════════

@app.route('/agent/disease-report', methods=['POST'])
def agent_disease_report():
    """Run disease detection, generate AI report, send email."""

    report_data = {}
    ai_analysis = 'No camera image was provided; report based on system status only.'

    # ── Step 1 : run anomaly detection if image provided ──
    if 'image' in request.files and model_chicken and model_disease:
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            request.files['image'].save(tmp.name)
            temp_path = tmp.name
        try:
            img = cv2.imread(temp_path)
            if img is not None:
                results = model_chicken.predict(img, conf=CONF_CHICKEN, iou=0.4, agnostic_nms=True, verbose=False)[0]
                chickens = []
                if results.boxes is not None:
                    for box in results.boxes:
                        x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
                        crop = img[y1:y2, x1:x2]
                        if crop.size == 0:
                            continue
                        cls_r = model_disease.predict(crop, verbose=False)[0]
                        top_idx = int(cls_r.probs.top1)
                        disease = model_disease.names[top_idx]
                        conf    = float(cls_r.probs.top1conf)
                        chickens.append({
                            'maladie': disease,
                            'confiance': round(conf, 2),
                            'is_healthy': disease.lower() in ['healthy', 'normal', 'sain']
                        })
                diseases_count = Counter(c['maladie'] for c in chickens)
                nb_malades     = sum(1 for c in chickens if not c['is_healthy'])
                report_data = {
                    'nb_poules_total':   len(chickens),
                    'nb_poules_malades': nb_malades,
                    'nb_poules_saines':  len(chickens) - nb_malades,
                    'maladies_detectees': dict(diseases_count),
                    'severity': 'critique' if nb_malades > 5 else ('attention' if nb_malades > 0 else 'ok')
                }
        finally:
            try:
                os.unlink(temp_path)
            except:
                pass

    # ── Step 2 : Claude generates English analysis ────────
    if claude_client:
        try:
            analysis_prompt = f"""You are a veterinary AI assistant for a poultry farm.
Based on this detection data, write a concise English analysis (3-4 sentences)
and practical recommendations for the farm manager.

Detection data: {json.dumps(report_data) if report_data else 'No image analysis available'}

Write ONLY the analysis paragraph, no JSON, no titles."""

            resp = claude_client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=300,
                messages=[{"role": "user", "content": analysis_prompt}]
            )
            ai_analysis = resp.content[0].text.strip()
        except Exception as e:
            ai_analysis = f'AI analysis unavailable: {e}'

    # ── Step 3 : build and send HTML email ───────────────
    severity = report_data.get('severity', 'ok').upper()
    subject  = f'[PoulBot] Disease Report — {severity} — {datetime.now().strftime("%Y-%m-%d %H:%M")}'
    html     = build_report_html(report_data, ai_analysis)
    email_result = send_report_emails(html, subject)

    # ── Step 4 : spoken English response ─────────────────
    total = report_data.get('nb_poules_total', 0)
    sick  = report_data.get('nb_poules_malades', 0)
    if email_result.get('sent'):
        spoken = (f'Disease report sent by email. {total} chickens scanned, '
                  f'{sick} anomalies detected.' if total else
                  'Disease report sent by email to veterinarian and manager.')
    else:
        spoken = 'Report generated but email could not be sent. Check SMTP credentials.'

    return jsonify({
        'success': True,
        'intent':  'report',
        'response': spoken,
        'report_data': report_data,
        'ai_analysis': ai_analysis,
        'email': email_result
    })


# ═══════════════════════════════════════════════════════
# ENDPOINT 5 : DAILY REPORT (manual trigger)
# ═══════════════════════════════════════════════════════

@app.route('/agent/daily-report', methods=['POST'])
def agent_daily_report():
    """Manually trigger the daily report: detect diseases + send email."""
    import requests as _req
    try:
        if latest_frame_path and os.path.exists(latest_frame_path):
            with open(latest_frame_path, 'rb') as f:
                r = _req.post(
                    'http://localhost:5000/agent/disease-report',
                    files={'image': ('frame.jpg', f, 'image/jpeg')},
                    timeout=60,
                )
        else:
            r = _req.post('http://localhost:5000/agent/disease-report', timeout=60)
        rj = r.json()
        return jsonify({
            'success':     True,
            'triggered':   'manual',
            'response':    rj.get('response', 'Daily report generated.'),
            'report_data': rj.get('report_data', {}),
            'email':       rj.get('email', {}),
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ═══════════════════════════════════════════════════════
# ENDPOINT CAMERA FRAME CACHE
# ═══════════════════════════════════════════════════════

FRAME_CACHE_PATH = '/tmp/poulbot_latest_frame.jpg'

@app.route('/camera/frame', methods=['POST'])
def save_camera_frame():
    global latest_frame_path
    if 'image' not in request.files:
        return jsonify({'error': 'No image'}), 400
    request.files['image'].save(FRAME_CACHE_PATH)
    latest_frame_path = FRAME_CACHE_PATH
    return jsonify({'success': True, 'path': latest_frame_path})

# ═══════════════════════════════════════════════════════
# ENDPOINT AGENT STATUS (auto-alert polling)
# ═══════════════════════════════════════════════════════

@app.route('/agent/status', methods=['GET'])
def agent_status():
    """Return current alert state + key metrics from last Flutter context."""
    sick       = last_ctx.get('sick_chickens', 0)
    total_ch   = last_ctx.get('total_detections', 0)
    obs        = last_ctx.get('total_obstacles', 0)
    obs_names  = last_ctx.get('last_obstacles', [])
    has_data   = last_ctx.get('has_data', False)
    traveled   = last_ctx.get('distance_traveled', 0.0)
    alerts     = []

    if has_data and sick > 3:
        alerts.append({
            'type':    'sick_chickens',
            'message': f'Alert! {sick} sick chickens detected.',
            'level':   'critical',
        })
    if obs > 0 and last_ctx.get('has_obstacle_data'):
        names_str = ', '.join(obs_names[:3]) if obs_names else 'unknown'
        alerts.append({
            'type':    'obstacles',
            'message': f'Warning! {obs} obstacle(s) detected: {names_str}.',
            'level':   'warning',
        })

    return jsonify({
        'alerts':           alerts,
        'has_alert':        len(alerts) > 0,
        'sick_count':       sick,
        'last_chickens':    total_ch,
        'obstacle_count':   obs,
        'last_obstacles':   obs_names,
        'distance_traveled': traveled,
        'has_data':         has_data,
    })


# ═══════════════════════════════════════════════════════
# ENDPOINT AGENT HISTORY
# ═══════════════════════════════════════════════════════

@app.route('/agent/history', methods=['GET'])
def agent_history():
    """Return last 50 conversation entries."""
    try:
        if HISTORY_PATH.exists():
            entries = json.loads(HISTORY_PATH.read_text())
            return jsonify({'history': list(reversed(entries[-50:]))})
    except Exception:
        pass
    return jsonify({'history': []})


# ═══════════════════════════════════════════════════════
# ENDPOINT HEALTH & HOME
# ═══════════════════════════════════════════════════════

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'ok',
        'service': 'PoulBot Detection API',
        'version': '1.0',
        'models': {
            'obstacles_v3': model_obstacles is not None,
            'chicken_detection': model_chicken is not None,
            'disease_classification': model_disease is not None
        },
        'claude': claude_client is not None,
        'endpoints': [
            'POST /detect/obstacles',
            'POST /detect/anomalies',
            'POST /agent/command',
            'POST /agent/disease-report',
            'POST /agent/send-report-with-pdf',
            'POST /agent/daily-report',
            'GET  /agent/status',
            'GET  /agent/history',
            'GET  /health',
        ]
    })


@app.route('/', methods=['GET'])
def home():
    return jsonify({
        'name': 'PoulBot Detection API',
        'version': '1.0',
        'endpoints': {
            'GET /health': 'Vérifier le statut',
            'POST /detect/obstacles': 'Détecter obstacles',
            'POST /detect/anomalies': 'Détecter maladies poules',
            'POST /agent/command': 'Commande utilisateur'
        }
    })


# ═══════════════════════════════════════════════════════
# DÉMARRAGE
# ═══════════════════════════════════════════════════════

if __name__ == '__main__':
    print("\n" + "="*55)
    print("🚀 PoulBot Detection API démarrée")
    print("="*55)
    print("\n📡 Endpoints :")
    print("   GET  http://localhost:5000/health")
    print("   POST http://localhost:5000/detect/obstacles")
    print("   POST http://localhost:5000/detect/anomalies")
    print("   POST http://localhost:5000/agent/command")
    print("   POST http://localhost:5000/agent/disease-report")
    print("   POST http://localhost:5000/agent/daily-report")
    print("   GET  http://localhost:5000/agent/status")
    print("   GET  http://localhost:5000/agent/history")
    print("\n💡 Pour tester :")
    print('   curl http://localhost:5000/health')
    print("\n⚠️  Garde ce terminal OUVERT pendant les tests !")
    print("="*55 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=False)
