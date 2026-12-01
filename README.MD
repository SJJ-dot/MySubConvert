# MySubConvert

机场订阅转换服务：把机场订阅中的**代理节点**接入本地定义的 Clash 代理组/规则，返回一份完整可用的 Clash 配置。

- **节点**：全部来自机场订阅。本项目不提供本地节点配置（旧配置里的 `proxies` 段会被忽略并整体覆盖）。
- **其余一切**：端口、`dns`、代理组、规则、客户端行为等全部取自 `config.yaml`。换机场只改变节点列表，客户端行为不变。

## 请求处理流程

订阅在后台线程加载，请求优先吃缓存——机场慢或挂掉都不会拖住客户端。

| 步骤 | 条件 | 行为 |
| --- | --- | --- |
| ① 缓存命中 | 有缓存，且上次加载距今 < `cache_ttl`（默认 60 秒） | 直接返回缓存，不等待、不请求机场 |
| ② 触发加载 | 无缓存，或上次加载已超过 `cache_ttl` | 触发一次后台加载，最多等 3 秒；等到新内容就用新的，超时则用旧缓存 |
| ③ 最小配置 | 机场始终拉取不到数据 | 按本地模板生成最小配置：`proxies` 为空，组里的 `*` 展开为空（空组兜底 `DIRECT`） |
| ④ 转换 | 总是执行 | 顶层内容、代理组、规则取本地；`proxies` 完全取机场节点 |

缓存要点：

- 同一订阅同时只允许一个加载线程，不会堆积请求；
- 缓存成功写入后**永不过期**并落盘 `sub_cache.json`，进程重启后首个请求即可命中；
- 加载失败不改动缓存，超过 `cache_ttl` 后自动重试；
- 请求最多等待 3 秒，绝不长时间挂住。

## 转换规则

| 内容 | 策略 |
| --- | --- |
| 顶层 key 与顺序 | 完全按 `config.yaml`，机场的顶层 key 一个都不进入输出 |
| `proxies` | **完全取机场订阅**，按 `name` 去重（同名保留首个）；本地不定义节点 |
| `proxy-groups` | 只使用本地配置，机场的组整体丢弃 |
| `rules` | 只使用本地配置，机场的规则整体丢弃 |

### 表达式 `*`：把机场节点接入代理组

在代理组的 `proxies` 列表里写 `"*"`，表示“此处展开为机场带来的全部节点”：

```yaml
proxy-groups:
  - name: 🚀 节点选择
    type: select
    proxies:
      - ♻️ 自动选择
      - "*"                # ← 展开为机场的全部节点
      - DIRECT
  - name: ♻️ 自动选择
    type: url-test
    url: http://www.gstatic.com/generate_204
    interval: 300
    proxies:
      - "*"
```

> ⚠️ YAML 中必须写成 `- "*"`（带引号）。裸写 `- *` 是 YAML 别名语法，解析会直接失败。

- 展开时按首次出现位置去重；
- 组内只有 `*` 且没有机场节点时，兜底为 `DIRECT`，避免输出非法配置；
- 配置里若完全没用 `*`，机场节点仍会进入顶层 `proxies`，但不会被任何组引用（日志会告警）。

## 接口

### `GET /api`（路径由 `api_path` 决定）

| 参数 | 说明 |
| --- | --- |
| `sub_url` | **必填**，完整订阅地址（如 `https://example.com/subscribe`）。不传或为空时返回 `Hello World!`。不再支持数字槽位。 |

服务**无访问密码**。地址仅允许公网 http/https，内网 / 回环 / 云元数据地址会被 SSRF 防护拦截。成功返回 `text/plain` 的 Clash 配置；若机场返回 `subscription-userinfo`，原样透传该响应头。单 IP 有请求限流（30 次 / 60 秒），超限返回 429。

示例：

```text
/api?sub_url=https%3A%2F%2Fexample.com%2Fsubscribe
```

### `GET /health`

返回 `ok`。

> 早期版本的 `/ui` 网页配置界面已移除；配置直接编辑 `config.yaml`，保存后重启进程生效（`api_path` 修改同样需要重启）。

## 配置项（config.yaml）

控制项（不会出现在输出中）：

| 配置项 | 说明 |
| --- | --- |
| `api_path` | 订阅接口路径，默认 `/api` |
| `cache_ttl` | 缓存重新加载间隔（秒，默认 60）；缓存本身写入后永不过期 |
| `verify_ssl` | 拉取订阅时是否校验证书（默认 false，兼容自签） |

> 以下旧键均已废弃，代码仍会把它们剥离，不会泄漏到输出中，可自行删除：
> `password` / `password_hash`（访问密码）、`sub_url` ~ `sub_url5`（默认与备用订阅地址）、
> `basic_auth` / `server_url`（Home 节点动态 IP）、`remove_keys` / `exclude_groups` / `merge_groups`。

其下为 Clash 配置本体（顶层 key、`proxy-groups`、`rules` 等）。`proxies` 段即使写了也会被机场节点覆盖，建议直接删掉。

### 最小示例

```yaml
api_path: /api
cache_ttl: 60

port: 7890
socks-port: 7891
mode: rule
proxy-groups:
  - name: 🚀 节点选择
    type: select
    proxies:
      - "*"
      - DIRECT
rules:
  - MATCH,🚀 节点选择
```

> `config.yaml` 可能包含内网域名等敏感信息，**不要提交到公开仓库**。

## 运行

```bash
pip install -r requirements.txt
python main.py            # 监听 0.0.0.0:5000
```

Docker：

```bash
docker build -t mysubconvert .
docker run -d --name mysubconvert -p 5000:5000 \
  -v /path/to/config.yaml:/app/config.yaml \
  mysubconvert
```

配置放在容器内 `/app/config.yaml`，外部挂载后改配置无需重建镜像（重启容器生效）。

## GitHub 部署

源码已托管在 `https://github.com/SJJ-dot/MySubConvert`，`.github/workflows/docker-image.yml` 会在打 tag 后自动构建镜像并推送到 GHCR（`ghcr.io/sjj-dot/mysubconvert`）。

需要注意：**GitHub Pages 只能托管静态页面，不能运行 Flask 后端**——本项目需要执行 Python、写缓存文件、维护后台加载线程，所以服务本体必须跑在支持 Docker / Python 的宿主上（自有服务器、Render、Fly.io、VPS 等）。GitHub 在这里承担的是源码托管 + CI/CD 构建镜像的角色。

发布流程：

```bash
git add . && git commit -m "v1.0.0"
git push
git tag v1.0.0 && git push origin v1.0.0
# 服务器：
docker pull ghcr.io/sjj-dot/mysubconvert:latest
docker compose up -d --force-recreate
```

## 测试

```bash
pip install pytest
pytest tests/ -q
```
