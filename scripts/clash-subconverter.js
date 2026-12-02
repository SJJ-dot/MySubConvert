/* ---------------------------------------------------------------------------
 * ↓↓↓ 配置文本区：标准 Clash 配置，粘在下面两个反引号之间 ↓↓↓
 * ------------------------------------------------------------------------- */
var CONFIG_TEXT = `
# --------------------- 端口 / 运行 ---------------------
# 注意：Clash Verge Rev 会接管 port / socks-port / ipv6 / external-controller
#（还有 mixed-port、secret、tun.*），这几项写了也会被丢弃并弹出提示；
# 不想看到提示就把对应行注释掉，交给客户端 GUI 设置。FlClash 则使用这里的值。
port: 7890                    # HTTP 代理端口
socks-port: 7891              # SOCKS5 代理端口
# 机场另有 redir-port: 7892（Linux iptables 透明转发）与 mixed-port: 7893（HTTP+SOCKS 混合端口），
# 本机用不到故未启用；若客户端只支持混合端口，改用 mixed-port 并注释掉上面两行。
ipv6: false                   # 是否解析并允许 AAAA 记录（机场值 false）
udp: true                     # 允许 UDP 转发（QUIC / 游戏 / TUN 需要；机场未声明，本地保留）
allow-lan: true               # 是否允许局域网访问（机场值 false；路由器 / 共享场景需要 true）
bind-address: '*'             # 监听地址，配合 allow-lan（* = 所有网卡）
mode: rule                    # 运行模式：rule(规则) / global(全局) / direct(直连)
log-level: info               # 日志级别：silent / error / warning / info / debug
unified-delay: true           # 用「统一延迟」口径显示节点延迟
keep-alive-interval: 360      # TCP keep-alive 间隔（秒）
global-client-fingerprint: chrome   # 全局 TLS 指纹（伪装成 Chrome）
external-controller: 127.0.0.1:9090   # 控制端口（dashboard 用）；机场为 0.0.0.0:9090，本地收紧到仅本机

# --------------------- DNS（抄自机场） ---------------------
dns:
  enable: true
  listen: 127.0.0.1:5334      # DNS 监听端口（TUN / 其他设备指向本机时用）
  default-nameserver:         # 仅用于解析下方 nameserver 里的 DoH 域名，必须填 IP
    - 180.184.1.1
    - 119.29.29.29
    - 223.5.5.5
  enhanced-mode: fake-ip      # fake-ip：先返回假地址，拿到域名后再分流
  fake-ip-range: 198.18.0.1/16   # mihomo 默认段（魔戒用的是 28.0.0.1/8，需要时替换）
  use-hosts: true             # 启用本文件下方的 hosts 段
  use-system-hosts: true      # 同时读取系统 hosts
  # fake-ip-filter：以下域名不做 fake-ip 转换，直接返回真实解析结果。
  # 漏掉它们容易出现「NTP 对不上时间 / 音乐 App 打不开 / STUN 拿不到真实 IP / 局域网设备访问不了」。
  fake-ip-filter:
    # —— 局域网与保留域名
    - '*.lan'
    - '*.localdomain'
    - '*.example'
    - '*.invalid'
    - '*.localhost'
    - '*.test'
    - '*.local'
    - '*.home.arpa'
    # —— 时间同步（NTP 客户端必须拿到真实 IP）
    - time.*.com
    - time.*.gov
    - time.*.edu.cn
    - time.*.apple.com
    - time1.*.com
    - time2.*.com
    - time3.*.com
    - time4.*.com
    - time5.*.com
    - time6.*.com
    - time7.*.com
    - ntp.*.com
    - ntp1.*.com
    - ntp2.*.com
    - ntp3.*.com
    - ntp4.*.com
    - ntp5.*.com
    - ntp6.*.com
    - ntp7.*.com
    - '*.time.edu.cn'
    - '*.ntp.org.cn'
    - +.pool.ntp.org
    - time1.cloud.tencent.com
    # —— 音乐 / 视频平台（走 fake-ip 会无法播放或登录）
    - music.163.com
    - '*.music.163.com'
    - '*.126.net'
    - musicapi.taihe.com
    - music.taihe.com
    - songsearch.kugou.com
    - trackercdn.kugou.com
    - '*.kuwo.cn'
    - api-jooxtt.sanook.com
    - api.joox.com
    - joox.com
    - y.qq.com
    - '*.y.qq.com'
    - streamoc.music.tc.qq.com
    - mobileoc.music.tc.qq.com
    - isure.stream.qqmusic.qq.com
    - dl.stream.qqmusic.qq.com
    - aqqmusic.tc.qq.com
    - amobile.music.tc.qq.com
    - '*.xiami.com'
    - '*.music.migu.cn'
    - music.migu.cn
    # —— 系统连通性检测 / 系统更新
    - +.msftconnecttest.com
    - +.msftncsi.com
    - msftconnecttest.com
    - msftncsi.com
    - localhost.ptlogin2.qq.com
    - localhost.sec.qq.com
    - mesu.apple.com
    - swscan.apple.com
    - swquery.apple.com
    - swdownload.apple.com
    - swcdn.apple.com
    - swdist.apple.com
    - lens.l.google.com
    # —— 游戏平台 / STUN（P2P 打洞需要真实 IP）
    - +.srv.nintendo.net
    - +.stun.playstation.net
    - xbox.*.microsoft.com
    - xnotify.xboxlive.com
    - +.ipv6.microsoft.com
    - +.battlenet.com.cn
    - +.wotgame.cn
    - +.wggames.cn
    - +.wowsgame.cn
    - +.wargaming.net
    - proxy.golang.org
    - stun.*.*
    - stun.*.*.*
    - +.stun.*.*
    - +.stun.*.*.*
    - +.stun.*.*.*.*
    - stun.l.google.com
    - '*.square-enix.com'
    - '*.finalfantasyxiv.com'
    - '*.ffxiv.com'
    - '*.ff14.sdo.com'
    - ff.dorado.sdo.com
    - '*.mcdn.bilivideo.cn'
    - +.media.dssott.com
    - +.pvp.net
    # —— 路由器 / 网关管理页
    - heartbeat.belkin.com
    - '*.linksys.com'
    - '*.linksyssmartwifi.com'
    - '*.router.asus.com'
  nameserver-policy:          # 按域名指定 DNS：国内 / 私有域名走国内解析
    geosite:cn,private:
      - 119.29.29.29
      - 223.5.5.5
      - system
  nameserver:                 # 其余域名走加密 DNS（DoH）；国内域名已由上方 nameserver-policy 走国内 DNS
    - https://223.6.6.6/dns-query
    - https://doh.pub/dns-query
    # 不再放明文国内 DNS（119.29.29.29 / 223.5.5.5）作兜底，避免 DoH 不可达时回落到被污染结果；
    # DoH 域名本身由 default-nameserver 解析，因此此处只保留 DoH 即可。
  proxy-server-nameserver:    # 专门解析代理节点服务器地址；不能走代理，否则死循环
    - https://223.5.5.5/dns-query
    - https://doh.pub/dns-query
  # 说明：魔戒配置里另有 fallback / fallback-filter，但它给的 fallback 与 nameserver 是同一批国内
  # DNS，起不到「国外 DNS 交叉验证防污染」的作用；mihomo 现已推荐用 proxy-server-nameserver +
  # nameserver-policy 替代，故本模板不启用。另：魔戒的 dns.ipv6: true 与本文件顶层 ipv6: false
  # 冲突，两者需保持一致，此处跟随顶层保持不返回 AAAA。
experimental:
  ignore-resolve-fail: true   # DNS 解析失败时忽略，避免因解析失败直接断连（本地补充）
hosts:                        # 强制指定解析结果（不改变 DNS 行为，仅本机生效；本地补充）
  'mtalk.google.com': 108.177.125.188
  'services.googleapis.cn': 74.125.203.94

# --------------------- 流量嗅探（本地补充） ---------------------
# 通过 TLS/HTTP 嗅探还原真实 SNI/Host，提升对 Quic、部分 App 的域名路由命中率。
sniffer:
  enable: true
  sniff:                     # 按协议 + 端口嗅探（mihomo 现行写法；旧版 sniffing 已废弃）
    HTTP:
      ports: [80, 8080-8880]
    TLS:
      ports: [443, 8443]
    QUIC:
      ports: [443, 8443]
  skip-domain:               # 跳过这些域名的嗅探
    - '+.lan'
    - '+.local'
    - '+.localdomain'
  skip-src-address:          # 跳过嗅探的来源 IP 段（CIDR 列表）
    - 192.168.0.0/16
    - 10.0.0.0/8
    - 172.16.0.0/12
    - 127.0.0.0/8
  skip-dst-address:          # 跳过嗅探的目标 IP 段（CIDR 列表）
    - 192.168.0.0/16
    - 10.0.0.0/8
    - 172.16.0.0/12
    - 127.0.0.0/8

# 机场配置里另有 clash-for-android（Android 客户端专用）、cfw-bypass（Clash for Windows 专用）、
# ntp（NTP 时间同步）三段，属特定客户端 / 特定平台，本机用不到，故未抄录。

# 代理组配置
proxy-groups:
  - name: 🚀 节点选择   # 手动挑选：机场节点 + 自动选择
    type: select
    proxies:
      - ♻️ 自动选择
      - "*"
  - name: ♻️ 自动选择   # 自动选延迟最低的机场节点
    type: url-test
    proxies:
      - "*"
    url: http://www.google-analytics.com/generate_204   # 探测地址（同机场）
    interval: 300   # 探测间隔（秒）
    tolerance: 50   # 延迟差在此范围内不切换，避免抖动
  - name: 🎯 全球直连
    type: select
    proxies:
      - DIRECT
      - 🚀 节点选择
      - ♻️ 自动选择
  - name: 🐟 漏网之鱼   # 兜底：未命中任何规则的流量
    type: select
    proxies:
      - 🚀 节点选择
      - ♻️ 自动选择
      - DIRECT
  # 需要更多分流组时，按上面的写法在本地补充即可。
  # 魔戒用的组名可作参考：ChatGPT / Gemini / Netflix / Telegram / TikTok / Twitter /
  # WhatsApp / 哔哩哔哩 / 抖音 / 磁力下载 / 微软服务 / 苹果服务 / 谷歌服务 / Steam / Copilot。
  # 例（取消注释即生效，注意同时补一条指向该组的规则）：
  # - name: Netflix
  #   type: select
  #   proxies:
  #     - 🚀 节点选择
  #     - ♻️ 自动选择
  #     - 🎯 全球直连

# --------------------- 规则（全部本地定义，机场的规则一律丢弃） ---------------------
# 规则自上而下匹配，首条命中生效；最后必须有一条 MATCH 兜底。
rules:
  - DOMAIN-SUFFIX,argotunnel.com,🚀 节点选择
  - DOMAIN-SUFFIX,cloudflared.com,🚀 节点选择
  - DOMAIN,region1.v2.argotunnel.com,🚀 节点选择
  - DOMAIN,region2.v2.argotunnel.com,🚀 节点选择
  - IP-CIDR,198.41.128.0/17,🚀 节点选择,no-resolve
  - IP-CIDR,162.158.0.0/15,🚀 节点选择,no-resolve
  - IP-CIDR,104.16.0.0/13,🚀 节点选择,no-resolve
  - IP-CIDR,104.24.0.0/14,🚀 节点选择,no-resolve
  - DOMAIN-SUFFIX,google.com,🚀 节点选择
  - DOMAIN-SUFFIX,docker.com,🚀 节点选择
  - DOMAIN-SUFFIX,t.me,🚀 节点选择
  - DOMAIN-SUFFIX,telegram.org,🚀 节点选择
  - DOMAIN-SUFFIX,jellyfin.org,🚀 节点选择
  - DOMAIN-SUFFIX,shields.io,🚀 节点选择
  - DOMAIN-SUFFIX,hcaptcha.com,🚀 节点选择
  - DOMAIN-SUFFIX,bintray.com,🚀 节点选择
  - DOMAIN-SUFFIX,dji.net,🚀 节点选择
  - DOMAIN-SUFFIX,zendesk.com,🚀 节点选择
  - DOMAIN-SUFFIX,sis001.com,🚀 节点选择
  - DOMAIN-SUFFIX,livednow.com,🚀 节点选择
  - DOMAIN-SUFFIX,orz-7.com,🚀 节点选择
  - DOMAIN-SUFFIX,wx.sb,🚀 节点选择
  - DOMAIN-SUFFIX,4gtv.tv,🚀 节点选择
  - DOMAIN-SUFFIX,hinet.net,🚀 节点选择
  - DOMAIN-SUFFIX,ofiii.com,🚀 节点选择
  - DOMAIN-SUFFIX,googlevideo.com,🚀 节点选择
  - DOMAIN-SUFFIX,youtube.com,🚀 节点选择
  - DOMAIN-SUFFIX,mytvsuper.com,🚀 节点选择
  - DOMAIN-SUFFIX,thetvapp.to,🚀 节点选择
  - DOMAIN-SUFFIX,mingzw.net,🚀 节点选择
  - DOMAIN-SUFFIX,ttkan.co,🚀 节点选择
  - DOMAIN-SUFFIX,googleapis.com,🚀 节点选择
  - DOMAIN-SUFFIX,jetbrains.com,🚀 节点选择
  - DOMAIN-SUFFIX,openai.com,🚀 节点选择
  - DOMAIN-SUFFIX,chatgpt.com,🚀 节点选择
  - DOMAIN-SUFFIX,jumeng.click,🚀 节点选择
  - DOMAIN-SUFFIX,jumengwu.com,🚀 节点选择
  - DOMAIN-SUFFIX,69shuba.com,🚀 节点选择
  - DOMAIN-SUFFIX,pythonhosted.org,🚀 节点选择
  - DOMAIN-SUFFIX,platformio.org,🚀 节点选择
  - DOMAIN-SUFFIX,cloudflare.com,🚀 节点选择
  - DOMAIN-SUFFIX,cloudflareinsights.com,🚀 节点选择
  - DOMAIN-SUFFIX,piaotia.com,🚀 节点选择
  - DOMAIN-SUFFIX,missav.ai,🚀 节点选择
  - DOMAIN-SUFFIX,bvquge.com,🚀 节点选择
  - DOMAIN-SUFFIX,themoviedb.org,🚀 节点选择
  - DOMAIN-SUFFIX,tmdb.org,🚀 节点选择
  - DOMAIN-SUFFIX,px4.io,🚀 节点选择
  - DOMAIN-SUFFIX,pubnub.com,🚀 节点选择
  - DOMAIN-SUFFIX,tiqcdn.com,🚀 节点选择
  - DOMAIN-SUFFIX,pndsn.com,🚀 节点选择
  - DOMAIN-SUFFIX,requirejs.org,🚀 节点选择
  - DOMAIN-SUFFIX,launchdarkly.com,🚀 节点选择
  - DOMAIN-SUFFIX,autodesk360.com,🚀 节点选择
  - DOMAIN-SUFFIX,autodesk.com,🚀 节点选择
  - DOMAIN-SUFFIX,unpkg.com,🚀 节点选择
  - DOMAIN-SUFFIX,autodesk.net,🚀 节点选择
  - DOMAIN-SUFFIX,library.io,🚀 节点选择
  - DOMAIN-SUFFIX,keil.com,🚀 节点选择
  - DOMAIN-SUFFIX,timeweb.cloud,🚀 节点选择
  - DOMAIN-SUFFIX,opensubtitles.com,🚀 节点选择
  - DOMAIN-SUFFIX,dnsany.com,🎯 全球直连
  - DOMAIN-SUFFIX,cmvideo.cn,🎯 全球直连
  - DOMAIN-SUFFIX,chinamobile.com,🎯 全球直连
  - DOMAIN-SUFFIX,mobaibox.com,🎯 全球直连
  - DOMAIN-SUFFIX,gitv.tv,🎯 全球直连
  - DOMAIN-SUFFIX,cctv.cn,🎯 全球直连
  - DOMAIN-SUFFIX,yangshipin.cn,🎯 全球直连
  - DOMAIN-SUFFIX,gcable.cn,🎯 全球直连
  - DOMAIN-SUFFIX,bing.com,🎯 全球直连
  - DOMAIN-SUFFIX,mayiwsk.com,🎯 全球直连
  - DOMAIN-SUFFIX,soduzw.com,🎯 全球直连
  - DOMAIN-SUFFIX,githubcopilot.com,🚀 节点选择
  - DOMAIN-SUFFIX,github.com,🚀 节点选择
  - DOMAIN-SUFFIX,githubassets.com,🚀 节点选择
  - DOMAIN-SUFFIX,githubusercontent.com,🚀 节点选择
  - DOMAIN-SUFFIX,xn--ngstr-lra8j.com,🚀 节点选择
  - DOMAIN-SUFFIX,services.googleapis.cn,🚀 节点选择
  - GEOSITE,CN,DIRECT
  - GEOIP,CN,DIRECT
  - GEOIP,HK,DIRECT
  - GEOIP,LAN,DIRECT
  - MATCH,🐟 漏网之鱼
`;
/* ----------------------------- 配置文本区结束 ----------------------------- */

