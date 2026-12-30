import engineio.async_drivers.threading

from flask import Flask, Blueprint, g, make_response, render_template, request, url_for, redirect
from flask_socketio import SocketIO, join_room, leave_room
import subprocess
import psutil
from pathlib import Path
from threading import Lock, Thread
from configparser import ConfigParser
import re
import os
import sys
import json
import requests

from util import util
from util import paper
from util import vanilla
from util import soulshale
from util import server as s
from util import java
from util import properties
from util import i18n
from util.err import ServerCreationError

util.environament_validate()

BASE_DIR = util.get_base_dir()
SERVERS_DIR = BASE_DIR / 'servers'

SERVERS_DIR.mkdir(exist_ok=True)

if getattr(sys, 'frozen', False):
    TEMP_BASE_DIR = Path(sys._MEIPASS) # type: ignore
    app = Flask(
        __name__,
        template_folder=str(TEMP_BASE_DIR / 'templates'),
        static_folder=str(TEMP_BASE_DIR / 'static')
    )
else:
    app = Flask(__name__)
app.config['TEMPLATES_AUTO_RELOAD'] = True  # picks up template edits without a debug reloader

LANG_COOKIE = 'pijadmin_lang'

# All page (HTML-rendering) routes live under this blueprint so every page URL
# carries an explicit /<lang_code>/ prefix, e.g. /es/server/asd or /en/server/asd.
pages = Blueprint('pages', __name__, url_prefix='/<lang_code>')


@app.before_request
def default_lang():
    # Fallback for non-blueprint routes (API, sockets) hit before pages.url_value_preprocessor runs.
    if not hasattr(g, 'lang'):
        g.lang = i18n.resolve_language(request.cookies.get(LANG_COOKIE))


@app.after_request
def remember_lang(response):
    lang = getattr(g, 'lang', None)
    if lang:
        response.set_cookie(LANG_COOKIE, lang, max_age=30 * 24 * 60 * 60)
    return response


@app.context_processor
def inject_i18n():
    lang = getattr(g, 'lang', i18n.DEFAULT_LANGUAGE)
    return {
        't': lambda key_path: i18n.translate(lang, key_path),
        'lang_code': lang,
        'translations_json': json.dumps(i18n.load_translations(lang)),
        'supported_languages': i18n.SUPPORTED_LANGUAGES
    }


@pages.url_value_preprocessor
def pull_lang_code(endpoint, values):
    lang_code = values.pop('lang_code', None) if values else None
    g.lang = i18n.resolve_language(lang_code)


@pages.url_defaults
def add_lang_code(endpoint, values):
    if 'lang_code' not in values:
        values['lang_code'] = getattr(g, 'lang', i18n.DEFAULT_LANGUAGE)


def detect_lang():
    lang = request.cookies.get(LANG_COOKIE)
    if lang not in i18n.SUPPORTED_LANGUAGES:
        lang = request.accept_languages.best_match(i18n.SUPPORTED_LANGUAGES) or i18n.DEFAULT_LANGUAGE
    return lang


@app.route('/')
def root_redirect():
    return redirect(url_for('pages.index', lang_code=detect_lang()))


@app.route('/index')
def index_redirect():
    return redirect(url_for('pages.index', lang_code=detect_lang()))


@app.route('/server')
def server_redirect_no_lang():
    return redirect(url_for('pages.index', lang_code=detect_lang()))


@app.route('/server/new')
def new_server_redirect():
    return redirect(url_for('pages.new_server', lang_code=detect_lang()))


@app.route('/server/<server_name>')
def server_redirect_lang(server_name):
    return redirect(url_for('pages.server', lang_code=detect_lang(), server_name=server_name))


socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    logger=False,
    engineio_logger=False,
    async_mode='threading'
)

# process is a dict that contains all servers in execution as 'server_name': subprocess
process: dict[str, subprocess.Popen | None] = {}
monitor: dict[str, psutil.Process | None] = {}
# status is a dict that contains status of all servers in execution stored with their PID
# 0 or not being in the dict means the server is off, 0.5 means it is starting, 1 means it is ready
status: dict[str, int | float] = {}
connected_clients = set()
clients_lock = Lock()

