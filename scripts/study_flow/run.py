"""Run the browser study regression against disposable local services."""

import argparse
import base64
import json
import time
from pathlib import Path
from uuid import UUID

from harness import Browser, ORIGIN, UPLOAD, database_snapshot, run, wait_for
from app.services.synthetic_lessons import COORDINATES

FIRST_PASSAGE = COORDINATES.pages[0].split(". ", 1)[0]

class KeyboardBrowser(Browser):
    def __init__(self, *args):
        super().__init__(*args)
        self.picker_keys = []
        self.send('Page.enable')
        self.send('Emulation.setDeviceMetricsOverride', width=800, height=820, deviceScaleFactor=1, mobile=False)
        self.send('Page.setInterceptFileChooserDialog', enabled=True)

    def key(self, key, *, shift=False):
        code, number = {'Tab': ('Tab', 9), 'Enter': ('Enter', 13), ' ': ('Space', 32), 'Escape': ('Escape', 27)}[key]
        params = {'key': key, 'code': code, 'windowsVirtualKeyCode': number, 'nativeVirtualKeyCode': number,
                  'modifiers': 8 if shift else 0}
        if key in ('Enter', ' '):
            character = '\r' if key == 'Enter' else key
            self.send('Input.dispatchKeyEvent', type='keyDown', text=character, unmodifiedText=character, **params)
        else:
            self.send('Input.dispatchKeyEvent', type='rawKeyDown', **params)
        self.send('Input.dispatchKeyEvent', type='keyUp', **params)

    def focused(self, selector):
        return self.evaluate(f'document.activeElement?.matches({json.dumps(selector)}) ?? false')

    def select_pdf(self, path):
        home = self.evaluate('location.pathname === "/"')
        self.tab_to('button[aria-labelledby="pdf-picker-label"]' if home else 'input[type="file"]')
        if home:
            assert self.evaluate('document.activeElement.matches(":focus-visible")')
            assert self.evaluate('parseFloat(getComputedStyle(document.activeElement).outlineWidth) >= 2')
        self.send('Page.setInterceptFileChooserDialog', enabled=True)
        self.file_chooser = None
        key = 'Enter' if not self.picker_keys else ' '
        self.key(key)

        def chooser():
            self.evaluate('true')
            return self.file_chooser

        opened = wait_for(chooser, 'the native PDF file chooser opened by keyboard', seconds=7)
        assert opened['mode'] == 'selectSingle' and opened['backendNodeId']
        self.send('DOM.setFileInputFiles', backendNodeId=opened['backendNodeId'], files=[str(path)])
        self.picker_keys.append('Enter' if key == 'Enter' else 'Space')


def sign_in(browser, identity):
    browser.tab_to('#email')
    browser.send('Input.insertText', text=identity['email'])
    browser.key('Tab')
    assert browser.focused('#password')
    browser.send('Input.insertText', text=identity['password'])
    browser.key('Enter')


