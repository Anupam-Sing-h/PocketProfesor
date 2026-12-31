"""Exercise the daily review UI through Chromium and read back its PostgreSQL writes."""

import argparse
import base64
import json
from contextlib import closing
from pathlib import Path
from uuid import UUID

from harness import ORIGIN, get, run, wait_for
from library import second_account
from run import StudyBrowser, resume_pdf, sign_in

FLIP = 'button[aria-label="Flip flashcard"]'
RATINGS = '[role="group"][aria-label="Rate your recall"]'
requests = []


def intercept(request, response):
    if request['path'] != '/flashcard-review-events' or response['status'] != 200:
        return response
    payload = json.loads(base64.b64decode(request['body']))
    requests.append(payload)
    if len(requests) == 1:
        return {'status': 503, 'headers': {'Content-Type': 'application/json'},
                'body': base64.b64encode(b'{"detail":"The fixture dropped the saved reply."}').decode()}
    return response


def open_link(browser, selector):
    browser.tab_to(selector)
    browser.key('Enter')


def press_rating(browser, number):
    key = str(number)
    for event in ('rawKeyDown', 'keyUp'):
        browser.send('Input.dispatchKeyEvent', type=event, key=key, code=f'Digit{key}',
                     windowsVirtualKeyCode=ord(key))


def queue_count_is(browser, count):
    label = json.dumps(f'{count} due now')
    return browser.evaluate(f'[...document.querySelectorAll("header span")].some(item => item.textContent === {label})')


def reload_queue(browser, count):
    original_document = browser.evaluate('performance.timeOrigin')
    browser.send('Page.reload', ignoreCache=True)
    wait_for(lambda: browser.evaluate('performance.timeOrigin') != original_document and queue_count_is(browser, count),
             'the persisted queue after reload')


def download_history(browser, name):
    destination = browser.output / name
    destination.mkdir()
    browser.send('Browser.setDownloadBehavior', behavior='allow', downloadPath=str(destination))
    browser.button('Download review history')
    download = destination / 'flashcard-review-history.json'
    wait_for(download.is_file, 'the review history download')
    return json.loads(download.read_text(encoding='utf-8'))


def verify_fresh_session(browser, identity):
    port = browser.debugger_port
    target = browser.send('Target.createTarget', url=ORIGIN + '/review')['targetId']
    try:
        def debugger_url():
            _, body = get(port, '/json/list')
            return next((tab['webSocketDebuggerUrl'] for tab in json.loads(body) if tab['id'] == target), None)

        peer = StudyBrowser(wait_for(debugger_url, 'a separate review tab'), port, browser.output)
        with closing(peer.socket):
            peer.viewport(390, 820)
            wait_for(lambda: peer.text('Sign in to PocketProfesor'), 'the independent sign-in screen')
            sign_in(peer, identity)
            wait_for(lambda: queue_count_is(peer, 11), 'the saved rating loaded after a separate sign-in')
    finally:
        browser.send('Target.closeTarget', targetId=target)
    print('A separate sign-in at mobile width loaded the first learner’s saved queue.', flush=True)


def verify_retirement(browser, sql, identity):
    owner = UUID(identity['owner'])
    card = int(requests[0]['stable_card_id'])
    lesson = UUID(requests[0]['content_id'])
    request = UUID(requests[0]['request_id'])
    version = UUID(requests[0]['version_id'])
    # Make the saved card due again in the disposable fixture without waiting two days.
    assert sql(f"""UPDATE flashcard_review_state SET due_at = now() - interval '1 second'
        WHERE owner_id = '{owner}' AND stable_card_id = '{card}' RETURNING stable_card_id""") == str(card)
    front = sql(f"SELECT front FROM flashcards WHERE version_id = '{version}' AND stable_card_id = '{card}'")
    reload_queue(browser, 13)
    assert browser.text(front)
    regenerated = sql(f"""BEGIN;
        SET LOCAL ROLE authenticated;
        SELECT set_config('request.jwt.claims', '{{"sub":"{owner}"}}', true);
        SELECT public.activate_study_set('{lesson}', 'flashcards', gen_random_uuid(), (
            SELECT jsonb_agg(jsonb_build_object('front', c.front, 'back', c.back, 'difficulty', c.difficulty)
                             ORDER BY c.order_index)
            FROM public.flashcards c JOIN public.study_versions v ON v.id = c.version_id
            WHERE c.content_id = '{lesson}' AND v.active AND c.stable_card_id <> '{card}'
        ));
        COMMIT;""").splitlines()[-1]
    assert UUID(regenerated) != version
    reload_queue(browser, 12)
    assert not browser.text(front)
    assert sql(f"""BEGIN;
        SET LOCAL ROLE authenticated;
        SELECT set_config('request.jwt.claims', '{{"sub":"{owner}"}}', true);
        SELECT version_id, rating FROM public.flashcard_review_events
        WHERE request_id = '{request}' AND stable_card_id = '{card}';
        COMMIT;""").splitlines()[-1] == f'{version}|good'
    print('The due card left the queue after regeneration. Its original receipt was still readable by the learner.',
          flush=True)


