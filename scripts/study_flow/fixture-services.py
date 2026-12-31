"""Run the real API against the isolated rehearsal database and synthetic gateway."""

import base64
import json
import os
import subprocess
import sys
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread


def relay():
    port = int(sys.argv[2])
    assert port in (55431, 8001)
    incoming = json.load(sys.stdin)
    with_connection = HTTPConnection('127.0.0.1', port, timeout=25)
    try:
        with_connection.request(incoming['method'], incoming['path'], base64.b64decode(incoming['body']), incoming['headers'])
        response = with_connection.getresponse()
        headers = {name: value for name in ('Content-Type', 'Retry-After', 'X-Usage-Reset', 'X-Usage-Warning')
                   if (value := response.getheader(name)) is not None}
        print(json.dumps({'status': response.status, 'headers': headers, 'body': base64.b64encode(response.read()).decode()}))
    finally:
        with_connection.close()


def worker(interrupt):
    import uvicorn
    from app import usage
    from app.services import embedding_service

    original = usage._pdf_checkpoint
    embed = embedding_service.client.models.embed_content

    def checkpoint(reservation, action, payload=None):
        original(reservation, action, payload)
        if interrupt and action == 'batch':
            Path('checkpoint-committed').write_text(reservation.request_id, encoding='ascii')
            os._exit(73)

    def count_embedding(**kwargs):
        with Path('embedding-calls').open('a', encoding='ascii') as log:
            log.write('synthetic embedding\n')
        return embed(**kwargs)

    usage._pdf_checkpoint = checkpoint
    embedding_service.client.models.embed_content = count_embedding
    uvicorn.run('app.main:app', host='127.0.0.1', port=8001, access_log=False)


def serve():
    import psycopg
    from api_check import RestProxyServer
    from offline_gateway import Gateway

    fixture = json.loads(Path('fixture.json').read_text(encoding='utf-8'))
    with psycopg.connect('postgresql://postgres@/pp_stage?host=/work') as db:
        db.execute('INSERT INTO auth.users (id) VALUES (%s)', (fixture['owner'],))
    Gateway.users[fixture['email']] = {key: fixture[key] for key in ('email', 'password')}
    Gateway.users[fixture['email']]['id'] = fixture['owner']
    os.environ.update(APP_MODE='synthetic-staging', SUPABASE_URL='http://127.0.0.1:55431',
                      SUPABASE_ANON_KEY='synthetic', FRONTEND_URL='http://127.0.0.1:3001',
                      STAGING_PROXY_SECRET=fixture['proxy'], USAGE_USER_DAILY_REQUESTS='5',
                      USAGE_GLOBAL_DAILY_REQUESTS='5',
                      USAGE_DATABASE_URL='postgresql://api_meter@/pp_stage?host=/work')
    with RestProxyServer(('127.0.0.1', 55431), Gateway) as gateway:
        thread = Thread(target=gateway.serve_forever, daemon=True)
        thread.start()
        started = [sys.executable, '-B', __file__]
        phase = subprocess.run([*started, 'interrupt'], check=False)
        assert phase.returncode == 73, 'Unexpected first worker exit'
        Path('worker-exited').touch()
        subprocess.run([*started, 'resume'], check=True)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'relay':
        relay()
    elif mode == 'serve':
        serve()
    else:
        assert mode in ('interrupt', 'resume')
        worker(mode == 'interrupt')