def resume_pdf(browser, path, identity, sql, uploads, docker_exec):
    before = database_snapshot(sql)
    assert before == {'lessons': [], 'jobs': [], 'chunks': [], 'usage': [], 'meter_work': 0,
                      'batch_receipts': 0, 'active_leases': 0}
    browser.send('Page.navigate', url=ORIGIN)
    wait_for(lambda: browser.evaluate('document.readyState') == 'complete' and browser.text('Sign in to PocketProfesor'),
             'the actual sign-in form')
    sign_in(browser, identity)
    wait_for(lambda: browser.text('Synthetic staging'), 'the signed-in upload page')
    print('Chromium signed in through the local fixture and reached the PDF upload form.', flush=True)
    browser.select_pdf(path)
    wait_for(lambda: browser.text(UPLOAD), 'the selected PDF')
    browser.click('Upload & Process')
    wait_for(lambda: browser.evaluate('location.pathname.startsWith("/study/")'), 'the lesson opened by the first upload')
    first_path = browser.evaluate('location.pathname')
    wait_for(lambda: docker_exec('test', '-f', 'worker-exited', check=False) is not None, 'the interrupted worker exit')
    checkpoint = database_snapshot(sql)
    assert len(checkpoint['jobs']) == len(checkpoint['lessons']) == 1
    lesson = checkpoint['lessons'][0]
    assert first_path == '/study/' + lesson['id'] and lesson['status'] == 'processing'
    assert [item['index'] for item in checkpoint['chunks']] == [0, 1]
    assert checkpoint['active_leases'] == checkpoint['batch_receipts'] == checkpoint['meter_work'] == 1
    assert len(uploads) == 1 and uploads[0]['request_key'] == checkpoint['jobs'][0]['request_id']
    assert docker_exec('cat', 'checkpoint-committed').decode().strip() == uploads[0]['request_key']
    assert docker_exec('cat', 'embedding-calls').decode().splitlines() == ['synthetic embedding']
    print('The first worker exited after committing two chunks and one synthetic debit.', flush=True)

    first_document = browser.evaluate('performance.timeOrigin')
    browser.send('Page.reload', ignoreCache=True)
    wait_for(lambda: browser.evaluate('performance.timeOrigin') != first_document and browser.text('Resume PDF upload'),
             'the refreshed lesson with a resume action')
    assert browser.evaluate('location.pathname') == first_path
    assert browser.evaluate('document.querySelector("input[type=file]").files.length') == 0 and len(uploads) == 1
    browser.screenshot('resume-after-refresh.png')
    request_key = uploads[0]['request_key']
    assert str(UUID(request_key)) == request_key
    # Advance only this disposable fixture's dead worker lease to avoid a 15-minute wait.
    assert sql(f"UPDATE study_usage.work SET expires_at=0 WHERE request_id='{request_key}' AND NOT completed RETURNING request_id") == request_key
    browser.select_pdf(path)
    browser.click('Resume PDF upload')
    wait_for(lambda: browser.text('Document Preview') and not browser.text('is currently being processed'), 'the ready lesson after resume', seconds=45)
    assert browser.evaluate('location.pathname') == first_path
    assert len(uploads) == 2 and uploads[1] == {'request_key': request_key, 'http': 200}
    ready = database_snapshot(sql)
    assert ready['lessons'] == [{**lesson, 'status': 'ready'}] and ready['jobs'] == checkpoint['jobs']
    assert ready['chunks'] == checkpoint['chunks'] and ready['active_leases'] == 0
    assert ready['meter_work'] == ready['batch_receipts'] == 1 and ready['usage'] == checkpoint['usage']
    assert ready['usage'] == [{'scope': scope, 'requests': 1, 'jobs': 1, 'tokens': 8,
                               'upload_bytes': path.stat().st_size} for scope in ('shared', 'user')]
    assert docker_exec('cat', 'embedding-calls').decode().splitlines() == ['synthetic embedding']
    print('The refreshed lesson resumed from the same request key, with identical chunks and usage.', flush=True)
    browser.screenshot('ready-lesson.png')

    assert browser.picker_keys == ['Enter', 'Space']
    return first_path, ready


MUTATIONS = ('/generate-flashcards', '/generate-quiz', '/quiz/evaluate', '/chat')
faults = {'/generate-flashcards', '/quiz/evaluate', '/chat'}
requests = []


def intercept(payload, answer):
    path = payload['path']
    if payload['method'] != 'POST' or path not in MUTATIONS:
        return answer
    sent = json.loads(base64.b64decode(payload['body']))
    row = {'path': path, 'request_id': sent['request_id'], 'upstream_http': answer['status']}
    for key in ('session_id', 'version_id', 'answers'):
        if key in sent:
            row[key] = sent[key]
    if answer['status'] == 200 and path in faults:
        faults.remove(path)
        time.sleep(0.35)
        if path == '/chat':
            sse = base64.b64decode(answer['body'])
            completion = b'data: {"type": "done"}'
            if completion in sse:
                answer['body'] = base64.b64encode(sse.split(completion, 1)[0]).decode()
                row['fault'] = 'missing SSE completion after save'
        else:
            body = base64.b64encode(b'{"detail":"The local test dropped the saved response. Please retry."}').decode()
            answer = {'status': 503, 'headers': {'Content-Type': 'application/json'}, 'body': body}
            row['fault'] = 'HTTP 503 after save'
    row['browser_http'] = answer['status']
    requests.append(row)
    return answer


