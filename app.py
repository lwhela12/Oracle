import os
import re
import json
from flask import Flask, request, jsonify, send_from_directory, Response, stream_with_context
from flask_cors import CORS
from admin_routes import init_admin
from astrology.routes import blueprint as astrology_blueprint, reject_astrology_chat
from astrology.place_routes import blueprint as astrology_places_blueprint
from oracle_logic import GeminiOracle
from telemetry import begin, emit, enabled, flush, reading_details, reading_prepared, track_reading

app = Flask(__name__, static_folder='static')
# Public reading APIs retain their existing cross-origin behavior. Admin routes
# never participate in this policy, including errors and unknown routes.
CORS(app, resources={r"^/(?:init|chat|session/clear|analytics/config|analytics/visit)(?:/.*)?$": {"origins": "*"}})
init_admin(app)
app.register_blueprint(astrology_blueprint)
app.register_blueprint(astrology_places_blueprint)

# Lazy initialization for serverless environments
_oracle = None

def format_api_error(err):
    """Sanitizes sensitive API keys and provides actionable diagnostic guidance."""
    err_str = str(err)
    err_str = re.sub(r'AIzaSy[A-Za-z0-9_-]{33}', '[REDACTED_KEY]', err_str)
    if 'CONSUMER_SUSPENDED' in err_str or 'has been suspended' in err_str:
        return (
            "Google Gemini API Key Suspended: The configured GEMINI_API_KEY was suspended/revoked by Google. "
            "Please generate a fresh key at https://aistudio.google.com/apikey and update GEMINI_API_KEY in your Vercel Project Settings."
        )
    elif 'API_KEY_INVALID' in err_str or 'API key not valid' in err_str:
        return (
            "Invalid Google Gemini API Key: Please check GEMINI_API_KEY in your Vercel Project Settings."
        )
    return err_str

def get_oracle():
    """Get or create the Oracle instance (lazy initialization)."""
    global _oracle
    if _oracle is None:
        _oracle = GeminiOracle()
    return _oracle


def determine_mode(message, explicit_mode=None):
    """Determines divination mode from explicit param or intelligent keyword parsing."""
    if explicit_mode and explicit_mode in ['tarot', 'iching', 'runes', 'number', 'oracle']:
        return explicit_mode

    msg = (message or '').lower().strip()
    if any(k in msg for k in ['tarot', 'card', 'cards', 'spread', 'celtic']):
        return 'tarot'
    elif any(k in msg for k in ['i ching', 'iching', 'hexagram', 'changing lines', 'book of changes']):
        return 'iching'
    elif any(k in msg for k in ['rune', 'runes', 'futhark', 'norse']):
        return 'runes'
    elif any(k in msg for k in ['number', 'numerology', 'quantum number']):
        return 'number'
    return 'oracle'


@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


@app.route('/privacy')
@app.route('/privacy/')
def privacy_page():
    return send_from_directory(app.static_folder, 'privacy.html')


@app.route('/robots.txt')
def robots_txt():
    return send_from_directory(app.static_folder, 'robots.txt', mimetype='text/plain')


@app.route('/sitemap.xml')
def sitemap_xml():
    return send_from_directory(app.static_folder, 'sitemap.xml', mimetype='application/xml')


@app.errorhandler(404)
def page_not_found(_error):
    if request.path.startswith(('/api/', '/analytics/', '/session/')) or (
        request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html
    ):
        return jsonify({'error': 'Not found'}), 404
    return send_from_directory(app.static_folder, '404.html'), 404


@app.get('/astrology/')
def astrology_page():
    if os.getenv('ORACLE_ASTROLOGY_ENABLED') != '1':
        return '', 404
    response = send_from_directory(app.static_folder, 'astrology/index.html')
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory(app.static_folder, filename)


@app.route('/analytics/config')
def analytics_config():
    response = jsonify({'enabled': enabled()})
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.route('/analytics/visit', methods=['POST'])
def analytics_visit():
    if request.content_length and request.content_length > 1024:
        return '', 413
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return '', 400
    state = begin(data)
    if state['visitor_id']:
        emit('app_opened')
        flush(state)
    return '', 204


@app.route('/init', methods=['GET', 'POST'])
def init():
    try:
        oracle = get_oracle()
        return jsonify({
            'response': f"Welcome, seeker. I am {oracle.name}. What mysteries do you wish to unravel?",
            'terminate': False
        })
    except ValueError as e:
        return jsonify({
            'response': f"Configuration Error: {str(e)}",
            'terminate': True,
            'error': True
        }), 500
    except Exception as e:
        return jsonify({
            'response': f"Initialization error: {str(e)}",
            'terminate': True,
            'error': True
        }), 500


@app.route('/session/clear', methods=['POST'])
def session_clear():
    data = request.get_json(silent=True) or {}
    session_id = data.get('session_id', 'default')
    try:
        oracle = get_oracle()
        oracle.clear_history(session_id)
        return jsonify({'status': 'cleared', 'session_id': session_id})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/chat', methods=['POST'])
