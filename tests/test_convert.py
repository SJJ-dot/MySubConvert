"""转换逻辑单元测试：机场只贡献代理节点，本地配置决定其余一切（已无本地节点）。"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import yaml

import main
import merge


FAKE_REMOTE = {
    'port': 8888,                     # 与本地同名：必须用本地值
    'dns': {'enable': True, 'nameserver': ['1.1.1.1']},   # 机场独有：不得输出
    'mixed-port': 7893,
    'proxies': [
        {'name': 'Airport-HK', 'type': 'ss', 'server': '1.2.3.4', 'port': 100},
        {'name': 'Airport-JP', 'type': 'ss', 'server': '5.6.7.8', 'port': 200},
        {'name': 'Airport-HK', 'type': 'ss', 'server': '9.9.9.9', 'port': 999},  # 同名去重
    ],
    'proxy-groups': [
        {'name': '🚀 节点选择', 'type': 'select', 'proxies': ['REJECT']},
    ],
    'rules': ['DOMAIN-SUFFIX,google.com,🚀 节点选择'],
}

LOCAL_TEMPLATE = {
    'port': 7890,
    'proxy-groups': [
        {'name': '🚀 节点选择', 'type': 'select',
         'proxies': ['♻️ 自动选择', '*', 'DIRECT']},
        {'name': '♻️ 自动选择', 'type': 'url-test', 'url': 'http://t', 'interval': 300,
         'proxies': ['*']},
        {'name': '🐟 漏网之鱼', 'type': 'select', 'proxies': ['🚀 节点选择', 'DIRECT']},
    ],
    'rules': ['DOMAIN-SUFFIX,github.com,🚀 节点选择', 'MATCH,🐟 漏网之鱼'],
}


def _tpl():
    return copy.deepcopy(LOCAL_TEMPLATE)


def _load_template():
    _, template = main.load_local_config()
    assert 'proxies' not in template, 'config.yaml 不应再包含本地节点段'
    return template


def test_airport_top_level_keys_never_enter_output():
    out = merge.merge_configs(_tpl(), copy.deepcopy(FAKE_REMOTE))
    assert [k for k in out if k != 'proxies'] == list(LOCAL_TEMPLATE)
    assert out['port'] == 7890
    assert 'dns' not in out and 'mixed-port' not in out


def test_airport_groups_and_rules_discarded():
    out = merge.merge_configs(_tpl(), copy.deepcopy(FAKE_REMOTE))
    assert merge.names_of(out['proxy-groups']) == [
        '🚀 节点选择', '♻️ 自动选择', '🐟 漏网之鱼']
    assert out['rules'] == LOCAL_TEMPLATE['rules']


def test_proxies_only_from_airport_deduped():
    out = merge.merge_configs(_tpl(), copy.deepcopy(FAKE_REMOTE))
    names = merge.names_of(out['proxies'])
    assert names == ['Airport-HK', 'Airport-JP'], names
    assert out['proxies'][0]['server'] == '1.2.3.4', '同名节点保留首个'


def test_placeholder_expands_in_groups():
    out = merge.merge_configs(_tpl(), copy.deepcopy(FAKE_REMOTE))
    groups = {g['name']: g for g in out['proxy-groups']}
    assert groups['🚀 节点选择']['proxies'] == [
        '♻️ 自动选择', 'Airport-HK', 'Airport-JP', 'DIRECT']
    assert groups['♻️ 自动选择']['proxies'] == ['Airport-HK', 'Airport-JP']


def test_no_placeholder_nodes_still_in_proxies_but_unreferenced():
    tpl = _tpl()
    for g in tpl['proxy-groups']:
        g['proxies'] = [m for m in g['proxies'] if m != '*']
    assert merge.uses_remote_placeholder(tpl) is False
    out = merge.merge_configs(tpl, copy.deepcopy(FAKE_REMOTE))
    assert merge.names_of(out['proxies']) == ['Airport-HK', 'Airport-JP']
    for g in out['proxy-groups']:
        assert 'Airport-HK' not in (g.get('proxies') or [])


def test_nodes_added_when_template_has_no_proxies_key():
    out = merge.merge_configs(_tpl(), copy.deepcopy(FAKE_REMOTE))
    assert 'proxies' in out
    assert list(out)[-1] == 'proxies'


def test_legacy_local_proxies_are_overwritten():
    tpl = _tpl()
    tpl['proxies'] = [{'name': 'Home', 'type': 'ss', 'server': '10.0.0.1', 'port': 1}]
    tpl['proxy-groups'].insert(0, {'name': 'Home', 'type': 'select', 'proxies': ['DIRECT']})
    out = merge.merge_configs(tpl, copy.deepcopy(FAKE_REMOTE))
    assert merge.names_of(out['proxies']) == ['Airport-HK', 'Airport-JP']
    assert out['proxies'][0]['server'] != '10.0.0.1'


def test_empty_remote_gives_empty_proxies_and_direct_fallback():
    out = merge.merge_configs(_tpl(), None)
    assert out['proxies'] == []
    groups = {g['name']: g for g in out['proxy-groups']}
    assert groups['♻️ 自动选择']['proxies'] == ['DIRECT']
    assert groups['🚀 节点选择']['proxies'] == ['♻️ 自动选择', 'DIRECT']
    assert '*' not in yaml.safe_dump(out, allow_unicode=True)


def test_real_config_has_no_local_nodes():
    _load_template()


def test_base64_fallback():
    text = yaml.safe_dump(FAKE_REMOTE, allow_unicode=True)
    b64 = __import__('base64').b64encode(text.encode()).decode()
    assert merge.parse_clash(b64)['port'] == 8888


def test_parse_clash_rejects_garbage():
    try:
        merge.parse_clash('not a yaml nor base64')
    except ValueError:
        pass
    else:
        raise AssertionError('应抛出 ValueError')


def test_find_dangling_rules():
    rules = ['DOMAIN-SUFFIX,a.com,机场组', 'MATCH,🐟 漏网之鱼',
             'IP-CIDR,1.1.1.1/32,DIRECT', 'DOMAIN-SUFFIX,b.com,Airport-HK']
    assert merge.find_dangling_rules(rules, ['🐟 漏网之鱼'], ['Airport-HK']) == [
        'DOMAIN-SUFFIX,a.com,机场组']


def test_find_dangling_members():
    groups = [
        {'name': 'G1', 'type': 'select', 'proxies': ['Airport-HK', 'DIRECT']},
        {'name': 'G2', 'type': 'select', 'proxies': ['__REMOTE_PROXIES__', '不存在节点']},
    ]
    assert merge.find_dangling_members(groups, ['G1', 'G2'], ['Airport-HK']) == [
        ('G2', '__REMOTE_PROXIES__'), ('G2', '不存在节点')]


def test_convert_uses_airport_nodes_only(monkeypatch):
    monkeypatch.setattr(main, 'refresh_subscription',
                        lambda sub_url, c, verify_ssl=True: (
                            copy.deepcopy(FAKE_REMOTE), 'upload=1; download=2'))
    text, userinfo = main.convert('http://fake', {'cache_ttl': 60}, _load_template())
    out = yaml.safe_load(text)
    assert userinfo == 'upload=1; download=2'
    assert out['port'] == 7890
    assert out['dns']['enhanced-mode'] == 'fake-ip'   # 本地 dns，机场的不得覆盖
    assert 'mixed-port' not in out                    # 机场独有 key 不进输出
    assert merge.names_of(out['proxies']) == ['Airport-HK', 'Airport-JP']
    assert all('google.com' not in r for r in out['rules'])


def test_failed_fetch_uses_minimal_config(monkeypatch):
    monkeypatch.setattr(main, 'refresh_subscription',
                        lambda sub_url, c, verify_ssl=True: (None, ''))
    text, userinfo = main.convert('https://example.com/sub', {}, _load_template())
    out = yaml.safe_load(text)
    assert out['proxies'] == []
    assert userinfo == ''
    for g in out['proxy-groups']:
        assert '*' not in (g.get('proxies') or [])


def test_deprecated_control_keys_are_stripped(tmp_path):
    cfg = tmp_path / 'config.yaml'
    cfg.write_text(
        'cache_ttl: 60\n'
        'password_hash: old\npassword: old\n'
        'sub_url: https://old/sub\nsub_url1: https://old/1\n'
        'basic_auth: u:p\nserver_url: http://x\n'
        'remove_keys: [a]\nport: 7890\n', encoding='utf-8')
    control, template = main.load_local_config(str(cfg))
    assert control['cache_ttl'] == 60
    assert template == {'port': 7890}
    for key in ('password', 'password_hash', 'sub_url', 'sub_url1',
                'basic_auth', 'server_url', 'remove_keys'):
        assert key not in template, key