def stream_server_logs(server_name, process_obj):
    """Background thread to read Java logs without blocking Socket.IO."""
    try:
        for line in iter(process_obj.stdout.readline, ''):
            match = re.search(r'Done \((\d+(?:\.\d+)?)s\)!', line)
            if match:
                server_ready(server_name, process_obj, match.group(1))
            if not line:
                break

            socketio.emit(
                'console_output',
                {
                    'serverName': server_name,
                    'line': line
                },
                to=server_name
            )

    finally:
        process_obj.stdout.close()

def server_ready(server_name, process_obj, time):
    status[process_obj.pid] = 1
    clients_emit('server_ready', {'time': time}, server_name)
    clients_emit('server_status', {'status': status[process_obj.pid]}, server_name)

def transmitir_metricas(server_name, process_obj):
    """Hilo de fondo para medir uso de RAM y CPU."""
    server_monitor = monitor.get(server_name)
    assert(server_monitor)

    while process_obj and process_obj.poll() is None:
        try:
            if monitor is None:
                break
            ram = round(server_monitor.memory_info().rss / (1024 * 1024), 1)
            cpu = server_monitor.cpu_percent(interval=None)
            clients_emit('system_metrics', {'ram': ram, 'cpu': cpu}, server_name)
        except Exception:
            break
        socketio.sleep(2)

def search_servers():
    servers = []
    for item in SERVERS_DIR.iterdir():
        if not item.is_dir():
            continue
        if not item.stem == 'server':
            continue
        servers.append(item)
    return servers if servers else None

@app.route('/set_sfw_mode', methods=['POST'])
def set_sfw_mode():
    sfw_mode = request.form.get('sfw_mode', 'false')
    response = make_response({'status':'success','sfw_mode':sfw_mode}, 200)
    response.set_cookie('sfw_mode', sfw_mode, max_age=30*24*60*60)
    return response

@pages.route('/')
def index():
    servers = search_servers()
    sfw_mode = request.cookies.get('sfw_mode', 'false').strip('"') == 'true'
    return render_template('index.html', servers=servers, sfw_mode=sfw_mode)

@pages.route('/index')
def index_alias():
    return index()

@pages.route('/server')
def server_redirect():
    return redirect(url_for('pages.index'))

@pages.route('/server/new')
def new_server():
    sfw_mode = request.cookies.get('sfw_mode', 'false').strip('"') == 'true'
    return render_template('new_server.html', sfw_mode=sfw_mode)

@app.route('/update_properties', methods=['POST'])
def update_properties():
    properties_ = properties.validate_and_map(json.loads(request.form.get('properties')))
    print(properties_)
    server_name = request.form.get('serverName')
    
    try:
        for key, value in properties_.items():
            properties.set_server_property(key, value, SERVERS_DIR / ('server.' + server_name) / 'server.properties')
    except Exception as e:
        print(e)
        return {'status': 'error', 'message': str(e)}
    return {'status': 'ok'}

@app.route('/api/servers/versions/<software>', methods=['GET'])
def api_get_versions(software):
    """Get available versions for a given software."""
    software = software.lower()
    
    try:
        if software == 'vanilla':
            url = 'https://launchermeta.mojang.com/mc/game/version_manifest.json'
            r = requests.get(url, timeout=5)
            if not r.ok:
                return {'error': 'Failed to fetch Vanilla versions'}, 500
            versions = [v['id'] for v in r.json()['versions'] if v['type'] == 'release']
            return {'versions': versions}
        
        elif software == 'paper':
            versions, channels = paper.get_versions()
            return {'versions': versions, 'channels': channels}
        
        elif software == 'soulshale':
            versions, channels = soulshale.get_versions()
            return {'versions': versions, 'channels': channels}
        
        else:
            return {'error': 'Unknown software'}, 400
            
    except requests.exceptions.RequestException as e:
        return {'error': f'Network error: {str(e)}'}, 500
    except Exception as e:
        return {'error': str(e)}, 500

