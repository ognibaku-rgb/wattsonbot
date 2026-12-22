#!/usr/bin/env python3
"""Build the versioned legal pages (Terms, Privacy) from the Markdown drafts.

The drafts live in the private saas-platform repo (docs/legal/<doc>-<version>.<lang>.md) and carry owner notes;
only the rendered HTML is published here. Owner notes (HTML comments and "> ВЛАДЕЛЬЦУ…" blockquotes) are stripped,
and the build refuses to write a page that still has a placeholder like <publication date>.

A published version never changes: a new text gets a new version and new files.

  python3 scripts/build-legal.py --src /home/ruflo/wt/legal-drafts/docs/legal --version 2026-12 --date 2026-12-01

Output: legal/<doc>-<version>.html (EN) and ru/legal/<doc>-<version>.html (RU).
The page chrome (head styles, nav, footer) comes from scripts/legal-template.<lang>.html.
"""
import argparse
import datetime
import html
import pathlib
import re
import sys

import markdown

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = 'https://wattsonbot.org'
DOCS = ('terms', 'privacy')
LANGS = {
    'en': {'dir': 'legal', 'eyebrow': 'Legal',
           'effective': 'Version {v} · Effective from {d}',
           'months': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
                      'October', 'November', 'December'],
           'date': lambda d, m: f'{m[d.month - 1]} {d.day}, {d.year}', 'previous': 'Previous versions'},
    'ru': {'dir': 'ru/legal', 'eyebrow': 'Юридическая информация',
           'effective': 'Версия {v} · Действует с {d}',
           'months': ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября',
                      'октября', 'ноября', 'декабря'],
           'date': lambda d, m: f'{d.day} {m[d.month - 1]} {d.year} г.', 'previous': 'Прежние редакции'},
}
# <meta name="description"> / og:description of the published page, 140-155 characters.
DESCRIPTIONS = {
    ('privacy', 'en'): 'WattsonBot privacy policy: what Telegram and Tesla data the bot collects, why it is needed, how it is stored and protected, and how to have it deleted.',
    ('privacy', 'ru'): 'Политика конфиденциальности WattsonBot: какие данные Telegram и Tesla собирает бот, зачем они нужны, как хранятся и защищаются и как их можно удалить.',
    ('terms', 'en'): 'WattsonBot terms of service: who can use the Tesla monitoring bot, how to connect a car, payments and refunds, limits of notifications and data access.',
    ('terms', 'ru'): 'Условия использования WattsonBot: кто может пользоваться ботом мониторинга Tesla, как подключить машину, оплата, возврат и ограничения уведомлений.',
}
EXTRA_CSS = """
  .doc-body table { width: 100%; border-collapse: collapse; margin: 0 0 20px; font-size: 15px; }
  .doc-body th, .doc-body td { text-align: left; vertical-align: top; padding: 10px 12px; border-bottom: 1px solid var(--line); color: var(--ink-mute); }
  .doc-body th { color: var(--ink); font-weight: 600; }
  .doc-body ul ul { margin: 4px 0 0; }
  .doc-body strong { color: var(--ink); font-weight: 600; }
"""


