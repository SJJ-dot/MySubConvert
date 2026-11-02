"""MySubConvert —— 机场订阅转换服务。

请求处理流程：
  1. 订阅在**后台线程**拉取，拉取成功后写入内存缓存（并落盘到 cache 文件，重启不丢）；
  2. 处理请求时**优先命中缓存**：
     - 有缓存且上次加载距今小于 cache_ttl（默认 60 秒）→ 直接用缓存，不等待；
     - 无缓存、或上次加载已超过 cache_ttl → 触发一次后台加载，并最多等待 3 秒
       （超时不等，有缓存就用缓存，无缓存则退化为本地最小配置）。
  3. 缓存未命中且无订阅地址时，根据本地配置生成最小配置文件（仅本地节点，不含机场内容）；
  4. 根据本地配置转换订阅文件：除代理节点外只使用本地配置，机场只贡献代理节点
     （插入位置由本地配置中的 * 表达式指定）。

缓存策略要点：
  - **同一订阅同一时刻只允许一个加载线程**（加载中再次触发会被忽略）；
  - **缓存一经写入即永久有效**，不因时间推移失效（缓存文件同样不过期）；
  - 加载失败不做任何缓存改动，下次请求超过 cache_ttl 后会自动重试。
"""

from gevent import monkey

monkey.patch_all()

import base64
import errno
import hashlib
import hmac
import json
import logging
import os
import ipaddress
import re
import secrets
import socket
import threading
import time
from copy import deepcopy

import requests
import yaml
from flask import (Flask, jsonify, make_response, redirect, request, Response)
from urllib3.exceptions import InsecureRequestWarning

import merge

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, 'config.yaml')
HOME_CACHE_FILE = os.path.join(BASE_DIR, 'home_cache.yaml')
# 机场配置缓存文件（成功拉取后落盘，进程重启后可直接命中，无需等首次拉取）
SUBCACHE_FILE = os.path.join(BASE_DIR, 'sub_cache.json')

# 后台加载的默认节流间隔（秒）：上次加载距今小于该值就不再触发加载
DEFAULT_CACHE_TTL = 60
# 请求触发加载后最多等待的秒数，超时直接返回
LOAD_WAIT_TIMEOUT = 3
# 单次拉取超时：(连接, 读取)
FETCH_TIMEOUT = (5, 50)

# 接口防爆破：单 IP 在窗口内的请求上限（触发后直接拒绝，返回 429）
RATE_LIMIT_MAX = 30
RATE_LIMIT_WINDOW = 60  # 秒

# 订阅地址：config.yaml 可配置 sub_url（默认）与 sub_url1 ~ sub_url5（备用）。
# 请求 ?sub_url=N（1~5）选择第 N 个，未传或回退时使用 sub_url。
SUB_URL_COUNT = 5
SUB_URL_KEYS = ['sub_url'] + ['sub_url%d' % i for i in range(1, SUB_URL_COUNT + 1)]

# 控制配置项（不会出现在输出的 Clash 配置中，合并前会被剥离）
CONTROL_KEYS = {
    'api_path',                     # 订阅接口路径（修改需重启）
    'password',                     # 【兼容旧配置】接口访问密码（明文，加载后自动升级为哈希）
    'password_hash',                # 接口访问密码的哈希（pbkdf2_sha256$...，唯一推荐写法）
    'basic_auth',                   # 动态更新 Home 节点 IP/端口 的基础认证 username:password
    'server_url',                   # 获取 Home 节点最新 IP/端口 的服务地址
    'cache_ttl',                    # 机场配置缓存时长（秒，0 表示不过期）
    # 以下三项已废弃：输出顶层 key 完全取自本地配置，无需再剥离；代理组与规则
    # 也只取本地配置，无需再排除/合并机场的组。
    # 仍列在控制项中，只为把旧配置里的残留剥离掉，避免泄漏进输出的 Clash 配置。
    'remove_keys',
    'exclude_groups',
    'merge_groups',
} | set(SUB_URL_KEYS)               # sub_url / sub_url1 ~ sub_url5

app = Flask(__name__)


