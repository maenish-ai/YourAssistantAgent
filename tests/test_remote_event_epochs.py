import secrets
from types import SimpleNamespace

import requests

from yaa_lite.remote.mobile import MobileServer


def test_event_cursor_restarts_when_new_companion_has_surpassed_old_cursor(tmp_path):
    token = secrets.token_urlsafe(32)
    headers = {'Authorization': 'Bearer ' + token}
    first = MobileServer(token, SimpleNamespace(), tmp_path / 'old', port=0)
    first.publish('old 1')
    first.publish('old 2')
    previous = first._snapshot(0)
    assert previous['cursor'] == 2

    second = MobileServer(token, SimpleNamespace(), tmp_path / 'new', port=0)
    for index in range(3):
        second.publish(f'new {index + 1}')
    second.start()
    url = f'http://127.0.0.1:{second.port}/v1/events'
    try:
        response = requests.get(url, headers=headers, params={
            'after': previous['cursor'], 'epoch': previous['epoch'],
        }, timeout=3)
        assert response.status_code == 200
        record = response.json()
        assert record['epoch'] != previous['epoch']
        assert record['reset']
        assert [event['text'] for event in record['events']] == ['new 1', 'new 2', 'new 3']

        for params in ({'after': 2}, {'after': 2, 'epoch': record['epoch']}):
            delta = requests.get(url, headers=headers, params=params, timeout=3).json()
            assert not delta['reset']
            assert [event['text'] for event in delta['events']] == ['new 3']
        for value in ('', 'bad'):
            invalid = requests.get(url, headers=headers, params={'epoch': value}, timeout=3)
            assert invalid.status_code == 400
        assert requests.get(url, timeout=3).status_code == 401
    finally:
        second.stop()