@app.route('/api/servers/new', methods=['POST'])
def api_new_server():
    request_dict = request.get_json()
    name = request_dict.get('name', '').lower()
    version = request_dict.get('version', '')
    software = request_dict.get('software', '').lower()
    try:
        s.new_server(name, version, software)
    except Exception as e:
        print(e)
        if isinstance(e, ServerCreationError):
            return {
                'ok': 'false',
                'error': e.error,
                'message': e.args[0]
            }, e.code
        return {
            'ok': 'false',
            'error': 'server_creation_failed',
            'message': str(e)
        }, 500
    return {
        'ok': 'true',
        'message': 'Server created successfully'
    }, 200

@app.route('/api/servers/delete', methods=['POST'])
def api_delete_server():
    server_name = str(request.get_json()['serverName'])
    try:
        util.delete_server(server_name)
    except Exception as e:
        print(e)
        return '', 500
    return '', 200

def provider_error_code(e):
    """Error code for the plain exceptions raised by the download providers, if known."""
    message = str(e)
    if message == 'invalid version':
        return 'invalid_version'
    if message.startswith('Paper servers'):
        return 'paper_error'
    if message.startswith('Mojang servers'):
        return 'mojang_error'
    return None

@app.route('/api/servers/change_version', methods=['POST'])
def api_change_version():
    data = request.get_json()
    try:
        stop_server({'serverName': data['serverName']})
        s.change_server_version(data['serverName'], data['newVersion'])
        util.del_conf_java(data['serverName'])
    except ServerCreationError as e:
        print(e)
        return {'status': 'error', 'error': e.error, 'message': e.args[0]}, e.code
    except Exception as e:
        print(e)
        return {'status': 'error', 'error': provider_error_code(e), 'message': str(e)}, 500
    return {'status': 'ok'}

@app.route('/api/servers/change_software', methods=['POST'])
def api_change_software():
    data = request.get_json()
    try:
        stop_server({'serverName': data['serverName']})
        s.change_server_software(data['serverName'], data['newSoftware'])
    except ServerCreationError as e:
        print(e)
        return {'status': 'error', 'error': e.error, 'message': e.args[0]}, e.code
    except Exception as e:
        return {'status': 'error', 'error': provider_error_code(e), 'message': str(e)}, 500
    return {'status': 'ok'}

@pages.route('/server/<server_name>')
def server(server_name):
    server = util.get_server_by_name(server_name)
    if not server:
        return render_template('404.html'), 404
    sfw_mode = request.cookies.get('sfw_mode', 'false').strip('"') == 'true'
    return render_template('server.html', server=server, server_name=server_name, sfw_mode=sfw_mode)

app.register_blueprint(pages)

def clients_emit(evento, data, server_name):
        socketio.emit(evento, data, to=server_name)

def emitir_estado_servidor(server_name, process_obj):
    status_ = None
    if process_obj is not None and process_obj.poll() is None:
        status_ = status.get(process_obj.pid)
    if status_ is None: status_ = 0
    clients_emit('server_status', {'status': status_}, server_name)

@socketio.on('join_server_room')
def handle_join_room(data):
    server_name = data.get('serverName')
    if not server_name:
        return
    
    join_room(server_name)
    print(f'Cliente {request.sid} se unió a la sala del servidor: {server_name}') # type: ignore

    emitir_estado_servidor(server_name, process.get(server_name))

@socketio.on('connect')
def handle_connect():
    with clients_lock:
        connected_clients.add(request.sid) # type: ignore

@socketio.on('disconnect')
def handle_disconnect():
    with clients_lock:
        connected_clients.discard(request.sid) # type: ignore

@socketio.on('start_server')
def handle_start(data):
    server_name = data['serverName']
    server = util.get_server_by_name(server_name)
    try:
        process[server_name]
    except KeyError:
        process[server_name] = None

    server_process = process[server_name]
    if server_process is None or server_process.poll() is not None: # type: ignore
        server_path = SERVERS_DIR / ('server.' + server_name)
        config = ConfigParser()
        config.read(server_path / '.conf')
        if not config['server']['software'] == 'soulshale':
            
            jar_path = server_path / 'server.jar'