# ===================== 日志 =====================
def configure_logging(app):
    fmt = '%(asctime)s - %(levelname)s - %(name)s - %(message)s'
    formatter = logging.Formatter(fmt)

    gunicorn_error = logging.getLogger('gunicorn.error')
    gunicorn_access = logging.getLogger('gunicorn.access')

    if gunicorn_error.handlers:
        handlers = gunicorn_error.handlers[:]
        root_level = gunicorn_error.level
    else:
        logging.basicConfig(level=logging.INFO, format=fmt)
        handlers = logging.root.handlers[:]
        root_level = logging.root.level

    for h in handlers:
        h.setFormatter(formatter)

    logging.root.handlers = handlers
    logging.root.setLevel(root_level)

    app.logger.handlers = handlers[:]
    app.logger.setLevel(root_level)
    app.logger.propagate = False

    werkzeug_logger = logging.getLogger('werkzeug')
    werkzeug_logger.handlers = handlers[:]
    werkzeug_logger.setLevel(root_level)
    werkzeug_logger.propagate = False

    if gunicorn_access.handlers:
        gunicorn_access.handlers = handlers[:]
        gunicorn_access.setLevel(root_level)
        gunicorn_access.propagate = False


configure_logging(app)


@app.before_request
def log_request():
    g_start = time.time()
    raw = request.get_data(cache=True)
    try:
        body = raw.decode('utf-8', errors='replace')
    except Exception:
        body = '<binary>'
    if len(body) > 2000:
        body = body[:2000] + '...[truncated]'
    body = mask_secret_fields(body)

    from urllib.parse import urlencode
    args_multi = request.args.to_dict(flat=False)
    sanitized_args = {
        k: (['***'] if k.lower() == 'password' else v)
        for k, v in args_multi.items()
    }
    args_for_log = {
        k: (v[0] if isinstance(v, list) and len(v) == 1 else v)
        for k, v in sanitized_args.items()
    }
    query = mask_secret_fields(urlencode(sanitized_args, doseq=True))
    path = request.path + ('?' + query if query else '')

    logging.info(
        "INCOMING %s %s %s Headers=%s Args=%s Body=%s",
        request.remote_addr, request.method, path,
        dict(request.headers), args_for_log, body,
    )


# JSON / 表单里凡是名字带 password 的字段，值一律替换成 ***
_SECRET_FIELD_RE = re.compile(
    r'(["\']?[\w.-]*password[\w.-]*["\']?\s*[:=]\s*)'
    r'("(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|[^&\s,}]+)',
    re.IGNORECASE)


def _mask_secret_value(m):
    """把值换成 `***`；带引号的值补回同种引号，免得把 JSON 文本写坏。"""
    val = m.group(2)
    return m.group(1) + ('%s***%s' % (val[0], val[0]) if val[:1] in ('"', "'")
                         else '***')


def mask_secret_fields(s):
    """把报文里形如 `password=xx` / `"new_password": "xx"` 的值抹成 `***`。

    请求日志是要长期留存（甚至外送）的明文文本，而登录表单、改密码接口、
    订阅请求都带着口令：`Body=password=abc123` 会把口令原样写进日志 ——
    相当于「换了个地方继续存明文」。所以**统一在写日志这一步**抹掉，
    任何新接口只要字段名里带 password 就自动受益。
    """
    if not s:
        return s
    return _SECRET_FIELD_RE.sub(_mask_secret_value, s)


# ===================== 配置加载 =====================
# 配置缓存：内容未变时直接返回上次结果，避免每个请求都读盘 + 解析 YAML。
# 用「文件内容哈希」而不是 mtime 作缓存键——mtime 粒度粗，保存后立刻重载会撞上
# 同一个时间戳从而读到旧值（实测踩到过），哈希则不会。
_config_lock = threading.RLock()
_config_cache = None      # (path, digest, control, template)
_config_dirty = True      # 由网页界面置位，强制下次读取时重新加载


# ===================== 访问密码：只保存哈希 =====================
# config.yaml 会被界面读到、被备份、被 git 提交——明文口令一旦泄漏，
# 等于把「订阅内容 + 配置编辑权」一起交出去。所以：
#   - 配置里**只存哈希**：`password_hash: pbkdf2_sha256$迭代次数$salt$摘要`；
#   - salt 每次随机：同一口令两次导出的哈希不同，拖库也凑不出彩虹表；
#   - 迭代 20 万次：单次校验约 100ms，离线爆破成本高到不划算（stdlib 实现，无新依赖）；
#   - **默认值为空**（未设置密码）：此时订阅接口一律拒绝，界面提示立即设置；
#   - 旧配置里的明文 `password` 仍然认（否则升级就把自己锁在门外），
#     但**首次加载就地改写成哈希**（见 migrate_legacy_password），明文不再落盘。
PW_MIN_LEN = 8            # 新密码最短长度
PW_MAX_LEN = 256
PBKDF2_ITERATIONS = 200000
_PW_ALGO = 'pbkdf2_sha256'
_HASH_KEY = 'password_hash'
_LEGACY_KEY = 'password'


