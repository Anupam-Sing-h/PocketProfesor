"""Drive the checked-out app in Chromium and read the isolated database back."""

import base64
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from threading import Thread
from uuid import uuid4

import fitz
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
ORIGIN = 'http://127.0.0.1:3001'
UPLOAD = 'Offline Lesson.pdf'
BOOT = """
set -euo pipefail
umask 077
test "$(ls /sys/class/net)" = lo
test ! -e .env
tar -xf -
export PGHOST=/work PGUSER=postgres PGDATABASE=pp_stage
initdb -U postgres -D data --no-locale -E UTF8 -A trust >/dev/null
pg_ctl -D data -l postgres.log -o "-k /work -c listen_addresses=''" -w start >/dev/null
createdb pp_stage
psql -Xq -v ON_ERROR_STOP=1 -f accounts-init.sql
supabase db reset --remote='postgresql://postgres@127.0.0.1:5432/pp_stage?host=%2Fwork&sslmode=disable' --no-seed --yes >migration.log 2>&1
psql -Xq -v ON_ERROR_STOP=1 -c 'CREATE ROLE api_meter LOGIN NOINHERIT; GRANT study_meter TO api_meter;'
export PGRST_DB_URI='postgresql://authenticator@/pp_stage?host=/work' PGRST_SERVER_HOST=127.0.0.1
export PGRST_SERVER_PORT=3000 PGRST_DB_ANON_ROLE=anon PGRST_DB_EXTRA_SEARCH_PATH=public,extensions
export PGRST_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
postgrest >postgrest.log 2>&1 &
exec python -Bu fixture-services.py serve
"""


def wait_for(check, label, *, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.25)
    raise RuntimeError(f'Timed out waiting for {label}.')


def shell(args, **kwargs):
    return subprocess.run(args, cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs).stdout


def container_files(fixture):
    rehearsal = ROOT / 'supabase/rehearsal'
    files = {name: (rehearsal / name).read_bytes() for name in (
        'accounts-init.sql', 'accounts.py', 'api_check.py', 'isolation.py', 'smoke_ids.py', 'smoke_isolation.py')}
    files['offline_gateway.py'] = (ROOT / 'supabase/staging/offline_gateway.py').read_bytes()
    files['fixture-services.py'] = (HERE / 'fixture-services.py').read_bytes()
    files['fixture.json'] = json.dumps(fixture).encode()
    for path in (ROOT / 'supabase/migrations').glob('*.sql'):
        files[f'supabase/migrations/{path.name}'] = path.read_bytes()
    files['supabase/config.toml'] = (ROOT / 'supabase/config.toml').read_bytes()
    for name in tracked('backend/app'):
        path = ROOT / name
        if path.suffix == '.py':
            files[path.relative_to(ROOT / 'backend').as_posix()] = path.read_bytes()
    buffer = BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for name, content in files.items():
            data = content.replace(b'\r\n', b'\n')
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, BytesIO(data))
    return buffer.getvalue()


def stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


@contextmanager
def temporary_chromium_profile(parent):
    """Remove a new browser profile after Windows releases its file handles."""
    profile = Path(mkdtemp(prefix='chromium-', dir=parent))
    browser_error = None
    try:
        yield profile
    except BaseException as error:
        browser_error = error
        raise
    finally:
        def remove_profile():
            try:
                shutil.rmtree(profile)
            except FileNotFoundError:
                if profile.exists():
                    return False
            except PermissionError:
                return False
            return True

        try:
            wait_for(remove_profile, 'temporary Chromium profile removal', seconds=8)
        except (OSError, RuntimeError) as error:
            if browser_error is None:
                raise
            browser_error.add_note(f'Chromium profile cleanup also failed ({type(error).__name__}).')


