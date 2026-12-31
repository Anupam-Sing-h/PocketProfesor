"""Measure the large-library browser flow on the isolated synthetic API."""

import argparse
import json
from http.client import HTTPConnection
from pathlib import Path
from uuid import UUID

from harness import ORIGIN, run, wait_for
from run import StudyBrowser

LESSONS = 1205
STUDY = '/study/30000000-0000-4000-8000-000000001205'
RECENT = 'Synthetic lesson 1205'
ARCHIVE = 'Deep archive 100%_*'
TABLES = ('work', 'daily_usage', 'pdf_batch_attempts', 'provider_spend_reservations')


def seed(identity, sql):
    owner = str(UUID(identity['owner']))
    count = sql(f"""INSERT INTO public.contents (owner_id, id, title, source_type, status, raw_text, created_at)
        SELECT '{owner}', ('30000000-0000-4000-8000-' || lpad(n::text, 12, '0'))::uuid,
          CASE WHEN n = 1 THEN '{ARCHIVE}' ELSE 'Synthetic lesson ' || lpad(n::text,4,'0') END,
          CASE WHEN n % 3 = 0 THEN 'youtube' ELSE 'pdf' END, 'ready', repeat('synthetic text ', 1800),
          '2026-12-20T00:00:00Z'::timestamptz + (n / 30) * interval '1 minute'
        FROM generate_series(1,{LESSONS}) n;
        INSERT INTO study_usage.daily_usage VALUES ('2026-12-20', 'retained', 1, 1, 10, 20);
        INSERT INTO study_usage.work VALUES ('retained', '/process-pdf', 'prior', 'import', 'hash', 0, 'lease', true);
        INSERT INTO study_usage.pdf_batch_attempts VALUES ('retained', '/process-pdf', 'prior', 0);
        INSERT INTO study_usage.provider_spend_reservations VALUES (
            '80000000-0000-4000-8000-000000000001', '2026-12-20', 'retained', '/process-pdf', 'prior', 'fixture', 1
        );
        SELECT count(*) FROM public.contents WHERE owner_id='{owner}'""")
    assert count.splitlines()[-1] == str(LESSONS)


def meter(sql):
    return [sql(f"SELECT count(*), md5(jsonb_agg(to_jsonb(t))::text) FROM study_usage.{table} AS t") for table in TABLES]


def metrics(browser):
    return browser.evaluate("""performance.getEntriesByType('resource').flatMap(entry => {
        const url = new URL(entry.name);
        if (url.origin !== location.origin || !url.pathname.startsWith('/api/')) return [];
        return [{path: url.pathname, query: url.search, bytes: entry.decodedBodySize}];
    })""")


def items(browser):
    return browser.evaluate("[...document.querySelectorAll('a[href^=\"/study/\"]')].map(a => a.getAttribute('href'))")


def fetch(browser, path):
    result = browser.send('Runtime.evaluate', awaitPromise=True, returnByValue=True, expression=f"""(async () => {{
        const response = await fetch({json.dumps(path)}, {{cache: 'no-store', headers: {{
            Authorization: `Bearer ${{sessionStorage.getItem('pocketprofessor.accessToken')}}`
        }}}});
        const text = await response.text();
        const body = JSON.parse(text);
        return {{status: response.status, bytes: new TextEncoder().encode(text).length,
            cache: response.headers.get('Cache-Control'), rows: body.contents?.length,
            hasRawText: text.includes('"raw_text"'), hasDeckOrHistory: /"(questions|messages|flashcards)"/.test(text)}};
    }})()""")
    assert 'exceptionDetails' not in result
    return result['result']['value']


def input_search(browser, text):
    assert browser.evaluate(f"""(() => {{
        const input = document.querySelector('input[aria-label="Search content"]');
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, {json.dumps(text)});
        input.dispatchEvent(new Event('input', {{bubbles: true}}));
        return Boolean(input);
    }})()""")


def sign_in(browser, identity):
    wait_for(lambda: browser.evaluate('document.readyState') == 'complete'
             and browser.text('Sign in to PocketProfesor'), 'loaded sign-in page')
    credentials = json.dumps({key: identity[key] for key in ('email', 'password')})
    result = browser.send('Runtime.evaluate', awaitPromise=True, returnByValue=True, expression=f"""(async () => {{
        const response = await fetch('http://127.0.0.1:55431/auth/v1/token?grant_type=password', {{
            method: 'POST', headers: {{apikey: 'synthetic', 'Content-Type': 'application/json'}},
            body: JSON.stringify({credentials}), credentials: 'omit', cache: 'no-store'
        }});
        if (response.ok) {{
            sessionStorage.setItem('pocketprofessor.accessToken', (await response.json()).access_token);
            window.dispatchEvent(new Event('pocketprofessor:session'));
        }}
        return response.status;
    }})()""")
    assert result.get('result', {}).get('value') == 200, 'synthetic auth did not sign in'