/* Clash 内置策略：规则指向它们时不算悬空 */
var BUILTIN_POLICIES = ['DIRECT', 'REJECT', 'REJECT-DROP', 'PASS', 'COMPATIBLE', 'GLOBAL'];

/* ---------------------------------------------------------------------------
 * 极简 YAML 解析器（只覆盖 Clash 配置用得到的那部分语法）
 * ------------------------------------------------------------------------- */
var parseYaml = (function () {
  var lines = [];
  var idx = 0;

  /** 去掉注释：只在引号外、且 # 位于行首或空白之后时才当注释（YAML 规范）。 */
  function stripComment(line) {
    var quote = null;
    for (var i = 0; i < line.length; i++) {
      var ch = line.charAt(i);
      if (quote === "'") {
        if (ch === "'") {
          if (line.charAt(i + 1) === "'") { i++; } else { quote = null; }
        }
        continue;
      }
      if (quote === '"') {
        if (ch === '\\') { i++; continue; }
        if (ch === '"') { quote = null; }
        continue;
      }
      if (ch === "'" || ch === '"') { quote = ch; continue; }
      if (ch === '#' && (i === 0 || line.charAt(i - 1) === ' ' || line.charAt(i - 1) === '\t')) {
        return line.slice(0, i);
      }
    }
    return line;
  }

  /** 预处理：去注释、去空行、记录缩进。 */
  function toLines(text) {
    var raw = String(text).split(/\r?\n/);
    var out = [];
    for (var i = 0; i < raw.length; i++) {
      var line = stripComment(raw[i]).replace(/\s+$/, '');
      if (!line.replace(/^\s+/, '')) { continue; }
      var indent = 0;
      while (indent < line.length && line.charAt(indent) === ' ') { indent++; }
      out.push({ indent: indent, text: line.slice(indent) });
    }
    return out;
  }

  function isSeqItem(text) {
    return text === '-' || text.slice(0, 2) === '- ';
  }

  function unquote(text) {
    if (text.length < 2) { return text; }
    var head = text.charAt(0);
    var tail = text.charAt(text.length - 1);
    if (head === "'" && tail === "'") {
      return text.slice(1, -1).replace(/''/g, "'");
    }
    if (head === '"' && tail === '"') {
      return text.slice(1, -1)
        .replace(/\\"/g, '"')
        .replace(/\\n/g, '\n')
        .replace(/\\t/g, '\t')
        .replace(/\\\\/g, '\\');
    }
    return text;
  }

  function scalar(text) {
    if (text === '' || text === '~' || text === 'null' || text === 'Null' || text === 'NULL') {
      return null;
    }
    if (text === 'true' || text === 'True' || text === 'TRUE') { return true; }
    if (text === 'false' || text === 'False' || text === 'FALSE') { return false; }
    if (text.charAt(0) === '"' || text.charAt(0) === "'") { return unquote(text); }
    // 只有整数和「单个小数点」的浮点才转数字：108.177.125.188 这类 IP 必须留字符串
    if (/^-?\d+$/.test(text)) { return parseInt(text, 10); }
    if (/^-?\d+\.\d+$/.test(text)) { return parseFloat(text); }
    return text;
  }

  /**
   * 流式集合：[a, b] / {k: v}。
   * sniffer.sniff.HTTP.ports: [80, 8080-8880] 这类写法必须解析成数组，
   * 否则整段会变成一个字符串，内核报 "cannot unmarshal !!str ... into []string"。
   */
  function parseFlow(text) {
    var i = 0;

    function skipSpace() {
      while (i < text.length && /\s/.test(text.charAt(i))) { i++; }
    }

    function bareUntil(stops) {
      var start = i;
      while (i < text.length && stops.indexOf(text.charAt(i)) === -1) { i++; }
      return text.slice(start, i).trim();
    }

    function quoted() {
      var quote = text.charAt(i);
      var out = '';
      i++;
      while (i < text.length) {
        var ch = text.charAt(i);
        if (quote === "'") {
          if (ch === "'") {
            if (text.charAt(i + 1) === "'") { out += "'"; i += 2; continue; }
            i++;
            return out;
          }
          out += ch;
          i++;
          continue;
        }
        if (ch === '\\') {
          var next = text.charAt(i + 1);
          if (next === 'n') { out += '\n'; }
          else if (next === 't') { out += '\t'; }
          else { out += next; }
          i += 2;
          continue;
        }
        if (ch === '"') { i++; return out; }
        out += ch;
        i++;
      }
      return out;
    }

    function value() {
      skipSpace();
      var ch = text.charAt(i);
      if (ch === '[') { i++; return sequence(); }
      if (ch === '{') { i++; return mapping(); }
      if (ch === '"' || ch === "'") { return quoted(); }
      return scalar(bareUntil(',]}'));
    }

    function sequence() {
      var arr = [];
      skipSpace();
      if (text.charAt(i) === ']') { i++; return arr; }
      while (i < text.length) {
        arr.push(value());
        skipSpace();
        if (text.charAt(i) === ',') { i++; continue; }
        if (text.charAt(i) === ']') { i++; }
        break;
      }
      return arr;
    }

    function mapping() {
      var obj = {};
      skipSpace();
      if (text.charAt(i) === '}') { i++; return obj; }
      while (i < text.length) {
        skipSpace();
        var key = (text.charAt(i) === '"' || text.charAt(i) === "'")
          ? quoted()
          : bareUntil(':,}');
        skipSpace();
        if (text.charAt(i) === ':') {
          i++;
          obj[key] = value();
        } else {
          obj[key] = null;
        }
        skipSpace();
        if (text.charAt(i) === ',') { i++; continue; }
        if (text.charAt(i) === '}') { i++; }
        break;
      }
      return obj;
    }

    return value();
  }

  /** 值入口：流式集合交给 parseFlow，其余按标量处理。 */
  function parseValue(text) {
    var v = String(text).trim();
    var head = v.charAt(0);
    var tail = v.charAt(v.length - 1);
    if ((head === '[' && tail === ']') || (head === '{' && tail === '}')) {
      return parseFlow(v);
    }
    return scalar(v);
  }

  /**
   * 拆出 `key: value`。只认「冒号 + 空格」或「行尾冒号」作分隔符，
   * 这样 127.0.0.1:9090、geosite:cn,private、http://... 都不会被拆错。
   */
  function splitKey(text) {
    var i;
    var head = text.charAt(0);
    if (head === "'" || head === '"') {
      i = 1;
      while (i < text.length) {
        var ch = text.charAt(i);
        if (head === "'" && ch === "'") {
          if (text.charAt(i + 1) === "'") { i += 2; continue; }
          break;
        }
        if (head === '"' && ch === '\\') { i += 2; continue; }
        if (head === '"' && ch === '"') { break; }
        i++;
      }
      if (i >= text.length) { return null; }
      var after = text.slice(i + 1);
      if (after.charAt(0) !== ':') { return null; }
      if (after.length > 1 && after.charAt(1) !== ' ') { return null; }
      return { key: unquote(text.slice(0, i + 1)), value: after.slice(1).trim() };
    }
    for (i = 0; i < text.length; i++) {
      if (text.charAt(i) !== ':') { continue; }
      if (i === text.length - 1 || text.charAt(i + 1) === ' ') {
        return { key: text.slice(0, i).trim(), value: text.slice(i + 1).trim() };
      }
    }
    return null;
  }

  function parseMapping(indent) {
    var obj = {};
    while (idx < lines.length) {
      var line = lines[idx];
      if (line.indent < indent) { break; }
      if (line.indent > indent) { idx++; continue; }   // 异常缩进：跳过，避免死循环
      if (isSeqItem(line.text)) { break; }
      var kv = splitKey(line.text);
      if (!kv) { idx++; continue; }
      idx++;
      if (kv.value === '') {
        obj[kv.key] = (idx < lines.length && lines[idx].indent > indent)
          ? parseNode(lines[idx].indent)
          : null;
      } else {
        obj[kv.key] = parseValue(kv.value);
      }
    }
    return obj;
  }

  function parseSequence(indent) {
    var arr = [];
    while (idx < lines.length) {
      var line = lines[idx];
      if (line.indent !== indent || !isSeqItem(line.text)) { break; }
      var rest = line.text === '-' ? '' : line.text.slice(2);
      if (rest === '') {
        idx++;
        arr.push((idx < lines.length && lines[idx].indent > indent)
          ? parseNode(lines[idx].indent)
          : null);
        continue;
      }
      // 以 [ 或 { 开头的是流式集合，不能按 key: value 拆
      var kv = (rest.charAt(0) === '[' || rest.charAt(0) === '{') ? null : splitKey(rest);
      if (kv) {
        // "- name: x" 改写成普通映射的首行（缩进 +2），后续同级行由 parseMapping 接管
        line.indent = indent + 2;
        line.text = rest;
        arr.push(parseMapping(indent + 2));
      } else {
        idx++;
        arr.push(parseValue(rest));
      }
    }
    return arr;
  }

  function parseNode(indent) {
    return isSeqItem(lines[idx].text) ? parseSequence(indent) : parseMapping(indent);
  }

  return function (text) {
    lines = toLines(text);
    idx = 0;
    return lines.length > 0 ? parseNode(lines[0].indent) : {};
  };
})();

/* ---------------------------------------------------------------------------
 * 合并：模板只取本地配置，订阅只贡献节点
 * ------------------------------------------------------------------------- */

function isPlaceholder(item) {
  return typeof item === 'string' && item.trim() === '*';
}

/** 订阅节点：按 name 去重（同名保留首个），丢弃无 name 的畸形项。 */
function pickNodes(config) {
  var src = config ? config.proxies : null;
  var nodes = [];
  var seen = {};
  if (!Array.isArray(src)) { return nodes; }
  for (var i = 0; i < src.length; i++) {
    var p = src[i];
    if (!p || typeof p !== 'object' || typeof p.name !== 'string' || !p.name) { continue; }
    if (Object.prototype.hasOwnProperty.call(seen, p.name)) { continue; }
    seen[p.name] = true;
    nodes.push(p);
  }
  return nodes;
}

/** 组内 "*" 展开为全部节点，按首次出现位置去重。 */
function expandMembers(members, nodeNames) {
  var out = [];
  for (var i = 0; i < members.length; i++) {
    var list = isPlaceholder(members[i]) ? nodeNames : [members[i]];
    for (var j = 0; j < list.length; j++) {
      if (out.indexOf(list[j]) === -1) { out.push(list[j]); }
    }
  }
  return out;
}

/** 代理组只取模板；展开为空时兜底 DIRECT（Clash 要求组至少一个成员）。 */
function buildGroups(groups, nodeNames) {
  var out = [];
  if (!Array.isArray(groups)) { return out; }
  for (var i = 0; i < groups.length; i++) {
    var src = groups[i];
    if (!src || typeof src !== 'object') { continue; }
    var group = {};
    for (var key in src) {
      if (!Object.prototype.hasOwnProperty.call(src, key)) { continue; }
      if (key === 'proxies') {
        group.proxies = expandMembers(Array.isArray(src.proxies) ? src.proxies : [], nodeNames);
      } else {
        group[key] = src[key];
      }
    }
    if (!group.proxies || group.proxies.length === 0) { group.proxies = ['DIRECT']; }
    out.push(group);
  }
  return out;
}

function usesPlaceholder(template) {
  var groups = template['proxy-groups'];
  if (!Array.isArray(groups)) { return false; }
  for (var i = 0; i < groups.length; i++) {
    var members = groups[i] ? groups[i].proxies : null;
    if (!Array.isArray(members)) { continue; }
    for (var j = 0; j < members.length; j++) {
      if (isPlaceholder(members[j])) { return true; }
    }
  }
  return false;
}

/** 找出目标不存在的规则（如仍指向机场组名 / 拼错的组名）。 */
function findDanglingRules(rules, groupNames, nodeNames) {
  var known = {};
  var i;
  for (i = 0; i < groupNames.length; i++) { known[groupNames[i]] = true; }
  for (i = 0; i < nodeNames.length; i++) { known[nodeNames[i]] = true; }
  for (i = 0; i < BUILTIN_POLICIES.length; i++) { known[BUILTIN_POLICIES[i]] = true; }

  var bad = [];
  for (i = 0; i < rules.length; i++) {
    var rule = rules[i];
    if (typeof rule !== 'string' || !rule.trim()) { continue; }
    var parts = rule.split(',');
    var target = (parts.length >= 3 ? parts[2] : parts[parts.length - 1]).trim();
    if (!known[target]) { bad.push(rule); }
  }
  return bad;
}

function namesOf(items) {
  var out = [];
  for (var i = 0; i < items.length; i++) {
    if (items[i] && typeof items[i].name === 'string') { out.push(items[i].name); }
  }
  return out;
}

/**
 * 输出 = 模板顶层键（按粘贴顺序）+ 订阅节点。
 * 模板里如果有旧 proxies 段会被整体替换；没有则追加在末尾，与服务端一致。
 */
function mergeConfigs(template, remote) {
  var nodes = pickNodes(remote);
  var names = namesOf(nodes);
  var out = {};
  var hasProxies = false;

  for (var key in template) {
    if (!Object.prototype.hasOwnProperty.call(template, key)) { continue; }
    if (key === 'proxy-groups') {
      out[key] = buildGroups(template[key], names);
    } else if (key === 'proxies') {
      out[key] = nodes;
      hasProxies = true;
    } else {
      out[key] = template[key];
    }
  }
  if (!hasProxies) { out.proxies = nodes; }
  return out;
}

/* ------------------------------------------------------------------ 入口 */

/**
 * @param {object} config 订阅解析后的完整配置（只取其中 proxies）
 * @param {string} [profileName] Clash Verge Rev 传入的配置文件名，FlClash 不传
 * @returns {object} 模板 + 订阅节点组成的最终配置
 */
function main(config, profileName) {
  var template = parseYaml(CONFIG_TEXT);
  if (!template || Object.keys(template).length === 0) {
    console.log('[mysubconvert] 配置文本区为空或解析失败，保持订阅原配置不变');
    return config;
  }

  var merged = mergeConfigs(template, config);
  var groups = merged['proxy-groups'] || [];
  var rules = Array.isArray(merged.rules) ? merged.rules : [];
  var nodeNames = namesOf(merged.proxies || []);
  var groupNames = namesOf(groups);
  var dangling = findDanglingRules(rules, groupNames, nodeNames);

  var msg = '[mysubconvert] ' + (profileName ? profileName + '：' : '') +
    '节点 ' + nodeNames.length + ' 个 / 代理组 ' + groups.length +
    ' 个 / 规则 ' + rules.length + ' 条';
  if (nodeNames.length === 0) {
    msg += '\n订阅未返回节点：只有 "*" 的组已兜底 DIRECT';
  }
  if (nodeNames.length > 0 && !usesPlaceholder(template)) {
    msg += '\n模板里的代理组没有写 "*"，订阅节点不会被任何组引用';
  }
  if (dangling.length > 0) {
    msg += '\n规则目标不存在（检查组名拼写）：' + dangling.slice(0, 3).join(' | ');
  }
  console.log(msg);

  return merged;
}
