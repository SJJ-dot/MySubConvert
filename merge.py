"""Clash 配置转换核心（纯函数，不依赖 flask / gevent，便于测试）。

转换原则（机场只提供代理节点，其余一切以本地配置为准）：

1. 输出配置的顶层 key **完全取自本地配置**——顺序与内容都以本地 config.yaml 为准，
   机场除 `proxies`（代理节点）以外的内容一律不参与输出。
2. `proxies`：**只使用机场订阅带来的节点**，按 `name` 去重（同名保留首个）。
   本地配置不再提供任何节点。
3. 代理组只使用本地配置；组里的表达式 `*` 会展开为机场的全部节点名，
   用来把动态节点接入本地定义的代理组。YAML 中必须写作 `- "*"`，
   裸写 `- *` 是 YAML 别名语法，解析会直接失败。
"""

from collections import OrderedDict
from copy import deepcopy

import base64
import yaml


# 表达式：在代理组中代表「机场的全部代理节点」
REMOTE_PROXIES = '*'

# Clash 内置策略：规则的 target 指向它们时不算悬空
BUILTIN_POLICIES = {
    'DIRECT', 'REJECT', 'REJECT-DROP', 'PASS', 'COMPATIBLE', 'GLOBAL',
}


def parse_clash(text):
    """解析机场订阅内容，支持纯 YAML 或 base64(YAML)。

    返回 dict；无法解析时抛 ValueError。
    """
    if not text:
        raise ValueError('订阅内容为空')
    try:
        data = yaml.safe_load(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    try:
        decoded = base64.b64decode(text.strip(), validate=True)
        data = yaml.safe_load(decoded)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    raise ValueError('订阅内容不是合法的 Clash YAML')


def is_placeholder(item):
    """判断列表项是否为「插入机场节点」表达式。"""
    return isinstance(item, str) and item.strip() == REMOTE_PROXIES


def names_of(items):
    """取出列表项的 name 列表（跳过无 name 的畸形项），proxies / proxy-groups 通用。"""
    return [p['name'] for p in items or [] if isinstance(p, dict) and p.get('name')]


def remote_index(remote_proxies):
    """机场节点：name -> 定义（保持订阅中的顺序，同名只保留首个）。"""
    idx = OrderedDict()
    for p in remote_proxies or []:
        if isinstance(p, dict) and p.get('name'):
            idx.setdefault(p['name'], p)
    return idx


def expand_members(members, remote_names):
    """展开代理组成员里的表达式，并按首次出现位置去重。"""
    out = []
    for m in members or []:
        for name in (remote_names if is_placeholder(m) else [m]):
            if name not in out:
                out.append(name)
    return out


def merge_proxy_groups(template_groups, remote_names):
    """代理组只使用本地配置，并把组内的表达式展开为机场节点名。"""
    groups = []
    for g in template_groups or []:
        if not isinstance(g, dict):
            continue
        g = deepcopy(g)
        members = g.get('proxies')
        if members is not None:
            expanded = expand_members(members, remote_names)
            # 展开后为空（组内原本只有表达式，且没有机场节点）时兜底 DIRECT，
            # 避免输出非法配置：Clash 要求代理组至少有一个成员。
            g['proxies'] = expanded or ['DIRECT']
        groups.append(g)
    return groups


def find_dangling_rules(rules, group_names, node_names):
    """找出目标不存在的规则（如仍指向机场组名）。"""
    known = set(group_names or []) | set(node_names or []) | BUILTIN_POLICIES
    dangling = []
    for rule in rules or []:
        if not isinstance(rule, str) or not rule.strip():
            continue
        parts = [p.strip() for p in rule.split(',')]
        target = parts[2] if len(parts) >= 3 else parts[-1]
        if target not in known:
            dangling.append(rule)
    return dangling


def find_dangling_members(groups, group_names, node_names):
    """找出引用了不存在成员的代理组，返回 [(组名, 成员名)]。"""
    known = set(group_names or []) | set(node_names or []) | BUILTIN_POLICIES
    bad = []
    for g in groups or []:
        if not isinstance(g, dict):
            continue
        for m in g.get('proxies') or []:
            if isinstance(m, str) and m not in known:
                bad.append((g.get('name'), m))
    return bad


def uses_remote_placeholder(template):
    """本地代理组是否用到了表达式（本地已不再提供节点段）。"""
    for g in template.get('proxy-groups') or []:
        if isinstance(g, dict):
            members = g.get('proxies')
            if isinstance(members, list) and any(is_placeholder(x) for x in members):
                return True
    return False


def merge_configs(template, remote):
    """转换订阅：输出顶层 key 完全取自本地配置，机场只贡献代理节点。

    `proxies` 一律替换为机场节点；旧配置里残留的本地 `proxies` 段会被整体覆盖。
    本机无法拿到机场节点时，输出 `proxies` 为空列表，组内的 `*` 展开为空后兜底 DIRECT。

    :param template: 本地 Clash 模板（已剔除控制项）
    :param remote: 机场配置 dict，或 None（无订阅时）
    """
    remote = remote or {}
    nodes = remote_index(remote.get('proxies') or [])
    node_list = [deepcopy(p) for p in nodes.values()]

    # 用普通 dict 而非 OrderedDict：yaml.dump 会把 OrderedDict 序列化成
    # !!python/object/apply:collections.OrderedDict，客户端无法解析。
    # Python 3.7+ 的 dict 本身保序，足够。
    result = {}
    for k, v in template.items():
        if k == 'proxy-groups':
            result[k] = merge_proxy_groups(v, list(nodes))
        elif k == 'proxies':
            # 忽略旧配置里残留的本地节点，统一换成机场节点
            result[k] = node_list
        else:
            result[k] = deepcopy(v)

    if 'proxies' not in template:
        result['proxies'] = node_list
    return result