def second_account(sql):
    account = {'email': 'offline-other@example.invalid', 'password': 'synthetic-library-owner-two'}
    with_connection = HTTPConnection('127.0.0.1', 55431, timeout=10)
    try:
        with_connection.request('POST', '/auth/v1/admin/users', json.dumps(account),
                                {'Content-Type': 'application/json', 'apikey': 'sb_secret_offline'})
        response = with_connection.getresponse()
        assert response.status == 200
        owner = str(UUID(json.load(response)['id']))
    finally:
        with_connection.close()
    sql(f"INSERT INTO public.contents (owner_id,title,source_type,status,raw_text) VALUES ('{owner}','Other account only','pdf','ready','synthetic')")
    return account


def trial(browser, _pdf, identity, sql, _uploads, _docker_exec):
    seed(identity, sql)
    retained = meter(sql)
    other = second_account(sql)
    browser.send('Page.navigate', url=ORIGIN + '/')
    sign_in(browser, identity)
    wait_for(lambda: browser.text(RECENT) and metrics(browser), 'signed-in Home summaries')
    home = metrics(browser)
    assert len(home) == 1 and home[0]['query'] == '?limit=3' and len(items(browser)) == 3
    print(json.dumps({'home': home}), flush=True)
    browser.send('Page.navigate', url=ORIGIN + '/library')
    wait_for(lambda: browser.text('Content Library') and len(items(browser)) == 24 and metrics(browser), '24 library cards')
    first = items(browser)
    library = metrics(browser)
    assert len(library) == 1 and library[0]['path'] == '/api/content-summaries/page'
    legacy = fetch(browser, '/api/content-summaries')
    assert 24 < legacy['rows'] <= LESSONS and legacy['bytes'] > library[0]['bytes'] * 20
    print(json.dumps({'library': library, 'legacy_library': legacy}), flush=True)
    browser.click('Next page')
    second = wait_for(lambda: (rows := items(browser)) and rows != first and len(rows) == 24 and rows, 'second page')
    assert not set(first) & set(second) and browser.text('Synthetic lesson 1181')
    browser.click('Previous page')
    wait_for(lambda: items(browser) == first, 'previous cursor')
    assert fetch(browser, '/api/content-summaries/page?before_id=30000000-0000-4000-8000-000000001205')['status'] == 422
    filtered = fetch(browser, '/api/content-summaries/page?q=100%25_*&source_type=pdf')
    assert filtered['rows'] == 1 and not filtered['hasRawText'] and filtered['cache'] == 'private, no-store'
    input_search(browser, '100%_*')
    wait_for(lambda: browser.text(ARCHIVE) and len(items(browser)) == 1, 'literal search beyond the first page')
    browser.evaluate('document.querySelector(\'[role="tab"][aria-selected="true"]\').focus()')
    browser.key('ArrowRight')
    wait_for(lambda: browser.text('No results found'), 'server-side source filter')
    browser.key('ArrowRight')
    wait_for(lambda: browser.text(ARCHIVE), 'source filter reset')
    browser.send('Page.navigate', url=ORIGIN + STUDY)
    wait_for(lambda: browser.text('Document Preview') and metrics(browser), 'aggregate Study overview')
    study = metrics(browser)
    assert len(study) == 1 and study[0]['path'].startswith('/api/study-overview/')
    profile = fetch(browser, study[0]['path'])
    assert not profile['hasRawText'] and not profile['hasDeckOrHistory'] and profile['cache'] == 'private, no-store'
    browser.send('Page.navigate', url=ORIGIN + '/library')
    wait_for(lambda: browser.text('Content Library') and browser.text(RECENT), 'reopened library')
    browser.evaluate(f"document.querySelector({json.dumps('button[aria-label="Delete ' + RECENT + '"]')}).click()")
    browser.click('Delete Permanently')
    wait_for(lambda: not browser.text(RECENT) and len(items(browser)) == 24, 'deleted row replaced with next result')
    old_origin = browser.evaluate('performance.timeOrigin')
    browser.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true})); true")
    wait_for(lambda: browser.evaluate('performance.timeOrigin') != old_origin and len(items(browser)) == 24, 'private snapshot revalidated')
    assert not browser.text(RECENT)
    browser.click('Sign out')
    wait_for(lambda: browser.text('Sign in to PocketProfesor') and not browser.text('Synthetic lesson'), 'signed-out page')
    browser.send('Page.navigate', url=ORIGIN + '/library')
    wait_for(lambda: browser.evaluate('location.pathname') == '/library' and browser.text('Sign in to PocketProfesor'), 'second sign-in')
    sign_in(browser, other)
    wait_for(lambda: browser.text('Other account only'), 'second account library')
    assert len(items(browser)) == 1 and not browser.text('Synthetic lesson')
    assert meter(sql) == retained and all(row.startswith('1|') for row in retained)
    result = {'library_size': LESSONS, 'home': home, 'legacy_library': legacy, 'library': library, 'study': study,
              'literal_search_size': filtered['bytes'], 'retained_meter_rows': len(retained),
              'cursor_filter_delete_account_checks': True, 'same_lesson_url': STUDY}
    print(json.dumps(result), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--chromium', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    run(image=args.image, chrome=args.chromium.resolve(strict=True), output=output,
        browser_type=StudyBrowser, trial=trial, intercept=None)