def verify_second_account(browser, sql):
    other = second_account(sql)
    owner, lesson = map(UUID, sql("SELECT owner_id, id FROM contents WHERE title = 'Other account only'").split('|'))
    sql(f"""BEGIN;
        SET LOCAL ROLE authenticated;
        SELECT set_config('request.jwt.claims', '{{"sub":"{owner}"}}', true);
        SELECT public.activate_study_set('{lesson}', 'flashcards', gen_random_uuid(),
            '[{{"front":"Second learner question","back":"Second learner answer","difficulty":"medium"}}]'::jsonb);
        COMMIT;""")
    browser.click('Sign out')
    wait_for(lambda: browser.evaluate('location.pathname === "/" && document.readyState === "complete"')
             and browser.text('Sign in to PocketProfesor'), 'sign-in after leaving the first account')
    sign_in(browser, other)
    wait_for(lambda: browser.text('Synthetic staging') and browser.text('Due today'), 'the second learner’s Home')
    open_link(browser, 'section[aria-labelledby="home-review"] a')
    wait_for(lambda: queue_count_is(browser, 1) and browser.text('Second learner question'), 'the isolated queue')
    assert not browser.text('Offline Lesson')
    browser.tab_to(FLIP)
    browser.key(' ')
    wait_for(lambda: browser.text('Second learner answer') and browser.text('It came to mind easily'), 'the revealed card')
    press_rating(browser, 4)
    wait_for(lambda: browser.text('Easy saved.') and browser.text('caught up'), 'the second rating receipt')
    reload_queue(browser, 0)
    assert browser.text('Next review') and not browser.text('Offline Lesson')
    assert sql(f"SELECT rating FROM flashcard_review_events WHERE owner_id = '{owner}'") == 'easy'
    assert sql('SELECT count(*) FROM flashcard_review_events') == '2'
    history = download_history(browser, 'second-learner-export')
    assert [(event['content_id'], event['rating']) for event in history['review_events']] == [(str(lesson), 'easy')]
    assert [row['content_id'] for row in history['schedules']] == [str(lesson)]

    open_link(browser, 'section a[href="/library"]')
    wait_for(lambda: browser.text('Other account only'), 'the second learner’s lesson')
    open_link(browser, 'button[aria-label="Delete Other account only"]')
    wait_for(lambda: browser.text('flashcard review history and due dates'), 'the deletion confirmation')
    browser.button('Delete Permanently')
    wait_for(lambda: not browser.text('Other account only'), 'the lesson leaving the library')
    assert sql(f"SELECT count(*) FROM flashcard_review_events WHERE owner_id = '{owner}'") == '0'
    assert sql(f"SELECT count(*) FROM flashcard_review_state WHERE owner_id = '{owner}'") == '0'
    assert sql('SELECT count(*) FROM flashcard_review_events') == '1'
    print('The second learner rated and exported their own card. Library deletion removed only their history.', flush=True)