<<<<<<< Updated upstream
=======
<<<<<<< HEAD
<<<<<<< Updated upstream
        try:
            assert(jar_path.exists())
        except AssertionError as e:
            return {'status': 'error', 'message': str(e)}
=======
>>>>>>> Stashed changes
            try:
                assert(jar_path.exists())
            except AssertionError as e:
                return {'status': 'error', 'message': str(e)}
<<<<<<< Updated upstream

            clients_emit('console_output', {'data': f'[Dashboard] Iniciando {jar_path.name}...\n'}, server_name)

=======
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c

            clients_emit('console_output', {'data': f'[Dashboard] Iniciando {jar_path.name}...\n'}, server_name)

<<<<<<< HEAD
        java_ = java.get_java(server_name)
        print(java_)
        if java_ == True:
            return {'status': 'error', 'message': 'Custom installation is not implemented yet'}
        if java_[1] is None:
            return {'status': 'installation_needed', 'message': f'java SDK v{java_[0]} needs to be installed', 'java_version': java_[0]}  # pedir confirmación de instalación
        if java_[1] is not None:
            if not java_[1].exists():
                return {'status': 'error', 'message': f'Java path {java_[1]} does not exist'}
        return confirm_start(server_name, str(java_[1]))
=======
            try:
                assert(jar_path.exists())
            except AssertionError:
                return {'status': 'error', 'error': 'missing_jar', 'message': f'{jar_path.name} not found'}

            clients_emit('console_output', {'key': 'console.starting_file', 'params': {'file': jar_path.name}}, server_name)

            java_ = java.get_java(server_name)
            print(java_)
            if java_ == True:
                return {'status': 'error', 'error': 'custom_java', 'message': 'Custom installation is not implemented yet'}
=======
>>>>>>> Stashed changes
            java_ = java.get_java(server_name)
            print(java_)
            if java_ == True:
                return {'status': 'error', 'message': 'Custom installation is not implemented yet'}
<<<<<<< Updated upstream
=======
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
            if java_[1] is None:
                return {'status': 'installation_needed', 'message': f'java SDK v{java_[0]} needs to be installed', 'java_version': java_[0]}  # pedir confirmación de instalación
            if java_[1] is not None:
                if not java_[1].exists():
<<<<<<< Updated upstream
=======
<<<<<<< HEAD
                    return {'status': 'error', 'error': 'java_path_missing', 'params': {'path': str(java_[1])}, 'message': f'Java path {java_[1]} does not exist'}
            return _confirm_start(server_name, str(java_[1]))
        else:
            start_soulshale_server(server_name)
>>>>>>> Stashed changes
=======
>>>>>>> Stashed changes
                    return {'status': 'error', 'message': f'Java path {java_[1]} does not exist'}
            return _confirm_start(server_name, str(java_[1]))
        else:
            start_soulshale_server(server_name)
<<<<<<< Updated upstream
=======
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
    else:
        clients_emit('console_output', {'key': 'console.already_running'}, server_name)
        return {'status': 'error', 'error': 'already_running', 'message': 'server was already in execution'}

