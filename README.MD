# MySubConvert

跑在 Clash 客户端里的订阅转换脚本：把机场订阅里的**节点**接进本地定义的端口、DNS、代理组与规则，输出一份完整可用的 Clash 配置。**不需要服务器**，也没有 Python 依赖。

- 节点：全部来自机场订阅（按 `name` 去重，同名保留首个）；
- 其余：端口、`dns`、`hosts`、`proxy-groups`、`rules` 全部来自脚本里的配置文本；
- 机场自己的顶层 key（`proxy-providers`、`rules`、`proxy-groups`、`tun`…）一律丢弃。

## 文件

```text
scripts/clash-subconverter.js    全部内容：配置文本区 + YAML 解析 + 转换逻辑
```

## 用法

1. 把**标准 Clash 配置文本**（端口 / DNS / 代理组 / 规则）粘贴到脚本里 `CONFIG_TEXT` 的两个反引号之间，注释可以一起粘；
2. 整份脚本粘到客户端：

| 客户端 | 粘贴位置 | 脚本入口（源码核对） | 限制 |
| --- | --- | --- | --- |
| Clash Verge Rev | 设置 → 全局扩展脚本（Script），或订阅卡片右键 → 编辑 → 脚本 | `function main(config, profileName)`，boa 引擎 | 5 秒超时、无网络 / 文件 IO，有 `console` |
| FlClash | 订阅详情 → 扩展（Extend）→ 脚本（旧版本为「覆写 → 脚本」） | `function main(config)`，QuickJS 引擎 | 10 秒超时、无网络，有 `console`；返回 `null` 时保留原配置 |

两个客户端执行脚本时都没有网络 IO、也不能读文件，所以配置只能内嵌在脚本里，规则也只能写成本地文本或使用内核内置的 `GEOSITE` / `GEOIP`。

## 配置文本

就是一份普通的 Clash 配置，例如：

```yaml
port: 7890
socks-port: 7891
mode: rule

proxy-groups:
  - name: 🚀 节点选择
    type: select
    proxies:
      - ♻️ 自动选择
      - "*"            # 展开为订阅的全部节点
  - name: ♻️ 自动选择
    type: url-test
    proxies:
      - "*"
    url: http://www.google-analytics.com/generate_204
    interval: 60

rules:
  - GEOSITE,CN,DIRECT
  - MATCH,🐟 漏网之鱼
```

要点：

- 组里的 `"*"` 展开为订阅带来的全部节点，按首次出现位置去重；展开为空时该组兜底 `DIRECT`，避免输出非法配置；
- 必须写成 `- "*"`（带引号），裸写 `- *` 是 YAML 的别名语法，解析会直接失败；
- 不需要写 `proxies` 段；写了也会被订阅节点整体覆盖；
- 想临时去掉某项，直接注释掉对应行。

## 脚本自带的 YAML 解析器

两个客户端都没有 YAML 库，脚本里带了一个够用的子集解析器：

- 支持：缩进嵌套的映射与序列、单双引号、行内注释（`#` 前需为行首或空白）、整数 / 浮点 / 布尔 / null；
- 支持流式集合：`ports: [80, 8080-8880]`、`{key: value}`（sniffer、rule-providers 里常见）；
- 已处理的边界：`127.0.0.1:9090`、`geosite:cn,private`、`http://...` 这类值里的冒号不会被拆错，`108.177.125.188` 不会被转成数字；
- 不支持：多行块标量 `|` `>`、锚点别名 `&` `*`。

## 注意

- 配置文本里不要出现反引号 `` ` `` 或 `${`，否则会截断模板字符串；
- 脚本不做任何「服务控制项」剥离，文本里写什么就输出什么；
- Clash Verge Rev 会接管 `port`、`socks-port`、`mixed-port`、`ipv6`、`external-controller`、`secret`、`tun.*` 等字段：脚本里写了也会被丢弃并弹橙色提示，不想看到提示就注释掉对应行，交给 GUI 设置；
- 端口 / `allow-lan` / TUN / DNS 在客户端里多由 GUI 设置覆盖，脚本里的值以 GUI 未接管的部分为准；
- 节点只按 `name` 去重，不额外过滤机场的「剩余流量 / 到期时间」类伪节点；需要过滤可在 `pickNodes` 里加条件；
- 日志会提示：规则目标不存在（组名拼错）、模板没写 `"*"`（节点未被引用）、订阅未返回节点。

## 验证

用 Node 临时跑过 `main()`，覆盖正常订阅、空订阅、重复节点名、无名节点、模板自带 `proxies`、注入多余顶层键等场景，断言全部通过。