def exercise(browser, pdf, identity, sql, uploads, docker_exec):
    lesson, ready = resume_pdf(browser, pdf, identity, sql, uploads, docker_exec)
    browser.send('Page.navigate', url=ORIGIN)
    wait_for(lambda: browser.text('Due today') and browser.text('Open review queue'), 'the Due today entry on Home')
    open_link(browser, 'section[aria-labelledby="home-review"] a')
    wait_for(lambda: browser.text('caught up'), 'the empty queue before generation')

    browser.send('Page.navigate', url=ORIGIN + lesson + '/flashcards')
    wait_for(lambda: browser.text('Generate Flashcards'), 'the flashcard generation action')
    browser.button('Generate Flashcards')
    wait_for(lambda: browser.focused(FLIP), 'the new deck')
    browser.key(' ')
    assert sql('SELECT count(*) FROM flashcard_review_events') == '0'
    review_path = '/review/' + lesson.removeprefix('/study/')
    open_link(browser, f'a[href="{review_path}"]')
    wait_for(lambda: browser.text('12 due now'), 'the lesson review queue')
    browser.viewport(320, 690)
    browser.send('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-motion', 'value': 'reduce'}])
    browser.tab_to(FLIP)
    browser.key(' ')
    wait_for(lambda: browser.evaluate(f'Boolean(document.querySelector({json.dumps(RATINGS)}))'), 'the rating actions')
    browser.fits_width()
    browser.screenshot('daily-review-320.png')
    assert sql('SELECT count(*) FROM flashcard_review_events') == '0'
    press_rating(browser, 3)
    wait_for(lambda: browser.text('Could not confirm the rating'), 'the dropped response message')
    assert sql('SELECT rating FROM flashcard_review_events') == 'good'
    browser.button('Retry rating')
    wait_for(lambda: browser.text('Good saved.') and browser.text('11 due now'), 'the saved rating and next card')
    assert len(requests) == 2 and requests[0] == requests[1]
    assert sql('SELECT count(*) FROM flashcard_review_events') == '1'
    assert browser.focused(FLIP)
    browser.viewport(960, 820)
    browser.screenshot('daily-review-after-rating.png')

    reload_queue(browser, 11)
    verify_fresh_session(browser, identity)
    open_link(browser, f'a[href="{lesson}#lesson-source"]')
    wait_for(lambda: browser.focused('#lesson-source'), 'focus on the source preview heading')
    browser.button('Show preview')
    wait_for(lambda: browser.text('Horizontal') or browser.text('horizontal'), 'the source preview text')
    print('Keyboard rating saved once after retry. Reload restored the queue and the source link opened the preview.',
          flush=True)

    browser.send('Page.navigate', url=ORIGIN + lesson + '/quiz')
    wait_for(lambda: browser.text('Generate Quiz'), 'the quiz generation action')
    browser.button('Generate Quiz')
    wait_for(lambda: browser.text('Question 1 of 8'), 'the generated quiz')
    # The synthetic quiz and deck share every question. Supply one distinct prompt for the add case.
    sql("UPDATE quizzes SET question = 'At which point do the axes meet?' WHERE order_index = 1")
    original_document = browser.evaluate('performance.timeOrigin')
    browser.send('Page.reload', ignoreCache=True)
    wait_for(lambda: browser.evaluate('performance.timeOrigin') != original_document and browser.text('Question 1 of 8'),
             'the fixture quiz with a distinct second question')
    choices = json.loads(sql("""SELECT json_agg(CASE WHEN order_index IN (0, 1)
        THEN (SELECT opt FROM jsonb_array_elements_text(options) opt WHERE opt <> correct_answer LIMIT 1)
        ELSE correct_answer END ORDER BY order_index) FROM quizzes"""))
    for index, choice in enumerate(choices, 1):
        wait_for(lambda index=index: browser.text(f'Question {index} of {len(choices)}'), 'the next quiz question')
        assert browser.evaluate(f'''(() => {{
            const option = [...document.querySelectorAll('[role="radio"]')].find(item =>
                item.closest('label')?.innerText.trim() === {json.dumps(choice)});
            if (!option) return false;
            option.click(); return true;
        }})()''')
        browser.button('Next Question' if index < len(choices) else 'Complete Quiz')
    wait_for(lambda: browser.text('Quiz Complete!'), 'the scored quiz')
    browser.tab_to('[role="dialog"] summary')
    browser.key('Enter')
    wait_for(lambda: browser.text('Add to review'), 'the missed question suggestion')
    assert sql('SELECT count(*) FROM active_flashcard_reviews') == '12'
    browser.button('Add to review')
    wait_for(lambda: browser.text('This question is already in the flashcard deck'), 'duplicate suggestion handling')
    assert sql('SELECT count(*) FROM active_flashcard_reviews') == '12'
    browser.button('Add to review')
    wait_for(lambda: browser.text('Added to this lesson'), 'the explicit add receipt')
    assert sql('SELECT count(*) FROM active_flashcard_reviews') == '13'
    assert sql('SELECT count(*) FROM flashcard_review_events') == '1'
    open_link(browser, f'[role="dialog"] a[href="{review_path}"]')
    wait_for(lambda: browser.text('12 due now'), 'the queue with the added card')
    print('One missed question was already in the deck. The distinct question entered only after an explicit add.',
          flush=True)
    verify_retirement(browser, sql, identity)
    browser.send('Page.navigate', url=ORIGIN + '/review')
    wait_for(lambda: browser.text('Download review history'), 'the account-wide review page')
    history = download_history(browser, 'first-learner-export')
    receipt, = history['review_events']
    schedule, = history['schedules']
    assert receipt['request_id'] == requests[0]['request_id'] and receipt['version_id'] == requests[0]['version_id']
    assert schedule['stable_card_id'] == receipt['stable_card_id'] == str(requests[0]['stable_card_id'])
    verify_second_account(browser, sql)
    return {'same_lesson_url': lesson, 'after': ready, 'rating_retries': 2, 'rating_events': 1,
            'cards_after_explicit_add': 13, 'duplicate_suggestion_verified': True,
            'source_opened': True, 'review_viewports': [320, 960], 'accounts_verified': 2,
            'retired_card_excluded': True, 'retired_card_receipt_readable': True,
            'history_download_verified': True, 'owner_only_history_deletion_verified': True,
            'separate_signin_verified': True}


def trial(browser, *args):
    try:
        return exercise(browser, *args)
    except Exception as error:
        try:
            browser.screenshot('failure.png')
        except Exception as screenshot_error:
            error.add_note(f'Could not capture failure screenshot ({type(screenshot_error).__name__}).')
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--chromium', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'result.json').exists():
        parser.error('Choose an output directory without an earlier result.json.')
    run(image=args.image, chrome=args.chromium.resolve(strict=True), output=output,
        browser_type=StudyBrowser, trial=trial, intercept=intercept)