@track_reading
def chat():
    rejected = reject_astrology_chat()
    if rejected is not None:
        return rejected
    try:
        oracle = get_oracle()
    except ValueError as e:
        return jsonify({
            'response': f"Configuration Error: {str(e)}",
            'terminate': True,
            'error': True
        }), 500

    data = request.get_json(silent=True) or {}
    user_message = data.get('message', '').strip()
    session_id = data.get('session_id', 'default')
    spread_type = data.get('spread_type', '3-card')
    explicit_mode = data.get('mode')

    # Exit keywords
    if user_message.lower() in ['quit', 'exit', 'bye']:
        oracle.clear_history(session_id)
        return jsonify({'response': f"{oracle.name}: Blessings on your path.", 'terminate': True})

    allow_reversals = data.get('allow_reversals', True)
    include_wyrd = data.get('include_wyrd', False)

    mode = determine_mode(user_message, explicit_mode)
    reading_details(mode, spread_type)

    try:
        if mode == 'tarot':
            tarot_data = oracle.tarot_response_structured(user_message, spread_type or '3-card', session_id=session_id)
            return jsonify({
                'response': tarot_data['text'],
                'cards': tarot_data['cards'],
                'positions': tarot_data['positions'],
                'spread_type': tarot_data['spread_type'],
                'type': 'tarot',
                'terminate': False
            })

        elif mode == 'iching':
            iching_data = oracle.iching_response(user_message, session_id=session_id)
            return jsonify({
                'response': iching_data['text'],
                'hexagram': iching_data['hexagram'],
                'type': 'iching',
                'terminate': False
            })

        elif mode == 'runes':
            rune_spread = spread_type if spread_type else 'norns'
            runes_data = oracle.runes_response(
                user_message,
                spread_type=rune_spread,
                allow_reversals=allow_reversals,
                include_wyrd=include_wyrd,
                session_id=session_id
            )
            return jsonify({
                'response': runes_data['text'],
                'runes': runes_data['runes'],
                'positions': runes_data['positions'],
                'spread_type': runes_data['spread_type'],
                'spread_name': runes_data['spread_name'],
                'type': 'runes',
                'terminate': False
            })

        else:
            prep = oracle.prepare_number_reading(user_message)
            metadata = reading_prepared()
            response = oracle.send_chat(prep['prompt'], session_id=session_id)
            return jsonify({'response': response, 'type': 'oracle',
                            'quantum_number': prep['quantum_number'],
                            'terminate': False, **metadata})

    except Exception as e:
        clean_err = format_api_error(e)
        return jsonify({
            'response': f"The mists cloud the vision: {clean_err}",
            'terminate': False,
            'error': True
        }), 500


@app.route('/chat/stream', methods=['POST'])
@track_reading
def chat_stream():
    rejected = reject_astrology_chat()
    if rejected is not None:
        return rejected
    try:
        oracle = get_oracle()
    except ValueError as e:
        def error_gen(error=str(e)):
            yield f"event: error\ndata: {json.dumps({'error': error})}\n\n"
        return Response(error_gen(), mimetype='text/event-stream')

    data = request.get_json(silent=True) or {}
    user_message = data.get('message', '').strip()
    session_id = data.get('session_id', 'default')
    spread_type = data.get('spread_type')
    explicit_mode = data.get('mode')
    allow_reversals = data.get('allow_reversals', True)
    include_wyrd = data.get('include_wyrd', False)

    # Exit check
    if user_message.lower() in ['quit', 'exit', 'bye']:
        oracle.clear_history(session_id)
        def exit_gen():
            yield f"event: metadata\ndata: {json.dumps({'type': 'oracle', 'terminate': True})}\n\n"
            yield f"event: token\ndata: {json.dumps({'token': f'{oracle.name}: Blessings on your path.'})}\n\n"
            yield f"event: done\ndata: {json.dumps({'done': True})}\n\n"
        return Response(exit_gen(), mimetype='text/event-stream')

    mode = determine_mode(user_message, explicit_mode)
    reading_details(mode, spread_type)

    # Prepare reading symbols & prompt
    if mode == 'tarot':
        prep = oracle.prepare_tarot_reading(user_message, spread_type or '3-card')
        metadata = {
            'type': 'tarot',
            'cards': prep['cards'],
            'positions': prep['positions'],
            'spread_type': prep['spread_type']
        }
        prompt = prep['prompt']
    elif mode == 'iching':
        prep = oracle.prepare_iching_reading(user_input=user_message)
        metadata = {
            'type': 'iching',
            'hexagram': prep['hexagram']
        }
        prompt = prep['prompt']
    elif mode == 'runes':
        rune_spread = spread_type if spread_type else 'norns'
        prep = oracle.prepare_runes_reading(
            user_message,
            spread_type=rune_spread,
            allow_reversals=allow_reversals,
            include_wyrd=include_wyrd
        )
        metadata = {
            'type': 'runes',
            'runes': prep['runes'],
            'positions': prep['positions'],
            'spread_type': prep['spread_type'],
            'spread_name': prep['spread_name']
        }
        prompt = prep['prompt']
    else:
        prep = oracle.prepare_number_reading(user_message)
        metadata = {
            'type': 'oracle',
            'quantum_number': prep['quantum_number']
        }
        prompt = prep['prompt']

    metadata.update(reading_prepared())

    def generate():
        try:
            # 1. Send metadata first so UI immediately updates visuals (cards/hexagram/runes)
            yield f"event: metadata\ndata: {json.dumps(metadata)}\n\n"

            # 2. Stream tokens as they are produced by Gemini 3.8 Flash
            for token in oracle.stream_chat(prompt, session_id=session_id):
                yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"

            # 3. Done signal
            yield f"event: done\ndata: {json.dumps({'done': True})}\n\n"
        except Exception as err:
            clean_err = format_api_error(err)
            yield f"event: error\ndata: {json.dumps({'error': clean_err})}\n\n"

    # No explicit Connection header: it is invalid on HTTP/2 and kept Vercel from closing the response after the done event.
    return Response(stream_with_context(generate()), mimetype='text/event-stream', headers={
        'Cache-Control': 'no-cache',
        'X-Accel-Buffering': 'no'
    })


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    app.run(host='0.0.0.0', port=port)


