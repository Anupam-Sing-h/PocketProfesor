"""Exercise the daily review UI through Chromium and read back its PostgreSQL writes."""

import argparse
import base64
import json
from pathlib import Path

from harness import ORIGIN, run, wait_for
from run import StudyBrowser, resume_pdf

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


def exercise(browser, pdf, identity, sql, uploads, docker_exec):
    lesson, ready = resume_pdf(browser, pdf, identity, sql, uploads, docker_exec)
    browser.send('Page.navigate', url=ORIGIN)
    wait_for(lambda: browser.text('Open review queue'), 'the home review link')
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
    browser.send('Input.dispatchKeyEvent', type='rawKeyDown', key='3', code='Digit3', windowsVirtualKeyCode=51)
    browser.send('Input.dispatchKeyEvent', type='keyUp', key='3', code='Digit3', windowsVirtualKeyCode=51)
    wait_for(lambda: browser.text('Could not confirm the rating'), 'the dropped response message')
    assert sql('SELECT rating FROM flashcard_review_events') == 'good'
    browser.button('Retry rating')
    wait_for(lambda: browser.text('Good saved.') and browser.text('11 due now'), 'the saved rating and next card')
    assert len(requests) == 2 and requests[0] == requests[1]
    assert sql('SELECT count(*) FROM flashcard_review_events') == '1'
    assert browser.focused(FLIP)
    browser.viewport(960, 820)
    browser.screenshot('daily-review-after-rating.png')

    original_document = browser.evaluate('performance.timeOrigin')
    browser.send('Page.reload', ignoreCache=True)
    wait_for(lambda: browser.evaluate('performance.timeOrigin') != original_document and browser.text('11 due now'),
             'the persisted queue after reload')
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
    return {'same_lesson_url': lesson, 'after': ready, 'rating_retries': 2, 'rating_events': 1,
            'cards_after_explicit_add': 13, 'duplicate_suggestion_verified': True,
            'source_opened': True, 'review_viewports': [320, 960]}


def trial(browser, *args):
    try:
        return exercise(browser, *args)
    except Exception:
        browser.screenshot('failure.png')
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