def hash_password(pw, iterations=PBKDF2_ITERATIONS):
    """导出口令摘要：`pbkdf2_sha256$迭代次数$salt$摘要`（salt 每次随机）。"""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac('sha256', pw.encode('utf-8'), salt, iterations)
    return '%s$%d$%s$%s' % (_PW_ALGO, iterations,
                            base64.b64encode(salt).decode('ascii'),
                            base64.b64encode(dk).decode('ascii'))


def verify_password(pw, stored):
    """校验明文口令：匹配哈希格式的存储值，也认旧配置里的明文。

    空口令、空存储值一律算失败：未设置密码时不能被 `?password=` 空值绕过。
    """
    stored = str(stored or '')
    pw = pw or ''
    if not stored:
        return False
    if '$' not in stored:
        # 旧配置的明文口令（加载时已尝试自动升级，这里只做兜底）
        return hmac.compare_digest(pw.encode('utf-8'), stored.encode('utf-8'))
    try:
        algo, iters, salt_b64, hash_b64 = stored.split('$', 3)
        if algo != _PW_ALGO:
            return False
        salt = base64.b64decode(salt_b64)
        want = base64.b64decode(hash_b64)
    except Exception:
        logging.warning("password_hash 无法解析，按校验失败处理")
        return False
    got = hashlib.pbkdf2_hmac('sha256', pw.encode('utf-8'), salt, int(iters))
    return hmac.compare_digest(got, want)


def stored_password(control):
    """配置里已保存的密码串（哈希优先，兼容旧明文）；未设置时返回 ''。"""
    return str(control.get(_HASH_KEY) or control.get(_LEGACY_KEY) or '')


# os.replace 在这些 errno 上会失败但值得降级重试（其余照旧抛出）
_REPLACE_RETRY_ERRNOS = (
    getattr(errno, 'EBUSY', None),
    getattr(errno, 'EPERM', None),
    getattr(errno, 'EACCES', None),
    getattr(errno, 'EXDEV', None),
    getattr(errno, 'EROFS', None),
)


def replace_file(tmp, path):
    """用 `tmp` 的内容替换 `path`：优先原子替换，被文件系统拒绝时降级为原地覆盖写。

    Docker 把宿主机**单个文件** bind mount 进容器时
    （`-v ./config.yaml:/app/config.yaml`），往挂载点上 rename 会被内核拒绝：
    `Errno 16 Device or resource busy`——这是 bind mount 的固有行为，和权限无关，
    容器里手动 `mv config.yaml.tmp config.yaml` 也是同样的错；而宿主机上下载改写
    后上传是对**宿主机那一侧**的文件操作，不受影响，所以会有「手动能改、界面保存
    报错」的差别。

    降级路径：直接打开原文件覆盖写（写前已经备份过 `.bak`），原子性差一点，但
    内容完整性与原来一致；确实只读（`EROFS` 等）时会在这里抛出明确错误。
    """
    try:
        os.replace(tmp, path)
        return
    except OSError as e:
        if e.errno not in _REPLACE_RETRY_ERRNOS:
            raise
        logging.warning("原子替换 %s 失败（%s），改为原地覆盖写",
                        os.path.basename(path), e)

    try:
        with open(tmp, 'r', encoding='utf-8') as src:
            data = src.read()
        with open(path, 'w', encoding='utf-8') as dst:
            dst.write(data)
            dst.flush()
            os.fsync(dst.fileno())
    finally:
        # 原地写成功与否都不留垃圾：tmp 已经无用（或压根没写成）
        try:
            os.remove(tmp)
        except OSError:
            pass


def write_config_file(path, text):
    """写回配置：先备份 .bak，再 tmp → replace 原子替换。

    原子替换保证写一半断电也只会留下旧文件或新文件，不会出现半个文件；
    目标文件被 bind mount（Docker）时自动降级为原地覆盖写，见 `replace_file`。
    """
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                old = f.read()
            with open(path + '.bak', 'w', encoding='utf-8') as f:
                f.write(old)
        except Exception as e:
            logging.warning("备份原配置失败（继续写入）: %s", e)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    replace_file(tmp, path)


