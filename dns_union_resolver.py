# -*- coding: utf-8 -*-
"""
dns_union_resolver.py -- 海外多视角 DNS 解析聚合脚本(GitHub Actions 运行)

用途:
  在 GitHub Actions 的海外 runner 上, 对目标域名列表做多视角 DNS 解析
  (runner 本地解析器 + 多家 DoH), 输出每个域名的 IP 并集与来源分布。
  只解析不测连通性 -- 连通性必须回到用户本地网络测试才有意义。

本地用法(也可直接在任意海外机器运行):
  python3 dns_union_resolver.py dl-z01a-0027.mypikpak.com dl-z01a-0053.mypikpak.com

Actions 用法:
  由 dns-union.yml 调用, 域名清单改 workflow 中的 DOMAINS 环境变量,
  结果写入 dns_union_result.txt / dns_union_result.json 并自动提交回仓库。

纯标准库, Python 3.8+。
"""
import datetime
import json
import os
import socket
import sys
import urllib.request
import urllib.parse

DOH_URLS = [
    ('https://dns.google/resolve?name={n}&type=A',           'GoogleDoH'),
    ('https://cloudflare-dns.com/dns-query?name={n}&type=A', 'CloudflareDoH'),
    ('https://dns.quad9.net:5053/dns-query?name={n}&type=A', 'Quad9DoH'),
    ('https://doh.dns.sb/dns-query?name={n}&type=A',         'DNSsbDoH'),
    ('https://dns.adguard-dns.com/resolve?name={n}&type=A',  'AdGuardDoH'),
    ('https://dns.alidns.com/resolve?name={n}&type=A',       'AliDoH'),
]

TIMEOUT = 10


def resolve_local(domain):
    """runner 本地解析器 = runner 所在网络的视角"""
    try:
        infos = socket.getaddrinfo(domain, None, socket.AF_INET)
        return sorted(set(i[4][0] for i in infos))
    except Exception:
        return []


def resolve_doh(url_tpl, domain):
    try:
        url = url_tpl.format(n=domain)
        req = urllib.request.Request(url, headers={'accept': 'application/dns-json'})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            j = json.loads(resp.read().decode('utf-8', 'replace'))
        return [a['data'] for a in j.get('Answer', [])
                if a.get('type') == 1 and a.get('data')]
    except Exception:
        return []


def main():
    domains = [a for a in sys.argv[1:] if not a.startswith('-')]
    if not domains:
        env = os.environ.get('DOMAINS', '').strip()
        domains = [d for d in env.replace(',', ' ').split() if d]
    if not domains:
        print('未提供域名。用法: python3 dns_union_resolver.py <域名...>')
        print('或设置环境变量 DOMAINS="域名1 域名2"')
        sys.exit(2)

    lines = []
    result = {}
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    try:
        runner_ip = urllib.request.urlopen(
            'https://ifconfig.me/ip', timeout=TIMEOUT).read().decode().strip()
    except Exception:
        runner_ip = 'unknown'

    lines.append('=' * 64)
    lines.append('DNS 多视角解析聚合 (GitHub Actions 海外出口)')
    lines.append('时间: %s | runner 出口: %s' % (now, runner_ip))
    lines.append('=' * 64)

    for domain in domains:
        union = {}
        for ip in resolve_local(domain):
            union.setdefault(ip, []).append('runner本地')
        for tpl, tag in DOH_URLS:
            for ip in resolve_doh(tpl, domain):
                union.setdefault(ip, []).append(tag)
        result[domain] = {'ips': sorted(union.keys()),
                          'sources': {ip: srcs for ip, srcs in union.items()}}
        lines.append('域名: %s' % domain)
        if not union:
            lines.append('  ! 所有视角均未解析出 A 记录')
        else:
            lines.append('  IP 并集: %d 个' % len(union))
            for ip in sorted(union.keys()):
                lines.append('    %-16s <- %s' % (ip, ', '.join(union[ip])))
        lines.append('')

    text = '\n'.join(lines)
    print(text)

    with open('dns_union_result.txt', 'w', encoding='utf-8') as f:
        f.write(text + '\n')
    with open('dns_union_result.json', 'w', encoding='utf-8') as f:
        json.dump({'time': now, 'result': result}, f,
                  ensure_ascii=False, indent=2)
    print('[已生成] dns_union_result.txt / dns_union_result.json')


if __name__ == '__main__':
    main()
