"""端到端测试：真实 HTTP 假机场 + Flask test_client（无密码，订阅地址由请求传入）。"""
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import yaml

import main


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def airport():
    """本地假机场：节点名与 userinfo 随 version 变化，可注入延迟 / 故障。"""
    state = {'version': 1, 'delay': 0.0, 'fail': False}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if state['fail']:
                self.send_response(503)
                self.end_headers()
                self.wfile.write(b'busy')
                return
            if state['delay']:
                time.sleep(state['delay'])
            body = yaml.safe_dump({
                'port': 7890,
                'proxies': [
                    {'name': 'AIR%d-A' % state['version'], 'type': 'ss',
                     'server': '1.2.3.4', 'port': 100},
                    {'name': 'AIR%d-B' % state['version'], 'type': 'ss',
                     'server': '5.6.7.8', 'port': 200},
                ],
                'proxy-groups': [{'name': '机场组', 'type': 'select',
                                  'proxies': ['DIRECT']}],
                'rules': ['MATCH,DIRECT'],
                'mixed-port': 7893,
            }, allow_unicode=True).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('subscription-userinfo',
                             'upload=%d; download=%d' % (state['version'],
                                                         state['version'] * 10))
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    state['url'] = 'http://127.0.0.1:%d/sub' % srv.server_address[1]
    yield state
    # gevent patch 后 srv.shutdown() 会永久挂住；daemon 线程随进程自然回收。


def _write_config(tmp_path, monkeypatch, *, ttl=60):
    with open(os.path.join(ROOT, 'config.yaml'), encoding='utf-8') as f:
        cfg = yaml.safe_load(f)
    cfg['cache_ttl'] = ttl
    for key in ('password', 'password_hash', 'sub_url', 'sub_url1'):
        cfg.pop(key, None)
    path = tmp_path / 'config.yaml'
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding='utf-8')

    monkeypatch.setattr(main, 'CONFIG_FILE', str(path))
    monkeypatch.setattr(main.load_local_config, '__defaults__', (str(path),))
    monkeypatch.setattr(main, 'SUBCACHE_FILE', str(tmp_path / 'sub_cache.json'))
    # 假机场跑在 127.0.0.1，测试里放行 SSRF 检查（仅测试夹具内生效）
    monkeypatch.setattr(main, '_url_is_safe', lambda url: bool(url))
    main.remote_cache.clear()
    main._loading.clear()
    main._load_done.clear()
    main.invalidate_config()
    return main.app.test_client()


def _api(client, sub):
    t0 = time.time()
    r = client.get(main.API_PATH, query_string={'sub_url': sub})
    return r, time.time() - t0


def _names(out):
    return main.merge.names_of(out['proxies'])


def test_e2e_first_request_loads_then_cache_hits(airport, tmp_path, monkeypatch):
    client = _write_config(tmp_path, monkeypatch)
    r, dt = _api(client, airport['url'])
    out = yaml.safe_load(r.get_data(as_text=True))
    assert r.status_code == 200
    assert _names(out) == ['AIR1-A', 'AIR1-B'], _names(out)
    assert dt < 3.0
    assert '机场组' not in main.merge.names_of(out['proxy-groups'])
    assert 'mixed-port' not in out
    assert r.headers.get('subscription-userinfo') == 'upload=1; download=10'

    airport['version'] = 2
    r2, dt2 = _api(client, airport['url'])
    out2 = yaml.safe_load(r2.get_data(as_text=True))
    assert _names(out2) == ['AIR1-A', 'AIR1-B'], '新鲜缓存不应重新加载'
    assert dt2 < 0.2


def test_e2e_airport_url_passed_per_request(airport, tmp_path, monkeypatch):
    """两个不同地址各自独立缓存，互不影响。"""
    client = _write_config(tmp_path, monkeypatch)
    url_a = airport['url']
    url_b = airport['url'] + '?slot=b'
    _api(client, url_a)
    airport['version'] = 2
    r, _ = _api(client, url_b)
    out = yaml.safe_load(r.get_data(as_text=True))
    assert _names(out) == ['AIR2-A', 'AIR2-B']
    r2, _ = _api(client, url_a)
    assert _names(yaml.safe_load(r2.get_data(as_text=True))) == ['AIR1-A', 'AIR1-B']


def test_e2e_expired_cache_reloads(airport, tmp_path, monkeypatch):
    client = _write_config(tmp_path, monkeypatch)
    url = airport['url']
    _api(client, url)
    airport['version'] = 2
    with main._state_lock:
        main.remote_cache[url]['ts'] -= 61
    r, dt = _api(client, url)
    out = yaml.safe_load(r.get_data(as_text=True))
    assert _names(out) == ['AIR2-A', 'AIR2-B']
    assert dt < 3.0


def test_e2e_slow_airport_times_out_to_old_cache(airport, tmp_path, monkeypatch):
    client = _write_config(tmp_path, monkeypatch)
    url = airport['url']
    _api(client, url)
    airport['version'] = 3
    airport['delay'] = 6.0
    with main._state_lock:
        main.remote_cache[url]['ts'] -= 61
    r, dt = _api(client, url)
    out = yaml.safe_load(r.get_data(as_text=True))
    assert 2.5 < dt < 4.5, dt
    assert _names(out) == ['AIR1-A', 'AIR1-B']


def test_e2e_airport_down_still_serves_cache(airport, tmp_path, monkeypatch):
    client = _write_config(tmp_path, monkeypatch)
    url = airport['url']
    _api(client, url)
    airport['fail'] = True
    with main._state_lock:
        main.remote_cache[url]['ts'] -= 61
    r, dt = _api(client, url)
    out = yaml.safe_load(r.get_data(as_text=True))
    assert r.status_code == 200
    assert _names(out) == ['AIR1-A', 'AIR1-B']
    assert dt < 4.5


def test_e2e_failed_fetch_returns_minimal_config(airport, tmp_path, monkeypatch):
    airport['fail'] = True
    client = _write_config(tmp_path, monkeypatch)
    r, _ = _api(client, airport['url'])
    out = yaml.safe_load(r.get_data(as_text=True))
    assert _names(out) == []
    assert all('*' not in (g.get('proxies') or []) for g in out['proxy-groups'])
    assert r.headers.get('subscription-userinfo') is None


def test_e2e_missing_sub_url_rejected(tmp_path, monkeypatch):
    client = _write_config(tmp_path, monkeypatch)
    r = client.get(main.API_PATH)
    assert r.get_data(as_text=True) == 'Hello World!'
    r2 = client.get(main.API_PATH, query_string={'sub_url': ''})
    assert r2.get_data(as_text=True) == 'Hello World!'


def test_e2e_health(tmp_path, monkeypatch):
    client = _write_config(tmp_path, monkeypatch)
    assert client.get('/health').get_data(as_text=True) == 'ok'