def migrate_legacy_password(path, control):
    """旧配置里的明文 `password` → `password_hash`（原地改写，明文不再落盘）。

    只在「有明文、且尚没有哈希」时执行一次。行位置与行尾注释都保留，
    界面上没有的字段也不会被整理掉；改写失败（配置只读挂载等）不影响本次使用
    ——明文仍然有效，下次加载会再试一次。
    """
    plain = str(control.get(_LEGACY_KEY) or '')
    if not plain or str(control.get(_HASH_KEY) or ''):
        return control

    hashed = hash_password(plain)
    try:
        with _config_lock:
            with open(path, 'r', encoding='utf-8') as f:
                text = f.read()
            new_lines = []
            replaced = False
            for line in text.splitlines(keepends=True):
                stripped = line.rstrip('\n').rstrip('\r')
                # 只认 0 缩进的 `password:`：节点里的 `password: xxx` 是节点自己的东西
                if not replaced and not line[:1].isspace() \
                        and stripped.startswith(_LEGACY_KEY + ':'):
                    idx = stripped.find(' #')
                    comment = stripped[idx:] if idx >= 0 else ''
                    new_lines.append('%s: %s%s\n' % (_HASH_KEY, hashed, comment))
                    replaced = True
                else:
                    new_lines.append(line)
            if not replaced:
                return control
            write_config_file(path, ''.join(new_lines))
        logging.warning("检测到明文 password，已就地升级为 password_hash"
                        "（%s 中不再保存明文）", os.path.basename(path))
    except Exception as e:
        logging.warning("明文密码升级为哈希失败，本次继续使用旧配置: %s", e)
        return control

    control = dict(control)
    control.pop(_LEGACY_KEY, None)
    control[_HASH_KEY] = hashed
    return control