@contextmanager
def relay_server(port, docker_exec, uploads, intercept=None):
    class Relay(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def forward(self):
            if self.headers.get('Host') != f'127.0.0.1:{port}' or not self.path.startswith('/'):
                return self.send_error(400)
            origin = self.headers.get('Origin')
            if origin and origin != ORIGIN:
                return self.send_error(403)
            try:
                count = int(self.headers.get('Content-Length', '0'))
                assert 0 <= count <= 32768 and 'Transfer-Encoding' not in self.headers
                forwarded = {'Authorization', 'Content-Type', 'apikey', 'X-Study-Proxy', 'Idempotency-Key'}
                headers = {key: self.headers[key] for key in forwarded if key in self.headers}
                payload = {'method': self.command, 'path': self.path, 'headers': headers,
                           'body': base64.b64encode(self.rfile.read(count)).decode()}
                answer = json.loads(docker_exec('python', '-B', 'fixture-services.py', 'relay', str(port),
                                                data=json.dumps(payload).encode()))
                if intercept and port == 8001:
                    answer = intercept(payload, answer)
            except (ValueError, AssertionError, RuntimeError, subprocess.SubprocessError):
                # The intentionally stopped worker can be between listeners.
                return self.send_error(502)
            if self.command == 'POST' and self.path == '/process-pdf':
                uploads.append({'request_key': headers['Idempotency-Key'], 'http': answer['status']})
            body = base64.b64decode(answer['body'])
            self.send_response(answer['status'])
            if origin:
                self.send_header('Access-Control-Allow-Origin', ORIGIN)
            for name, value in answer['headers'].items():
                self.send_header(name, value)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            if self.headers.get('Origin') != ORIGIN or not self.path.startswith('/auth/v1/'):
                return self.send_error(403)
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', ORIGIN)
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'apikey, content-type, authorization')
            self.end_headers()

        do_GET = do_POST = forward

        def do_DELETE(self):
            if port == 8001 and self.path.startswith('/contents/'):
                return self.forward()
            return self.send_error(405)

    class LocalRelay(ThreadingHTTPServer):
        def handle_error(self, request, address):
            if not isinstance(sys.exception(), (BrokenPipeError, ConnectionResetError)):
                super().handle_error(request, address)

    with LocalRelay(('127.0.0.1', port), Relay) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join(timeout=5)


def get(port, path, headers=None):
    conn = HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.request('GET', path, headers=headers or {})
        response = conn.getresponse()
        return response.status, response.read()
    except OSError:
        return 0, b''
    finally:
        conn.close()


class Browser:
    def __init__(self, url, port, output):
        self.debugger_url = url
        self.debugger_port = port
        self.socket = self.connect_debugger()
        self.counter = 0
        self.output = output
        self.file_chooser = None

    def connect_debugger(self):
        url, port = self.debugger_url, self.debugger_port
        assert url.startswith(f'ws://127.0.0.1:{port}/devtools/page/')
        direct = socket.create_connection(('127.0.0.1', port), timeout=5)
        try:
            return connect(url, sock=direct, open_timeout=5, max_size=12_000_000)
        except Exception:
            direct.close()
            raise

    def send(self, method, **params):
        self.counter += 1
        self.socket.send(json.dumps({'id': self.counter, 'method': method, 'params': params}))
        while True:
            response = json.loads(self.socket.recv(timeout=12))
            if response.get('method') == 'Page.fileChooserOpened':
                self.file_chooser = response['params']
            if response.get('id') == self.counter:
                if 'error' in response:
                    raise RuntimeError(f'Chromium refused {method}.')
                return response.get('result', {})

    def evaluate(self, expression):
        result = self.send('Runtime.evaluate', expression=expression, returnByValue=True)
        if 'exceptionDetails' in result:
            raise RuntimeError('Chromium could not evaluate the browser assertion.')
        return result['result'].get('value')

    def text(self, value):
        return self.evaluate(f'document.body?.innerText.includes({json.dumps(value)}) ?? false')

    def click(self, label):
        found = self.evaluate(f'''(() => {{
            const button = [...document.querySelectorAll('button')].find(e => e.textContent.trim() === {json.dumps(label)});
            if (!button || button.disabled) return false;
            button.click(); return true;
        }})()''')
        assert found, f'Button not available: {label}'

    def screenshot(self, name):
        data = self.send('Page.captureScreenshot', format='png')['data']
        (self.output / name).write_bytes(base64.b64decode(data))


def database_snapshot(sql):
    return json.loads(sql("""
        SELECT json_build_object(
          'lessons', (SELECT coalesce(json_agg(json_build_object('id', id, 'status', status, 'title', title)), '[]') FROM contents),
          'jobs', (SELECT coalesce(json_agg(json_build_object('request_id', request_id, 'content_id', content_id)), '[]') FROM ingestion_jobs),
          'chunks', (SELECT coalesce(json_agg(json_build_object('index', chunk_index, 'digest', md5(to_jsonb(c)::text)) ORDER BY chunk_index), '[]') FROM chunks c),
          'usage', (SELECT coalesce(json_agg(json_build_object('scope', CASE WHEN owner='' THEN 'shared' ELSE 'user' END,
                    'requests', requests, 'jobs', jobs, 'tokens', tokens, 'upload_bytes', upload_bytes) ORDER BY owner), '[]') FROM study_usage.daily_usage),
          'meter_work', (SELECT count(*) FROM study_usage.work),
          'batch_receipts', (SELECT count(*) FROM study_usage.pdf_batch_attempts),
          'active_leases', (SELECT count(*) FROM study_usage.work WHERE expires_at > extract(epoch FROM clock_timestamp())));
    """))


