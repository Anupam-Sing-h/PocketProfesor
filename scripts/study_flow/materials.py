"""Rehearse a source-linked study material with isolated Chromium and PostgreSQL."""

import argparse
import base64
import json
from pathlib import Path

from harness import ORIGIN, database_snapshot, run, wait_for
from app.services.synthetic_lessons import COORDINATES
from run import StudyBrowser, resume_pdf


def exercise(browser, pdf, identity, sql, uploads, docker_exec, *, kind, title):
    lesson, _ = resume_pdf(browser, pdf, identity, sql, uploads, docker_exec)
    path = f'{lesson}/materials/{kind}'
    before = database_snapshot(sql)['usage'][0]['requests']
    browser.send('Page.navigate', url=ORIGIN + path)
    if kind == 'schedule':
        wait_for(lambda: browser.text('Available weekdays'), 'schedule preferences form')
        browser.tab_to('input[name="goal"]')
        browser.send('Input.insertText', text='Recall the two axes.')
        browser.evaluate('''(() => {
            document.querySelector('input[name="start_date"]').value = '2027-01-03';
            document.querySelector('input[name="minutes"]').value = '25';
            document.querySelector('input[name="session_count"]').value = '3';
            return true;
        })()''')
        browser.tab_to('input[name="weekday"][value="4"]')
        browser.key(' ')
    browser.button(f'Generate {title.lower()}')
    wait_for(lambda: browser.text('Retry generation'), 'save accepted with lost acknowledgement')
    browser.button('Retry generation')
    browser.reload_saved_progress(path, ('Based on 2 of 2 source passages.',))
    if kind == 'schedule':
        assert browser.evaluate('[...document.querySelectorAll("time")].map(item => item.dateTime)') == [
            '2027-01-04', '2027-01-06', '2027-01-11']
        assert browser.evaluate('document.querySelector(\'input[name="goal"]\').value') == 'Recall the two axes.'
        assert browser.evaluate('document.body.innerText.split("25 minutes").length - 1') == 3
    if kind == 'mind-map':
        topic = '[aria-label="Mind map topics"] li:first-child details > summary'
        assert browser.text(f'{COORDINATES.title} topic map') and browser.text(COORDINATES.topics[1].label)
        browser.tab_to(topic)
        browser.key('Enter')
        wait_for(lambda: browser.evaluate(f'document.querySelector({json.dumps(topic)}).parentElement.open === false'),
                 'collapsed mind map branch')
        browser.key('Enter')
        wait_for(lambda: browser.evaluate(f'document.querySelector({json.dumps(topic)}).parentElement.open'),
                 'reopened mind map branch')
    if kind == 'knowledge-graph':
        wait_for(lambda: browser.evaluate('''document.querySelector('canvas')?.getContext('2d')
                 ?.getImageData(360, 195, 1, 1).data[3] > 0'''), 'drawn relationship between the two concepts')
        assert browser.text(COORDINATES.relationship) and browser.text('1 relationship')
        browser.button(COORDINATES.topics[0].label)
        assert browser.evaluate('document.querySelector("select").value') == 'concept-1'
        assert browser.evaluate('''document.querySelectorAll('[aria-label="Concept definitions"] dt').length''') == 1
        browser.button(COORDINATES.topics[0].label)
        assert browser.evaluate('document.querySelector("select").value') == ''
    browser.button('Read source passage 1')
    wait_for(lambda: browser.evaluate('''(() => {
        const trigger = document.querySelector('[data-test-focus][aria-expanded="true"]');
        return Boolean(trigger && document.getElementById(trigger.getAttribute('aria-controls'))?.innerText.includes('Page 1'));
    })()'''), 'the cited PDF page')
    browser.viewport(390, 650)
    browser.fits_width()
    after = database_snapshot(sql)
    assert after['usage'][0]['requests'] == before + 1
    assert sql('SELECT count(*) FROM study_materials') == '1'
    assert after['active_leases'] == 0
    return {'same_lesson_url': path, 'after': after, 'material': kind, 'paid_provider_calls': 0}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--chromium', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    titles = {'notes': 'Structured notes', 'schedule': 'Study schedule', 'mind-map': 'Mind map',
              'knowledge-graph': 'Knowledge graph'}
    parser.add_argument('--kind', choices=tuple(titles), required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    fault = {'pending': True}

    def intercept(request, answer):
        if fault['pending'] and request['path'] == '/generate-study-material' and answer['status'] == 200:
            fault['pending'] = False
            return {**answer, 'status': 503, 'body': base64.b64encode(b'{"detail":"Could not confirm"}').decode()}
        return answer

    run(image=args.image, chrome=args.chromium.resolve(strict=True), output=args.output.resolve(),
        browser_type=StudyBrowser, intercept=intercept,
        trial=lambda *params: exercise(*params, kind=args.kind, title=titles[args.kind]))
