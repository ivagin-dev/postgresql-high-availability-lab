import time
import subprocess
import requests
from playwright.sync_api import sync_playwright


def compose(*args):
    subprocess.run(['docker', 'compose', *args], check=True)


def wait(check, timeout=300):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            result = check()
            if result:
                return result
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError('Timeout: ' + str(check))

url = 'http://127.0.0.1:8080/api/tickets'


def members():
    for i in range(1, 4):
        try:
            r = requests.get(f'http://127.0.0.1:800{i}/cluster', timeout=2).json()
            return {m['name']: m['role'] for m in r['members']
                    if m.get('state') in ('running', 'streaming')}
        except requests.RequestException:
            continue
    return {}


def ready():
    m = members()
    return len(m) == 3 and 'sync_standby' in m.values() and m


wait(lambda: requests.get(url, timeout=5).ok)
cluster = wait(ready)
print(cluster)
old = next(k for k,v in cluster.items() if v == 'leader')
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.goto('http://127.0.0.1:8080')
    page.locator('h1').wait_for()
    browser.close()
r = requests.post(url, json={'title':'Контроль'})
assert r.status_code == 201
item = url + '/' + str(r.json()['id'])
data = {'title':'Проверка 735','status':'В работе'}
row = requests.put(item, json=data).json()
assert row['status'] == data['status']
assert row in requests.get(url, params={'q':'735'}).json()
print('CRUD before', row)
start = time.monotonic()
compose('kill', '-s', 'SIGKILL', old)
try:
    def restored():
        response = requests.get(url, timeout=4)
        return response.ok and row in response.json()
    wait(restored)
    fresh = wait(lambda: requests.post(url, json={'title':'После отказа'},timeout=8))
    print('Recovered write seconds', round(time.monotonic()-start,2), members())
    assert old != next(k for k,v in members().items() if v == 'leader')
    assert requests.delete(item).ok and row not in requests.get(url).json()
    requests.delete(url + '/' + str(fresh.json()['id'])).raise_for_status()
finally:
    compose('start', old)
print('Rejoined', wait(ready))