def tracked(directory):
    data = shell(['git', 'ls-files', '-z', '--', directory], timeout=10)
    return [name for name in data.decode('utf-8').split('\0') if name]


def chrome_command(chrome, profile):
    command = [str(chrome), '--headless', '--disable-background-networking', '--no-first-run',
               '--disable-component-update', '--disable-sync', '--disable-quic',
               '--proxy-server=http://127.0.0.1:9', '--proxy-bypass-list=127.0.0.1',
               '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
               '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0',
               f'--user-data-dir={profile}', 'about:blank']
    if sys.platform == 'linux' and os.environ.get('GITHUB_ACTIONS') == 'true':
        # Only the disposable browser on a GitHub-hosted runner uses this flag.
        command.insert(1, '--no-sandbox')
    return command


def run(*, image, chrome, output, browser_type, trial, intercept):
    revision = shell(['git', 'rev-parse', 'HEAD'], timeout=10).decode().strip()
    fixture = {'owner': str(uuid4()), 'email': 'offline-learner@example.invalid',
               'password': secrets.token_urlsafe(24), 'proxy': secrets.token_hex(32)}
    container_name = f'pp-phase4-browser-{uuid4().hex[:12]}'
    clean_env = {key: os.environ[key] for key in ('SystemRoot', 'PATH', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'LOCALAPPDATA', 'USERPROFILE')
                 if key in os.environ}
    web_env = dict(clean_env, APP_MODE='synthetic-staging', NEXT_PUBLIC_APP_MODE='synthetic-staging',
                   NEXT_PUBLIC_SUPABASE_URL='http://127.0.0.1:55431', NEXT_PUBLIC_SUPABASE_ANON_KEY='synthetic',
                   BACKEND_URL='http://127.0.0.1:8001', NEXT_PUBLIC_API_URL='/api', NEXT_TELEMETRY_DISABLED='1',
                   STAGING_PROXY_SECRET=fixture['proxy'])
    with TemporaryDirectory(prefix='browser-', dir=output) as folder:
        scratch = Path(folder).resolve()
        assert scratch.parent == output
        docker_config = scratch / 'docker-config'
        docker_config.mkdir()
        endpoint = 'npipe:////./pipe/dockerDesktopLinuxEngine' if os.name == 'nt' else 'unix:///var/run/docker.sock'
        docker = ['docker', '--host', endpoint, '--config', str(docker_config)]
        if subprocess.run([*docker, 'image', 'inspect', image], env=clean_env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15).returncode:
            raise RuntimeError('The local Docker engine or cached rehearsal image is unavailable.')

        def docker_exec(*args, data=None, check=True):
            p = subprocess.run([*docker, 'exec', '-i', container_name, *args], cwd=ROOT, input=data,
                               capture_output=True, env=clean_env, timeout=32)
            if p.returncode and check:
                raise RuntimeError(f'Isolated fixture readback failed for {args[0]}.')
            return None if p.returncode else p.stdout

        def sql(statement):
            return docker_exec('psql', '-h', '/work', '-U', 'postgres', '-d', 'pp_stage', '-XAtq',
                               '-v', 'ON_ERROR_STOP=1', '-c', statement).decode().strip()

        def stop_container():
            subprocess.run([*docker, 'stop', '--time', '5', container_name], env=clean_env, capture_output=True, timeout=20)
            def removed():
                details = subprocess.run([*docker, 'ps', '-a', '--filter', f'name=^{container_name}$', '--format', '{{.Names}}'],
                                         env=clean_env, capture_output=True, check=True, timeout=15)
                return not details.stdout.strip()

            wait_for(removed, 'automatic disposable container removal', seconds=15)

        for name in tracked('frontend'):
            path = ROOT / name
            if path.name.startswith('.env'):
                continue
            assert path.resolve().is_relative_to(ROOT / 'frontend')
            destination = scratch / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
        frontend = scratch / 'frontend'
        junction = frontend / 'node_modules'
        deps = ROOT / 'frontend/node_modules'
        if os.name == 'nt':
            shell(['pwsh', '-NoProfile', '-Command',
                   'New-Item -ItemType Junction -Path $env:PP_BROWSER_JUNCTION -Target $env:PP_BROWSER_DEPS | Out-Null'],
                  env=dict(clean_env, PP_BROWSER_JUNCTION=str(junction), PP_BROWSER_DEPS=str(deps)),
                  timeout=20)
        else:
            junction.symlink_to(deps, target_is_directory=True)
        assert (junction / 'next/dist/bin/next').is_file()
        try:
            pdf_path = scratch / UPLOAD
            from app.services.synthetic_lessons import COORDINATES

            with fitz.open() as document:
                for page in COORDINATES.pages:
                    assert document.new_page().insert_textbox((54, 54, 540, 160), page) >= 0
                document.save(pdf_path)
            with ExitStack() as stack:
                fixture_log = stack.enter_context((output / 'fixture.log').open('wb'))
                container = subprocess.Popen([*docker, 'run', '--pull=never', '--rm', '-i', '--network=none',
                                              '--cap-drop=ALL', '--security-opt=no-new-privileges', '--name', container_name,
                                              '--label=pp0.rehearsal=local', '--entrypoint=/bin/bash', image, '-ec', BOOT],
                                             cwd=ROOT, env=clean_env, stdin=subprocess.PIPE, stdout=fixture_log,
                                             stderr=subprocess.STDOUT)
                stack.callback(stop_process, container)
                stack.callback(stop_container)
                container.stdin.write(container_files(fixture))
                container.stdin.close()
                uploads = []
                stack.enter_context(relay_server(55431, docker_exec, uploads))
                stack.enter_context(relay_server(8001, docker_exec, uploads, intercept))

                next_cli = str(junction / 'next/dist/bin/next')
                with (output / 'frontend-build.log').open('wb') as build_log:
                    subprocess.run(['node', next_cli, 'build'], cwd=frontend, env=web_env, stdout=build_log,
                                   stderr=subprocess.STDOUT, check=True, timeout=300)
                print('The checked-out Next.js frontend built with the synthetic configuration.', flush=True)
                web_log = stack.enter_context((output / 'frontend.log').open('wb'))
                web = subprocess.Popen(['node', next_cli, 'start', '-H', '127.0.0.1', '-p', '3001'],
                                       cwd=frontend, env=web_env, stdout=web_log, stderr=subprocess.STDOUT)
                stack.callback(stop_process, web)
                wait_for(lambda: get(3001, '/')[0] == 200, 'Next.js readiness', seconds=40)
                wait_for(lambda: get(8001, '/ready', {'X-Study-Proxy': fixture['proxy']})[0] == 200,
                         'isolated FastAPI readiness', seconds=90)

                profile = stack.enter_context(temporary_chromium_profile(scratch))
                browser_log = stack.enter_context((output / 'chromium.log').open('wb'))
                chrome_runner = subprocess.Popen(chrome_command(chrome, profile), cwd=scratch, env=clean_env,
                                                  stdout=browser_log, stderr=subprocess.STDOUT)
                stack.callback(stop_process, chrome_runner)
                port_file = profile / 'DevToolsActivePort'
                wait_for(port_file.is_file, 'the dedicated Chromium debug endpoint')
                port = int(port_file.read_text(encoding='ascii').splitlines()[0])
                listing = wait_for(lambda: get(port, '/json/list')[1], 'the Chromium tab')
                tab = next(entry for entry in json.loads(listing) if entry['type'] == 'page')
                browser = browser_type(tab['webSocketDebuggerUrl'], port, output)
                stack.callback(browser.socket.close)

                def close_browser():
                    if chrome_runner.poll() is None:
                        try:
                            browser.send('Browser.close')
                        except (OSError, ConnectionClosed, TimeoutError):
                            pass
                        try:
                            chrome_runner.wait(timeout=8)
                        except subprocess.TimeoutExpired:
                            pass

                stack.callback(close_browser)
                result = trial(browser, pdf_path, fixture, sql, uploads, docker_exec)
        finally:
            if os.name == 'nt':
                junction.rmdir()
            else:
                junction.unlink()
    result.update(revision=revision, cleanup_verified=True, docker_network='none', auth='synthetic local gateway')
    (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'outcome': 'PASSED', 'same_lesson_url': result.get('same_lesson_url'),
                      'unique_chunks': len(result.get('after', {}).get('chunks', [])), 'cleanup_verified': True}), flush=True)