def start_soulshale_server(server_name):
    global process, monitor
    exe_path = SERVERS_DIR / ('server.' + server_name) / 'server.exe'
    # Ejecutar directamente el .exe
    proc = subprocess.Popen(
        [str(exe_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        cwd=exe_path.parent,
        encoding='utf-8',
        errors='replace'
    )
    status[proc.pid] = 0.5
    process[server_name] = proc
    monitor = {server_name: psutil.Process(proc.pid)}
    emitir_estado_servidor(server_name, proc)
    
    # Usar la función propia de SocketIO para tareas en segundo plano
    socketio.start_background_task(stream_server_logs, server_name, proc)
    socketio.start_background_task(transmitir_metricas, server_name, proc)

    return {'status': 'ok'}


def start_soulshale_server(server_name):
    global process, monitor
    exe_path = SERVERS_DIR / ('server.' + server_name) / 'server.exe'
    # Ejecutar directamente el .exe
    proc = subprocess.Popen(
        [str(exe_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        cwd=exe_path.parent,
        encoding='utf-8',
        errors='replace'
    )
    status[proc.pid] = 0.5
    process[server_name] = proc
    monitor = {server_name: psutil.Process(proc.pid)}
    emitir_estado_servidor(server_name, proc)
    
    # Usar la función propia de SocketIO para tareas en segundo plano
    socketio.start_background_task(stream_server_logs, server_name, proc)
    socketio.start_background_task(transmitir_metricas, server_name, proc)

    return {'status': 'ok'}


@socketio.on('install_java')
def install_java(data):
    server_name = data['serverName']
    java_version = data['javaVersion']
    try:
        java_path = java.install_java(java_version, server_name)
        if not java_path:
<<<<<<< Updated upstream
            return {'status': 'error', 'message': f'Java installation failed'}
<<<<<<< Updated upstream
        return _confirm_start(server_name, str(java_path))
=======
<<<<<<< HEAD
        return confirm_start(server_name, str(java_path))
=======
            return {'status': 'error', 'error': 'java_install_failed', 'message': 'Java installation failed'}
        return _confirm_start(server_name, str(java_path))
>>>>>>> Stashed changes
=======
        return _confirm_start(server_name, str(java_path))
>>>>>>> d711ba17f34b168b3e2a7281626ae80aac832e3c
>>>>>>> Stashed changes
    except Exception as e:
        return {'status': 'error', 'message': str(e)}

def _confirm_start(server_name, java_path):
    global process, monitor
    jar_path = SERVERS_DIR / ('server.' + server_name) / 'server.jar'
    # Ejecutar Java con pipes y un flujo de buffer inmediato
    proc = subprocess.Popen(
        [java_path, '-Xmx2G', '-jar', str(jar_path), 'nogui'],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        cwd=jar_path.parent,
        encoding='utf-8',
        errors='replace'
    )
    status[proc.pid] = 0.5
    process[server_name] = proc
    monitor = {server_name: psutil.Process(proc.pid)}
    emitir_estado_servidor(server_name, proc)
    
    # Usar la función propia de SocketIO para tareas en segundo plano
    socketio.start_background_task(stream_server_logs, server_name, proc)
    socketio.start_background_task(transmitir_metricas, server_name, proc)

    return {'status': 'ok'}

@socketio.on('stop_server')
def stop_server(data):
    global process, monitor
    server_name = data['serverName']
    if not server_name:
        return {'status': 'error', 'message': 'no server name'}
    try:
        process[server_name]
    except KeyError:
        process[server_name] = None

    server_process = process[server_name]
    if server_process is None or server_process.poll() is not None: # type: ignore
        clients_emit('console_output', {'key': 'console.not_running'}, server_name)
        emitir_estado_servidor(server_name, server_process)
        return

    clients_emit('console_output', {'key': 'console.stopping'}, server_name)
    assert(isinstance(server_process, subprocess.Popen))

    try:
        # 1) Apagado limpio para Minecraft/Paper
        if server_process.stdin is not None:
            server_process.stdin.write("stop\n")
            server_process.stdin.flush()

        server_process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        # 2) Si no cierra, terminar forzado
        server_process.terminate()
        try:
            server_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_process.kill()
            server_process.wait()
    finally:
        monitor[server_name] = None
        process[server_name] = None
        emitir_estado_servidor(server_name, server_process)
        clients_emit('server_stopped', {}, server_name)

@socketio.on('send_command')
def handle_command(data):
    comando = data.get('command', '')
    server_name = data.get('serverName')
    if not server_name:
        return {'status': 'error', 'message': 'no server name'}
    server_process = process[server_name]

    try:
        assert(server_process)
    except AssertionError:
        return {'status': 'error', 'message': f'server {server_name} does not exist or is not running'}

    if process and server_process.poll() is None:
        try:
            if server_process.stdin is None:
                return
            server_process.stdin.write(f"{comando}\n")
            server_process.stdin.flush()
        except (BrokenPipeError, OSError) as e:
            print(f"Error enviando comando: {e}")
            clients_emit('console_output', {'key': 'console.command_error', 'params': {'error': str(e)}}, server_name)

if __name__ == '__main__':
    if not app.debug or os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        Thread(target=util.open_browser).start()
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, use_reloader=False)