class StudyBrowser(KeyboardBrowser):
    def key(self, key, *, shift=False):
        codes = {'ArrowLeft': 37, 'ArrowRight': 39, 'ArrowDown': 40, '2': 50}
        if key not in codes:
            return super().key(key, shift=shift)
        number = codes[key]
        params = {'key': key, 'code': 'Digit2' if key == '2' else key, 'windowsVirtualKeyCode': number}
        for kind in ('rawKeyDown', 'keyUp'):
            self.send('Input.dispatchKeyEvent', type=kind, **params)

    def tab_to(self, selector):
        reverse = self.evaluate(f'''(() => {{
            const target = document.querySelector({json.dumps(selector)});
            const active = document.activeElement;
            return Boolean(target && active && active !== document.body &&
                (active.compareDocumentPosition(target) & Node.DOCUMENT_POSITION_PRECEDING));
        }})()''')
        for _ in range(35):
            if self.focused(selector):
                return
            self.key('Tab', shift=reverse)
        raise RuntimeError(f'The keyboard could not reach {selector}.')

    def button(self, label):
        self.evaluate('''document.querySelectorAll('[data-test-focus]').forEach(el => el.removeAttribute('data-test-focus'))''')
        selector = '[data-test-focus]'
        wait_for(lambda: self.evaluate(f'''(() => {{
            const button = [...document.querySelectorAll('button')].find(el =>
                (el.getAttribute('aria-label') || el.textContent.trim()) === {json.dumps(label)} &&
                el.getClientRects().length && !el.disabled && !el.closest('[aria-hidden=true]'));
            if (!button) return false;
            button.setAttribute('data-test-focus', '');
            return true;
        }})()'''), f'available button named {label}', seconds=5)
        self.tab_to(selector)
        self.key('Enter')

    def open_chat_sources(self):
        selector = '[aria-label="Chat transcript"] summary'
        wait_for(lambda: self.evaluate(f'''Boolean(document.querySelector({json.dumps(selector)})?.getClientRects().length)
            && document.querySelector('[role="status"].sr-only')?.textContent.trim() === 'Reply ready' '''),
                 'the finished chat reply and its source control')
        self.tab_to(selector)
        self.key('Enter')
        wait_for(lambda: self.evaluate('''document.querySelector('[aria-label="Chat transcript"] details')?.open'''),
                 'keyboard opened chat sources')

    def reload_saved_progress(self, lesson_path, lines):
        def restored():
            return self.evaluate('location.pathname') == lesson_path and all(self.text(line) for line in lines)

        wait_for(restored, 'saved study progress')
        original_document = self.evaluate('performance.timeOrigin')
        self.send('Page.reload', ignoreCache=True)
        wait_for(lambda: self.evaluate('performance.timeOrigin') != original_document and restored(),
                 'saved progress after a full browser reload')

    def viewport(self, width, height):
        self.send('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=width < 600)
        wait_for(lambda: self.evaluate('innerWidth') == width, 'viewport resize')

    def visible_box(self, selector):
        self.evaluate(f'document.querySelector({json.dumps(selector)})?.scrollIntoView({{block: "center"}})')

        def fit():
            rect = self.evaluate(f'''(() => {{
            const el = document.querySelector({json.dumps(selector)});
            if (!el) return null;
            const box = el.getBoundingClientRect();
            return [box.left, box.top, box.right, box.bottom, innerWidth, innerHeight];
            }})()''')
            if rect:
                left, top, right, bottom, width, height = rect
                if -1 <= left < right <= width + 1 and -1 <= top < bottom <= height + 1:
                    return rect

        return wait_for(fit, f'{selector} inside the viewport', seconds=6)

    def point(self, selector):
        left, top, right, bottom, *_ = self.visible_box(selector)
        point = {'x': (left + right) / 2, 'y': (top + bottom) / 2}
        assert self.evaluate(f'Boolean(document.elementFromPoint({point["x"]}, {point["y"]})?.closest({json.dumps(selector)}))')
        return point

    def tap(self, selector):
        self.send('Input.synthesizeTapGesture', **self.point(selector), gestureSourceType='touch', duration=70)

    def click_at(self, selector):
        point = self.point(selector)
        for kind, buttons in (('mousePressed', 1), ('mouseReleased', 0)):
            self.send('Input.dispatchMouseEvent', type=kind, **point, button='left', buttons=buttons, clickCount=1)

    def mobile_activate(self, selector, activated):
        self.tap(selector)
        try:
            wait_for(activated, 'touch activation', seconds=1)
            return 'touch'
        except RuntimeError:
            self.send('Emulation.setTouchEmulationEnabled', enabled=False)
            self.click_at(selector)
            self.send('Emulation.setTouchEmulationEnabled', enabled=True, maxTouchPoints=1)
            wait_for(activated, 'pointer activation at mobile width')
            return 'pointer'

    def swipe_left(self, selector):
        left, top, right, bottom, *_ = self.visible_box(selector)
        y = (top + bottom) / 2
        self.send('Input.dispatchTouchEvent', type='touchStart', touchPoints=[{'x': right - 30, 'y': y}])
        for x in ((left + right) / 2, left + 30):
            self.send('Input.dispatchTouchEvent', type='touchMove', touchPoints=[{'x': x, 'y': y}])
        self.send('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])

    def fits_width(self):
        assert self.evaluate('document.documentElement.scrollWidth <= innerWidth')


def readback(sql):
    persisted = json.loads(sql("""
        SELECT json_build_object(
            'versions', (SELECT coalesce(json_agg(json_build_object('id', id, 'kind', kind, 'request_id', request_id) ORDER BY kind), '[]') FROM study_versions),
            'flashcards', (SELECT count(*) FROM flashcards),
            'quiz_items', (SELECT count(*) FROM quizzes),
            'attempts', (SELECT coalesce(json_agg(json_build_object('version_id', version_id, 'request_id', request_id, 'answers', answers, 'score', result->'score') ORDER BY id), '[]') FROM quiz_attempts),
            'chat', (SELECT coalesce(json_agg(json_build_object('id', id, 'session_id', session_id, 'request_id', request_id, 'role', role) ORDER BY role), '[]') FROM chat_history),
            'progress', (SELECT coalesce(json_agg(json_build_object('score', quiz_score, 'attempts', quiz_attempts)), '[]') FROM study_progress)
        )
    """))
    persisted.update(database_snapshot(sql))
    return persisted


def replay(path):
    original, retry = [row for row in requests if row['path'] == path][:2]
    keys = set(original) - {'fault', 'browser_http'}
    assert all(original[key] == retry[key] for key in keys), (original, retry)
    assert original.get('fault') and retry['browser_http'] == 200


def exercise(browser, pdf, identity, sql, uploads, docker_exec):
    lesson, pdf_ready = resume_pdf(browser, pdf, identity, sql, uploads, docker_exec)

    browser.send('Page.navigate', url=ORIGIN + lesson + '/flashcards')
    wait_for(lambda: browser.text('Generate Flashcards'), 'empty flashcard screen')
    browser.button('Generate Flashcards')
    wait_for(lambda: browser.text('Could not confirm generation'), 'flashcard generation error')
    committed_cards = readback(sql)
    assert committed_cards['flashcards'] == 12
    browser.button('Retry generation')
    flip = 'button[aria-label="Flip flashcard"]'
    wait_for(lambda: browser.focused(flip), 'focus on the new deck')
    assert readback(sql) == committed_cards
    replay('/generate-flashcards')
    browser.key(' ')
    assert browser.focused(flip) and browser.evaluate(f'document.querySelector({json.dumps(flip)}).ariaPressed') == 'true'
    browser.key('ArrowRight')
    browser.key('ArrowRight')
    assert browser.focused(flip) and browser.text('Card 3 of 12')
    browser.key('ArrowLeft')
    assert browser.focused(flip) and browser.text('Card 2 of 12')
    browser.viewport(320, 690)
    browser.send('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-motion', 'value': 'reduce'}])
    browser.send('Emulation.setTouchEmulationEnabled', enabled=True, maxTouchPoints=1)
    browser.swipe_left(flip)
    wait_for(lambda: browser.text('Card 3 of 12'), 'swipe advanced without flipping')
    assert browser.evaluate(f'document.querySelector({json.dumps(flip)}).ariaPressed') == 'false'
    time.sleep(0.4)
    mobile_inputs = {'flip': browser.mobile_activate(flip, lambda: browser.evaluate(
        f'document.querySelector({json.dumps(flip)}).ariaPressed') == 'true')}
    browser.fits_width()
    browser.screenshot('flashcards-320.png')
    browser.send('Emulation.setTouchEmulationEnabled', enabled=False)
    print(f'Flashcards passed generation replay, keyboard focus, swipe and {mobile_inputs["flip"]} flip at 320 pixels.', flush=True)

    browser.button('Back to study dashboard')
    wait_for(lambda: browser.text('Generate Quiz'), 'quiz generation action on the dashboard')
    browser.button('Generate Quiz')
    wait_for(lambda: browser.text('Question 1 of 8'), 'first quiz question')
    radio = '[role="radio"]'
    submitted = []

    def record_answer():
        selected = browser.evaluate("""(() => {
            const radio = document.querySelector('[role="radio"][aria-checked="true"]');
            return radio ? [radio.id.split('-option-')[0].replace('question-', ''), radio.closest('label').innerText.trim()] : null;
        })()""")
        assert selected and selected[1]
        submitted.append(selected)

    browser.tab_to(radio)
    browser.key(' ')
    browser.key('ArrowDown')
    wait_for(lambda: browser.focused('[role="radio"][id$="-option-1"][aria-checked="true"]'),
             'quick arrow key selected and focused the second answer', seconds=5)
    record_answer()
    browser.key('Enter')
    wait_for(lambda: browser.focused('h2[id^="question-"]') and browser.text('Question 2 of 8'), 'focus on the next question')
    browser.tab_to(radio)
    browser.key('2')
    assert browser.focused('[role="radio"][id$="-option-1"][aria-checked="true"]')
    record_answer()
    browser.key('Enter')
    browser.send('Emulation.setTouchEmulationEnabled', enabled=True, maxTouchPoints=1)
    mobile_inputs['quiz_options'] = []
    for question in range(3, 9):
        wait_for(lambda: browser.text(f'Question {question} of 8'), 'quiz position')
        mobile_inputs['quiz_options'].append(browser.mobile_activate('label[for$="-option-1"]', lambda: browser.evaluate(
            """document.querySelector('[id$="-option-1"]')?.ariaChecked === 'true'""")))
        record_answer()
        if question < 8:
            browser.button('Next Question')
    browser.send('Emulation.setTouchEmulationEnabled', enabled=False)
    browser.fits_width()
    browser.button('Complete Quiz')
    wait_for(lambda: browser.text('Could not confirm your score'), 'quiz submission error after commit')
    assert browser.focused('button[type="submit"]')
    before_quiz_retry = readback(sql)
    assert len(dict(submitted)) == len(submitted) == 8
    correct = sum(answer == question[1] for (_, answer), question in zip(submitted, COORDINATES.questions, strict=True))
    percentage = 100 * correct / 8
    score = f'{percentage:g}%'
    assert before_quiz_retry['attempts'][0]['answers'] == dict(submitted)
    assert before_quiz_retry['attempts'][0]['score'] == correct
    assert before_quiz_retry['progress'] == [{'score': percentage, 'attempts': 1}]
    browser.key('Enter')
    wait_for(lambda: browser.text('Quiz Complete!') and browser.text(score), 'replayed quiz score')
    replay('/quiz/evaluate')
    assert readback(sql) == before_quiz_retry
    browser.tab_to('[role="dialog"] summary')
    browser.key(' ')
    wait_for(lambda: browser.text('Correct answer:'), 'keyboard opened answer review')
    browser.fits_width()
    browser.screenshot('quiz-320.png')
    browser.button('Retry Quiz')
    wait_for(lambda: browser.focused('h2[id^="question-"]') and browser.text('Question 1 of 8'), 'reset quiz focus')
    assert browser.text(f'Last saved score: {correct} / 8 ({score})')
    print('Quiz passed keyboard and mobile answers, score replay, and saved progress.', flush=True)

    browser.button('Back to study dashboard')
    wait_for(lambda: browser.text('Open Chat'), 'dashboard chat action')
    browser.button('Open Chat')
    wait_for(lambda: browser.text('Summarize the main points'), 'empty chat')
    composer = 'input[aria-label="Message"]'
    assert not browser.focused(composer)
    browser.tab_to(composer)
    browser.send('Input.insertText', text='x' * 4001)
    wait_for(lambda: browser.text('Shorten your message to 4,000 characters or fewer.'), 'oversized draft feedback')
    assert browser.evaluate('document.querySelector("button[aria-label=\'Send message\']").disabled')
    browser.key('Enter')
    assert browser.focused(composer) and browser.evaluate('!document.activeElement.readOnly')
    assert not any(row['path'] == '/chat' for row in requests)
    browser.button('Summarize the main points of this content')
    assert browser.focused(composer)
    assert not browser.text('Shorten your message to 4,000 characters or fewer.')
    message = browser.evaluate('document.activeElement.value')
    browser.key('Enter')
    assert browser.evaluate('document.querySelector("[role=status].sr-only").textContent.trim()') == 'Generating reply'
    wait_for(lambda: browser.text('Incomplete reply'), 'incomplete chat stream after save')
    assert browser.evaluate('document.activeElement.textContent.trim()') == 'Retry reply'
    before_chat_retry = readback(sql)
    assert [row['role'] for row in before_chat_retry['chat']] == ['assistant', 'user'], before_chat_retry['usage']
    browser.key('Enter')
    wait_for(lambda: browser.text(COORDINATES.explanation) and browser.focused(composer), 'replayed chat and composer focus')
    assert browser.evaluate('document.querySelector("[role=status].sr-only").textContent.trim()') == 'Reply ready'
    replay('/chat')
    assert readback(sql) == before_chat_retry
    browser.open_chat_sources()
    assert not browser.evaluate("performance.getEntriesByType('resource').some(entry => entry.name.includes('/passages/'))")
    source = json.loads(sql(f"""
        SELECT json_build_object('text', c.chunk_text, 'page', c.metadata->'source_page')
        FROM chat_history h JOIN chunks c ON c.owner_id = h.owner_id AND c.content_id = h.content_id
            AND c.chunk_index = (h.sources->0->>'chunk_index')::int
        WHERE h.content_id = '{UUID(lesson.rsplit('/', 1)[1])}' AND h.role = 'assistant'
    """))
    assert source['page'] in (1, 2)
    browser.button('Read source passage 1')
    wait_for(lambda: browser.evaluate("""(() => {
        const button = document.querySelector('[aria-expanded="true"][aria-controls][data-test-focus]');
        const panel = button && document.getElementById(button.getAttribute('aria-controls'));
        return panel ? [...panel.querySelectorAll('p')].map(p => p.innerText.trim()) : [];
    })()""") == [f'Page {source["page"]}', source['text'].strip()], 'exact cited text and PDF page')
    assert readback(sql) == before_chat_retry
    browser.send('Emulation.setTouchEmulationEnabled', enabled=True, maxTouchPoints=1)
    mobile_inputs['sources'] = browser.mobile_activate('[aria-label="Chat transcript"] summary', lambda: browser.evaluate(
        """document.querySelector('[aria-label="Chat transcript"] details')?.open === false"""))
    browser.send('Emulation.setTouchEmulationEnabled', enabled=False)
    browser.button('History')
    wait_for(lambda: browser.text('Chat History'), 'history drawer')
    browser.visible_box('[data-slot="sheet-content"]')
    browser.fits_width()
    browser.screenshot('chat-history-320.png')
    browser.key('Escape')
    wait_for(lambda: browser.focused('[data-slot="sheet-trigger"]'), 'history trigger regained focus')
    browser.button('History')
    browser.button('New Chat')
    wait_for(lambda: browser.text('How can I help you?'), 'new chat with history drawer closed')
    browser.button('History')
    browser.button(f'{browser.evaluate("""document.querySelector("[data-slot=sheet-content] button.w-full")?.textContent.trim()""")}')
    wait_for(lambda: browser.text(COORDINATES.explanation) and
             not browser.evaluate('Boolean(document.querySelector("[data-slot=sheet-content]"))'),
             'history selection restored the reply and closed the drawer')
    assert browser.evaluate(f"""document.querySelector('[aria-label="Chat transcript"]').innerText
        .split({json.dumps(message)}).length - 1""") == 1
    browser.visible_box('button[aria-label="Send message"]')
    browser.screenshot('chat-320.png')
    browser.viewport(390, 600)
    browser.fits_width()
    browser.visible_box(composer)
    print('Chat passed incomplete-stream recovery, sources, and history at mobile widths.', flush=True)

    browser.button('Back to study dashboard')
    progress_text = ('12 cards in deck', f'Best score {score} across 1 attempt', '1 saved questions')
    browser.reload_saved_progress(lesson, progress_text)
    browser.screenshot('saved-progress-390.png')
    app_paths = browser.evaluate("""performance.getEntriesByType('resource').map(entry => new URL(entry.name).pathname)
        .filter(path => path.startsWith('/api/'))""")
    lesson_id = lesson.rsplit('/', 1)[1]
    assert app_paths == [f'/api/study-overview/{lesson_id}'], app_paths
    browser.button('Show preview')
    wait_for(lambda: browser.text(FIRST_PASSAGE), 'on-demand source excerpt')
    assert browser.evaluate("""performance.getEntriesByType('resource')
        .some(entry => new URL(entry.name).pathname.endsWith('/preview'))""")
    browser.button('Sign out')
    wait_for(lambda: browser.text('Sign in to PocketProfesor'), 'the sign-in page after sign-out')
    assert not browser.text(FIRST_PASSAGE) and not browser.text('Study Progress')
    after = readback(sql)
    assert after == before_chat_retry
    assert after['chunks'] == pdf_ready['chunks'] and len(uploads) == 2
    # The chat turn uses one query embedding and one streamed reply.
    assert [row['requests'] for row in after['usage']] == [5, 5], after['usage']
    assert after['active_leases'] == 0 and not faults
    return {'same_lesson_url': lesson, 'upload_requests': uploads, 'study_requests': requests,
            'after': after, 'viewports': [[800, 820], [320, 690], [390, 600]],
            'dashboard_reload_verified': True, 'mobile_activations': mobile_inputs,
            'pdf_resume_verified': True, 'oversized_chat_draft_recovered': True, 'overview_on_demand_verified': True,
            'signout_hides_study_data': True, 'exact_source_passage_verified': True, 'paid_provider_calls': 0}


def trial(browser, *args):
    try:
        return exercise(browser, *args)
    except Exception:
        browser.screenshot('failure.png')
        raise



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, help='Locally built image from supabase/rehearsal/Dockerfile')
    parser.add_argument('--chromium', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    chromium = args.chromium.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'result.json').exists():
        parser.error('Choose an output directory without an earlier result.json.')
    run(image=args.image, chrome=chromium, output=output, browser_type=StudyBrowser,
        trial=trial, intercept=intercept)


if __name__ == '__main__':
    main()