def read_yaml_config(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except Exception as e:
        logging.error("读取 YAML 配置失败 %s: %s", file_path, e)
        return None


def load_local_config(path=CONFIG_FILE):
    """读取 config.yaml，拆分为 (control 控制项, template Clash 模板)。

    带缓存：内容未变时直接返回上次结果（避免每个请求重复解析）；
    文件被外部修改（或网页界面保存时置位 _config_dirty）后自动重新加载。
    """
    global _config_cache, _config_dirty

    if path != CONFIG_FILE:
        raw = read_yaml_config(path) or {}
        control = {k: raw.get(k) for k in CONTROL_KEYS if k in raw}
        template = {k: v for k, v in raw.items() if k not in CONTROL_KEYS}
        return control, template

    with _config_lock:
        try:
            with open(path, 'rb') as f:
                digest = hashlib.sha1(f.read()).hexdigest()
        except Exception:
            digest = None

        if _config_cache and not _config_dirty and _config_cache[0] == path \
                and _config_cache[1] == digest:
            return _config_cache[2], _config_cache[3]

        raw = read_yaml_config(path) or {}
        control = {k: raw.get(k) for k in CONTROL_KEYS if k in raw}
        template = {k: v for k, v in raw.items() if k not in CONTROL_KEYS}
        # 旧配置里的明文口令：就地升级为哈希（失败也不影响本次使用）
        control = migrate_legacy_password(path, control)
        _config_cache = (path, digest, control, template)
        _config_dirty = False
        return control, template


def invalidate_config():
    """置位配置缓存失效标记，使下次 load_local_config() 重新读盘（保存后调用）。"""
    global _config_dirty
    with _config_lock:
        _config_dirty = True


def control_int(control, key, default):
    """读取控制项里的整数，非法或缺失时用默认值。"""
    try:
        val = int(control.get(key, default))
    except (TypeError, ValueError):
        return default
    return val if val > 0 else default


def resolve_sub_url(requested, control):
    """把请求参数 sub_url 解析为真实订阅地址。

    - 未传或为空：使用 config.yaml 中的 `sub_url`；
    - `?sub_url=N`（1~5）：取 config.yaml 中的 `sub_urlN`（为空则回退 `sub_url`）；
    - 数字超出 1~5：使用 `sub_url`；
    - 传入完整地址（含非数字）：原样作为订阅地址，合法性由下游 `_url_is_safe`
      把关（仅允许公网 http/https，内网/云元数据等地址会被拦截）。
    """
    requested = str(requested or '').strip()
    if not requested:
        return control.get('sub_url') or ''

    if requested.isdigit():
        idx = int(requested)
        if 1 <= idx <= SUB_URL_COUNT:
            url = control.get('sub_url%d' % idx) or ''
            if url:
                logging.info("按请求选择订阅地址: sub_url=%s -> sub_url%d", requested, idx)
                return url
            logging.info("sub_url%d 未配置，回退默认 sub_url", idx)
            return control.get('sub_url') or ''
        logging.info("请求的 sub_url=%s 超出 1~%d 范围，使用默认 sub_url",
                     requested, SUB_URL_COUNT)
        return control.get('sub_url') or ''

    # 非数字：视为完整订阅地址（合法性由下游 _url_is_safe 把关）
    return requested


# ===================== 安全：SSRF 防护 + 接口限流 =====================
def _client_ip():
    """取真实客户端 IP（部署在反向代理后时优先用 X-Forwarded-For）。"""
    fwd = request.headers.get('X-Forwarded-For', '')
    if fwd:
        return fwd.split(',')[0].strip()
    return request.remote_addr or 'unknown'


_rate_lock = threading.Lock()
_rate_hits = {}            # ip -> [timestamp, ...]


def _rate_limited(ip):
    """单 IP 滑动窗口限流；超过上限返回 True（应拒绝）。"""
    now = time.time()
    with _rate_lock:
        hits = _rate_hits.get(ip)
        if hits is None:
            hits = []
            _rate_hits[ip] = hits
        hits[:] = [t for t in hits if now - t < RATE_LIMIT_WINDOW]
        if len(hits) >= RATE_LIMIT_MAX:
            return True
        hits.append(now)
        return False


def _url_is_safe(url):
    if not url:
        return False
    try:
        from urllib.parse import urlparse
        p = urlparse(url)
    except Exception:
        return False
    if p.scheme not in ('http', 'https') or not p.hostname:
        return False
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except Exception:
        logging.warning("SSRF 防护：无法解析主机 %s，拒绝请求", p.hostname)
        return False
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if (not ip.is_global or ip.is_private or ip.is_loopback
                or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified):
            logging.warning("SSRF 防护：目标 %s 解析到非公网地址 %s，拒绝请求",
                            p.hostname, addr)
            return False
    return True


# ===================== 订阅获取：后台加载 + 内存/文件缓存 =====================
# sub_url -> {'ts': float, 'data': dict, 'userinfo': str}
remote_cache = {}
# sub_url -> threading.Thread：正在加载中的订阅（同一订阅同时只允许一个加载线程）
_loading = {}
# sub_url -> threading.Event：加载完成后置位，供等待方唤醒
_load_done = {}
_state_lock = threading.RLock()

# 拉取订阅统一使用的请求头
SUB_HEADER = {'Accept': '*/*', 'User-Agent': 'clash-verge/v2.4.7'}


def _load_cache_file():
    """进程启动时读入落盘的订阅缓存（成功写入的缓存永不失效）。"""
    try:
        with open(SUBCACHE_FILE, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except FileNotFoundError:
        return
    except Exception as e:
        logging.error("读取订阅缓存文件失败 %s: %s", SUBCACHE_FILE, e)
        return

    if not isinstance(raw, dict):
        return
    with _state_lock:
        for sub_url, item in raw.items():
            if isinstance(item, dict) and isinstance(item.get('data'), dict):
                remote_cache[sub_url] = {
                    'ts': float(item.get('ts') or 0),
                    'data': item['data'],
                    'userinfo': item.get('userinfo') or '',
                }
    if remote_cache:
        logging.info("已从缓存文件加载 %d 个订阅: %s",
                     len(remote_cache), list(remote_cache))


def _save_cache_file():
    """把内存缓存整体落盘（原子替换，避免写入中途被读到半截文件）。"""
    with _state_lock:
        snapshot = {k: dict(v) for k, v in remote_cache.items()}
    tmp = SUBCACHE_FILE + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(snapshot, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        # 同样照顾 bind mount 的缓存文件（替换不了就原地覆盖写）
        replace_file(tmp, SUBCACHE_FILE)
    except Exception as e:
        logging.error("写入订阅缓存文件失败 %s: %s", SUBCACHE_FILE, e)


def get_cached(sub_url):
    """读取缓存，返回 (data, userinfo, age)；无缓存时 age 为 None。

    缓存永不失效，age 只用于判断是否需要触发重新加载。
    """
    with _state_lock:
        cached = remote_cache.get(sub_url)
        if not cached:
            return None, '', None
        return deepcopy(cached['data']), cached['userinfo'], time.time() - cached['ts']


def _fetch_and_cache(sub_url, verify_ssl=True):
    """加载线程主体：拉取机场订阅并更新缓存。失败时不改动任何缓存。"""
    try:
        if not _url_is_safe(sub_url):
            logging.error("拒绝加载订阅（SSRF 防护拦截）：%s", sub_url)
            return
        resp = requests.get(sub_url, headers=SUB_HEADER, verify=verify_ssl,
                            timeout=FETCH_TIMEOUT)
        resp.encoding = 'utf-8'
        if resp.status_code != 200:
            raise ValueError('意外的状态码 %s' % resp.status_code)
        userinfo = resp.headers.get('subscription-userinfo', '')
        data = merge.parse_clash(resp.text)
        with _state_lock:
            remote_cache[sub_url] = {'ts': time.time(), 'data': data,
                                     'userinfo': userinfo}
        _save_cache_file()
        logging.info("加载成功：订阅 %s，节点 %d 个（缓存已更新）",
                     sub_url, len(data.get('proxies') or []))
    except Exception as e:
        logging.error("加载失败：订阅 %s: %s（沿用原缓存，不做改动）", sub_url, e)
    finally:
        with _state_lock:
            _loading.pop(sub_url, None)
            ev = _load_done.pop(sub_url, None)
        if ev:
            ev.set()


def trigger_load(sub_url, verify_ssl=True):
    """触发一次后台加载；正在加载中的订阅不重复触发。

    :return: 本次是否真的启动了新线程
    """
    if not sub_url:
        return False
    with _state_lock:
        if sub_url in _loading:
            logging.info("订阅 %s 正在加载中，本次不重复触发", sub_url)
            return False
        ev = threading.Event()
        _load_done[sub_url] = ev
        th = threading.Thread(target=_fetch_and_cache, args=(sub_url, verify_ssl),
                              name='sub-loader', daemon=True)
        _loading[sub_url] = th
    logging.info("触发后台加载订阅: %s", sub_url)
    th.start()
    return True


def wait_load(sub_url, timeout=LOAD_WAIT_TIMEOUT):
    """等待该订阅的加载完成，返回是否已完成（在超时前完成 / 根本没有待等事件）。

    注意：加载线程结束时会把自己从 _load_done 里摘掉。若此时才来查询，
    get() 拿不到事件 —— 那是「已经加载完」而非「没在等」，必须按完成处理，
    否则会误报「等待超过 3 秒」，把排查方向带偏。
    """
    with _state_lock:
        ev = _load_done.get(sub_url)
        if ev is None:
            return sub_url not in _loading     # 已摘除且不在加载中 = 已完成
    return ev.wait(timeout)


def refresh_subscription(sub_url, control, verify_ssl=True):
    """按缓存优先策略取回用于合并的订阅配置，返回 (config|None, userinfo)。

    - 有缓存且上次加载距今小于 cache_ttl → 直接返回缓存（不等待）；
    - 否则触发后台加载并最多等待 LOAD_WAIT_TIMEOUT 秒：
      等到新内容就返回新内容，超时（或加载失败）则返回原缓存；
    - 完全没有缓存 → 返回 (None, '')，由调用方生成最小配置文件。
    """
    ttl = control_int(control, 'cache_ttl', DEFAULT_CACHE_TTL)
    data, userinfo, age = get_cached(sub_url)

    if data is not None and age is not None and age < ttl:
        logging.info("缓存命中：订阅 %s（距今 %d 秒 < %d 秒），直接返回",
                     sub_url, int(age), ttl)
        return data, userinfo

    # 缓存缺失或已超过 cache_ttl：触发加载并有限等待
    trigger_load(sub_url, verify_ssl)
    started = time.time()
    finished = wait_load(sub_url, LOAD_WAIT_TIMEOUT)
    waited = time.time() - started
    if not finished:
        logging.warning("等待订阅 %s 加载超过 %d 秒（已等 %.1f 秒），先返回现有内容",
                        sub_url, LOAD_WAIT_TIMEOUT, waited)
    else:
        logging.info("订阅 %s 加载完成，等待 %.2f 秒", sub_url, waited)

    new_data, new_userinfo, new_age = get_cached(sub_url)
    if new_age is not None and (age is None or new_age < age):
        logging.info("使用刚加载的订阅：%s（节点 %d 个）",
                     sub_url, len((new_data or {}).get('proxies') or []))
        return new_data, new_userinfo

    if new_data is not None:
        logging.info("沿用原缓存（加载未在 %d 秒内完成或加载失败）: %s",
                     LOAD_WAIT_TIMEOUT, sub_url)
        return new_data, new_userinfo

    logging.info("无可用缓存: %s", sub_url)
    return None, ''


# 兼容旧调用方式：直接拉取（不走缓存策略），供自测 / 排查使用
def fetch_remote(sub_url, ttl=DEFAULT_CACHE_TTL):
    """拉取机场订阅并更新缓存，返回 (dict|None, userinfo)。失败返回缓存。"""
    _fetch_and_cache(sub_url)
    data, userinfo, _ = get_cached(sub_url)
    return data, userinfo


# ===================== Home 节点动态 IP =====================
def load_home_cache():
    # home_cache.yaml 初始可能不存在，缺失时静默返回空（不打印 ERROR）
    try:
        with open(HOME_CACHE_FILE, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except FileNotFoundError:
        return {}
    except Exception as e:
        logging.error("读取 Home 缓存失败 %s: %s", HOME_CACHE_FILE, e)
        return {}


def save_home_cache(data):
    try:
        with open(HOME_CACHE_FILE, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, allow_unicode=True, sort_keys=False)
    except Exception as e:
        logging.error("写入 Home 缓存失败: %s", e)


def apply_home_cache(template):
    """将动态刷新的 Home 节点 IP/端口应用到本地模板（仅内存，不修改 config.yaml）。"""
    home = load_home_cache()
    if not home:
        return
    name = home.get('name')
    for p in template.get('proxies') or []:
        if p.get('name') == name:
            if 'server' in home:
                p['server'] = home['server']
            if 'port' in home:
                p['port'] = int(home['port'])


def refresh_proxy_ip_port(control):
    """从 server_url 获取 Home 节点最新 IP/端口并持久化到 home_cache.yaml。"""
    basic_auth = control.get('basic_auth')
    url = control.get('server_url')
    if not url:
        return
    try:
        headers = {}
        if basic_auth:
            encoded = base64.b64encode(basic_auth.encode('utf-8')).decode('utf-8')
            headers['Authorization'] = 'Basic ' + encoded
        # server_url 是配置文件里由运维自己定义的可信地址（常用于内网/局域网服务
        # 上报公网 IP），不受 SSRF 防护限制；默认不校验证书（兼容自签），
        # 如需开启证书校验可在 config.yaml 设 verify_ssl: true
        resp = requests.get(url, headers=headers,
                            verify=control.get('verify_ssl', False),
                            timeout=(5, 15))
        resp.encoding = 'utf-8'
        if resp.status_code != 200:
            logging.info("刷新 Home IP 失败，状态码: %s", resp.status_code)
            return
        data = resp.json()
        ip = data.get('ip')
        port = data.get('port')
        if not ip or not port:
            logging.info("刷新 Home IP 返回为空")
            return
        save_home_cache({'name': 'Home', 'server': ip, 'port': int(port)})
        logging.info("刷新 Home IP 成功 -> %s:%s", ip, port)
    except Exception as e:
        logging.error("刷新 Home IP 异常: %s", e)


# ===================== 生成最小配置文件 =====================
def build_minimal_config(template):
    """机场订阅与缓存都不可用时，根据本地配置生成最小配置文件。

    本地模板本身就是最小可用配置：只含本地节点（Home）与本地代理组 / 规则，
    不含任何机场内容。本地代理组里的 * 表达式在此分支展开为空，
    组内保留其余本地成员（整组为空时兜底 DIRECT），客户端仍能正常分流。
    """
    logging.info("无订阅可用，根据本地配置生成最小配置文件")
    return deepcopy(template)


def load_subscription(sub_url, control, template, verify_ssl=True):
    """获取待转换的订阅配置，返回 (config, userinfo)。

    缓存优先：命中新鲜缓存直接返回；否则触发后台加载并最多等 3 秒；
    始终无缓存（且无 sub_url）时退化为本地最小配置文件。

    :param sub_url: 机场订阅地址（为空则跳过加载，直接生成最小配置文件）
    :param control: 控制项配置（取 cache_ttl 作为加载节流间隔）
    :param template: 本地配置模板（退化为最小配置时据此生成）
    """
    if not sub_url:
        logging.info("未配置 sub_url，跳过订阅加载")
        return build_minimal_config(template), ''

    config, userinfo = refresh_subscription(sub_url, control, verify_ssl=verify_ssl)
    if config is None:
        return build_minimal_config(template), ''
    return config, userinfo


# ===================== 第 4 步：订阅文件转换（合并入口） =====================
def convert(sub_url, control, template, verify_ssl=True):
    """根据本地配置转换订阅文件。

    转换规则（详见 merge.merge_configs）：
    - 输出顶层 key 完全取自本地配置，机场除代理节点外的内容一律丢弃；
    - 代理节点 = 本地节点 + 机场节点（按 name 去重，本地同名优先）；
    - 机场节点的插入位置由本地配置中的 merge.REMOTE_PROXIES 表达式（`*`）指定。
    """
    apply_home_cache(template)

    if any(control.get(k) for k in ('remove_keys', 'exclude_groups', 'merge_groups')):
        logging.info("remove_keys / exclude_groups / merge_groups 已废弃"
                     "（输出只用本地配置），本次忽略")

    remote, userinfo = load_subscription(sub_url, control, template, verify_ssl=verify_ssl)

    merged = merge.merge_configs(template, remote)

    remote_count = len((remote or {}).get('proxies') or [])
    logging.info(
        "转换完成，节点 %d 个（含机场 %d 个）/ 代理组 %d 个 / 规则 %d 条",
        len(merged.get('proxies') or []), remote_count,
        len(merged.get('proxy-groups') or []),
        len(merged.get('rules') or []),
    )
    if remote_count and not merge.uses_remote_placeholder(template):
        logging.warning(
            "本地配置未使用 %s 表达式，机场 %d 个节点未被任何代理组引用",
            merge.REMOTE_PROXIES, remote_count)

    group_names = merge.names_of(merged.get('proxy-groups') or [])
    node_names = merge.names_of(merged.get('proxies') or [])

    dangling = merge.find_dangling_rules(merged.get('rules') or [], group_names, node_names)
    if dangling:
        logging.warning(
            "%d 条规则的目标不存在（需在本地配置中定义对应的组或节点）: %s",
            len(dangling), dangling[:3],
        )

    bad_members = merge.find_dangling_members(
        merged.get('proxy-groups') or [], group_names, node_names)
    if bad_members:
        logging.warning(
            "%d 个代理组成员不存在（检查拼写；旧版表达式 __REMOTE_PROXIES__ "
            "现已改为 \"%s\"）: %s",
            len(bad_members), merge.REMOTE_PROXIES, bad_members[:3],
        )
    return yaml.dump(merged, allow_unicode=True, sort_keys=False), userinfo


# ===================== 路由 =====================
try:
    _c, _ = load_local_config()
    API_PATH = '/' + str(_c.get('api_path', 'api')).lstrip('/')
except Exception:
    API_PATH = '/api'

# 进程启动时读入落盘缓存，重启后首个请求即可直接命中，无需等待拉取
_load_cache_file()


@app.route(API_PATH)
def api():
    ip = _client_ip()
    if _rate_limited(ip):
        logging.warning("接口请求过于频繁，已限流: %s", ip)
        return 'Hello World!', 429

    control, template = load_local_config()
    stored = stored_password(control)
    if not stored:
        # 没设密码时的默认行为是「一律拒绝」：宁可配不出来，也不能把订阅交给陌生人
        logging.warning("未设置访问密码，订阅接口拒绝请求（请先在 config.yaml 中设置 password_hash）")
        return 'Hello World!'
    if not verify_password(request.args.get('password'), stored):
        return 'Hello World!'

    verify_ssl = control.get('verify_ssl', False)
    refresh_proxy_ip_port(control)

    sub_url = resolve_sub_url(request.args.get('sub_url'), control)
    clash_yaml, userinfo = convert(sub_url, control, template, verify_ssl=verify_ssl)
    if clash_yaml is None:
        return 'Hello World!'

    headers = {}
    if userinfo:
        headers['subscription-userinfo'] = userinfo
    else:
        logging.info("本次响应未携带 subscription-userinfo（客户端将保留上次显示值）")
    return Response(clash_yaml, mimetype='text/plain', headers=headers)


@app.route('/health')
def health():
    return 'ok'


if __name__ == '__main__':
    from gevent.pywsgi import WSGIServer

    http_server = WSGIServer(('0.0.0.0', 5000), app)
    http_server.serve_forever()