def clean(md_text):
    text = re.sub(r'<!--.*?-->', '', md_text, flags=re.S)
    # Owner-note blockquotes: a "> ВЛАДЕЛЬЦУ" line and every following "> " / ">" line.
    text = re.sub(r'(?m)^> ВЛАДЕЛЬЦУ.*\n(?:>.*\n?)*', '', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip() + '\n'


def split(md_text):
    title = re.search(r'(?m)^# (.+)$', md_text).group(1).strip()
    body = re.sub(r'(?m)^# .+\n', '', md_text, count=1)
    body = re.sub(r'(?m)^(Version|Версия):.*\n', '', body, count=1)
    return title, body


def render(body):
    # Python-Markdown needs a blank line before a list; the drafts put lists right under their lead-in line.
    body = re.sub(r'(?m)^(?![ \t]*[-*] |[ \t]*\d+\. )(.+)\n(?=[-*] |\d+\. )', r'\1\n\n', body)
    body = re.sub(r'(?m)^  (?=[-*] |\d+\. )', '    ', body)  # nested items: 2-space indent → the 4 Markdown needs
    out = markdown.markdown(body, extensions=['tables', 'sane_lists'])
    out = re.sub(r'(?<![\w.@/"])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)', r'<a href="mailto:\1">\1</a>', out)
    return out.replace('<li>\n<p>', '<li><p>')


def chrome(lang):
    page = (ROOT / 'scripts' / f'legal-template.{lang}.html').read_text(encoding='utf-8')
    head_end = page.index('<div class="doc-body">')
    foot_start = page.index('</main>') if '</main>' in page else page.index('<footer>')
    head, foot = page[:head_end], page[foot_start:]
    head = head.replace('</style>', EXTRA_CSS + '</style>', 1)
    base = '/' if lang == 'en' else '/ru/'
    # Pages live one directory deeper: make relative links and images absolute.
    fix = lambda s: re.sub(r'(href|src)="(?!https?:|mailto:|/|#)([^"]+)"', lambda m: f'{m.group(1)}="{base}{m.group(2)}"', s)
    head, foot = fix(head), fix(foot)
    head = head.replace('src="/ru/logo.jpg"', 'src="/logo.jpg"').replace('src="/ru/../logo.jpg"', 'src="/logo.jpg"')
    foot = re.sub(r'<script>.*?</script>\n?', '', foot, flags=re.S)
    return head, foot


def build(src, version, date, lang, doc):
    path = src / f'{doc}-{version}.{lang}.md'
    md_text = clean(path.read_text(encoding='utf-8'))
    title, body = split(md_text)
    meta = LANGS[lang]
    d = datetime.date.fromisoformat(date)
    effective = meta['effective'].format(v=f'{doc}-{version}', d=meta['date'](d, meta['months']))
    body_html = render(body)
    leftover = re.findall(r'&lt;[^&]{2,40}&gt;|ВЛАДЕЛЬЦУ', body_html)
    if leftover:
        sys.exit(f'{path.name}: placeholder or owner note left: {leftover[:3]}')

    rel = f"{meta['dir']}/{doc}-{version}.html"
    older = sorted(p.name for p in (ROOT / meta['dir']).glob(f'{doc}-*.html') if p.name < f'{doc}-{version}.html')
    if older:
        links = ', '.join(f'<a href="/{meta["dir"]}/{n}">{n[:-5]}</a>' for n in reversed(older))
        body_html += f'\n<p class="previous">{meta["previous"]}: {links}</p>'
    head, foot = chrome(lang)
    url = f'{SITE}/{rel}'
    en_url, ru_url = f"{SITE}/legal/{doc}-{version}.html", f"{SITE}/ru/legal/{doc}-{version}.html"
    head = re.sub(r'<link rel="canonical"[^>]*>', f'<link rel="canonical" href="{url}">', head)
    head = re.sub(r'<link rel="alternate" hreflang="en"[^>]*>', f'<link rel="alternate" hreflang="en" href="{en_url}" />', head)
    head = re.sub(r'<link rel="alternate" hreflang="ru"[^>]*>', f'<link rel="alternate" hreflang="ru" href="{ru_url}" />', head)
    head = re.sub(r'<link rel="alternate" hreflang="x-default"[^>]*>', f'<link rel="alternate" hreflang="x-default" href="{en_url}" />', head)
    head = re.sub(r'<title>.*?</title>', f'<title>{html.escape(title)} ({doc}-{version})</title>', head)
    head = re.sub(r'(<meta name="twitter:(?:title|image:alt)" content=")[^"]*', lambda m: m.group(1) + html.escape(title), head)
    desc = html.escape(DESCRIPTIONS[doc, lang])
    head = re.sub(r'(<meta (?:name="(?:twitter:)?|property="og:)description" content=")[^"]*', lambda m: m.group(1) + desc, head)
    head = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1) + html.escape(title), head)
    head = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda m: m.group(1) + url, head)
    head = re.sub(r'<h1>.*?</h1>', f'<h1>{html.escape(title)}</h1>', head)
    head = re.sub(r'<div class="updated">.*?</div>', f'<div class="updated">{html.escape(effective)}</div>', head)
    head = re.sub(r'<div class="eyebrow">.*?</div>', f'<div class="eyebrow">{meta["eyebrow"]}</div>', head)

    head = re.sub(r'(<a[^>]*id="lang-en"[^>]*href=")[^"]*', lambda m: m.group(1) + en_url.replace(SITE, ''), head)
    head = re.sub(r'(<a[^>]*id="lang-ru"[^>]*href=")[^"]*', lambda m: m.group(1) + ru_url.replace(SITE, ''), head)
    page = (head + '<div class="doc-body">\n\n  <div class="doc-lang">\n' + body_html +
            '\n  </div>\n\n</div>\n\n' + foot)
    out = ROOT / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding='utf-8')
    for name in older:
        retire(out.parent / name)
    update_sitemap(meta['dir'], doc, version, date)
    return rel


def retire(path):
    """Only the version in force is indexed: older ones stay readable but get noindex (their text is untouched)."""
    page = path.read_text(encoding='utf-8')
    path.write_text(page.replace('<meta name="robots" content="index, follow">',
                                 '<meta name="robots" content="noindex, follow">'), encoding='utf-8')


def update_sitemap(directory, doc, version, date):
    """Point the sitemap entry of this document (loc, hreflang, lastmod) at the new version."""
    path = ROOT / 'sitemap.xml'
    xml = path.read_text(encoding='utf-8')
    xml = re.sub(rf'(<loc>{re.escape(SITE)}/{directory}/{doc}-)[^<]*(</loc>\s*<lastmod>)[^<]*',
                 lambda m: f'{m.group(1)}{version}.html{m.group(2)}{date}', xml)
    xml = re.sub(rf'(href="{re.escape(SITE)}/{directory}/{doc}-)[^"]*', lambda m: f'{m.group(1)}{version}.html', xml)
    path.write_text(xml, encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True, type=pathlib.Path)
    ap.add_argument('--version', required=True)
    ap.add_argument('--date', required=True, help='effective date, YYYY-MM-DD')
    ap.add_argument('--docs', nargs='+', choices=DOCS, default=list(DOCS), help='only these documents (a new version of one)')
    a = ap.parse_args()
    for lang in LANGS:
        for doc in a.docs:
            print(build(a.src, a.version, a.date, lang, doc))


if __name__ == '__main__':
    main()
