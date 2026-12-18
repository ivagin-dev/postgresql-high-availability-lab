"""End-to-end test for the disposable guap-pg Compose stack."""
import argparse
import os
from pathlib import Path
import subprocess
import time

import requests
from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:8080'
URL = BASE + '/api/tickets'
NODES = ('pg1', 'pg2', 'pg3')
OUT = Path(__file__).resolve().parent.parent / 'artifacts'


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def compose(*args):
    print('$ docker compose', *args, flush=True)
    result = subprocess.run(['docker', 'compose', *args], check=True,
                            stdout=subprocess.PIPE, encoding='utf-8', timeout=60)
    if result.stdout:
        print(result.stdout.rstrip())
    return result.stdout


def wait(condition, label, timeout=300):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = condition()
            if result:
                return result
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError('Timeout: ' + label)


def cluster(exclude=None):
    """Require the current primary and a streaming synchronous standby on the same TL."""
    nodes = set(NODES) - {exclude}
    for node in sorted(nodes):
        response = requests.get(f'http://127.0.0.1:800{node[-1]}/cluster', timeout=3)
        response.raise_for_status()
        members = {m['name']: m for m in response.json()['members']}
        if set(members) != nodes:
            return None
        roles = {m['role'] for m in members.values()}
        expected = {'leader', 'sync_standby'}
        if not exclude:
            expected.add('replica')
        if roles != expected or any(m.get('state') not in ('running', 'streaming')
                                    for m in members.values()):
            return None
        timelines = {m.get('timeline') for m in members.values()}
        if len(timelines) == 1 and None not in timelines:
            return members
    return None


def leader(members):
    return next(name for name, info in members.items() if info['role'] == 'leader')


def snapshot(members, name, capture):
    print(name, ', '.join(f"{n}={m['role']} TL={m['timeline']}"
                          for n, m in sorted(members.items())))
    listing = compose('exec', '-T', leader(members), '/opt/ha/bin/patronictl',
                      '-c', '/etc/patroni.yml', 'list', 'tickets')
    if capture:
        (OUT / (name + '.txt')).write_text(listing, encoding='utf-8')


def search(q=''):
    r = requests.get(URL, params={'q':q}, timeout=5)
    r.raise_for_status()
    return r.json()


def create(title):
    response = requests.post(URL, json={'title': title}, timeout=10)
    check(response.status_code == 201, f'POST {response.status_code}')
    result = response.json()
    check(result['title'] == title and result['status'] == 'Новая', 'Invalid ticket')
    return result


def view(row, capture):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width':1280, 'height':800}, locale='ru-RU')
        page.goto(BASE, wait_until='networkidle')
        page.get_by_placeholder('Поиск по названию').fill('735')
        page.get_by_role('button', name='Найти / обновить').click()
        ticket = page.locator('article').filter(has=page.get_by_text(f"№ {row['id']}", exact=True))
        expect(ticket.locator('b')).to_have_text(row['title'])
        expect(ticket.locator('select')).to_have_value(row['status'])
        page.mouse.move(0, 0)
        if capture:
            page.screenshot(path=OUT / '03_ui.png', animations='disabled')
        browser.close()
    print('UI OK: Chromium 1280x800, поиск 735, статус «В работе»')


def test(capture=False):
    if capture:
        OUT.mkdir(exist_ok=True)
    print('Среда:', 'GitHub Actions ' + os.getenv('GITHUB_RUN_ID', '') if os.getenv('CI') else 'local')
    before = wait(cluster, 'initial cluster')
    wait(lambda: requests.get(URL, timeout=5).ok, 'API')
    old = leader(before)
    if capture:
        (OUT/'01_docker_ps.txt').write_text(compose('ps'), encoding='utf-8')
    snapshot(before, '02_patroni_before', capture)
    ticket = create('Контроль')
    print('POST 201', ticket)
    item = URL + '/' + str(ticket['id'])
    data = {'title':'Проверка 735', 'status':'В работе'}
    row = requests.put(item, json=data, timeout=10).json()
    check(row == dict(data, id=ticket['id']), 'PUT mismatch')
    check(row in search('735') and row not in search('Контроль'), 'Search mismatch')
    print('PUT + GET q=735 OK', row)
    view(row, capture)
    start = time.monotonic()
    try:
        compose('kill', '-s', 'SIGKILL', old)
        wait(lambda: row in search(), 'saved ticket')
        fresh = create('После отказа')
        seconds = time.monotonic() - start
        print(f'Recovered write seconds: {seconds:.3f}')
        print('Сохранность подтверждена:', row)
        print('POST 201', fresh)
        check(fresh['id'] != row['id'] and fresh in search(), 'New ticket not saved')
        after = wait(lambda: cluster(exclude=old), 'two healthy survivors')
        new = leader(after)
        check(new != old, 'Leader unchanged')
        check(after[new]['timeline'] > before[old]['timeline'], 'Timeline did not advance')
        snapshot(after, '04_patroni_after_failover', capture)
        for record in (row, fresh):
            requests.delete(URL + '/' + str(record['id']), timeout=10).raise_for_status()
            check(all(t['id'] != record['id'] for t in search()), 'DELETE failed')
            print('DELETE OK, id =', record['id'])
    finally:
        compose('start', old)
        restored = wait(cluster, 'old leader rejoined')
        check(leader(restored) != old, 'Former leader did not return as a standby')
        snapshot(restored, '05_patroni_recovered', capture)
    check(leader(restored) == new, 'Unexpected second promotion')
    print(f'PASS {old} -> {new}, запись восстановлена за {seconds:.3f} с')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--capture', action='store_true', help='Save ps, Patroni and UI to ../artifacts')
    test(parser.parse_args().capture)
