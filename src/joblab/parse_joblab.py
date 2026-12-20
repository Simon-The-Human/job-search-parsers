#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Парсер страниц joblab.ru (городские списки подработок/вакансий).

Сеть из bash недоступна, поэтому скрипт работает ОФЛАЙН по сохранённым файлам:
открой страницу в браузере и сохрани как HTML (Ctrl+S), либо скопируй видимый
текст / markdown-ссылки в .txt/.md — все три формата понимает.

Запуск:
    python3 scripts/parse_joblab.py page1.html page2.md ... [-o out.csv] [--md out.md] [--all]

По умолчанию оставляет только ТЕХНИЧЕСКИЕ позиции (whitelist); мусор/медицина/
продажи/промо/уборка/такси отбрасываются (blacklist). --all = всё с классификацией.
Дедупликация по id вакансии между страницами. Только stdlib.
"""
import argparse
import csv
import re
from html.parser import HTMLParser

TECH = re.compile(
    r'инженер|техник|электрон|пайк|пайка|кипиа|кип|нала[дд]чик|электрик|электромонтаж|'
    r'слесар|механик|сварщик|токарь|фрезеров|станк|чпу|оператор (станка|линии|погрузчика|ричтрака|оборудования|производственной)|'
    r'ричтрак|погрузчик|сборщик (изделий|приборов|рэа|оборудования|радио)|монт[аи]жник (рэа|электрон|оборудования|приборов|видеонаблюдения|скуд)|'
    r'видеонаблюдени|скуд|домофон|ремонт (техники|оборудования|радио|электрон)|отк|контролер|контролёр|'
    r'системный администратор|devops|сетевой инженер|эксплуатац|энергетик|метролог|испытател|регулиров',
    re.I)
JUNK = re.compile(
    r'врач|стоматолог|ревматолог|эндокринолог|кардиолог|невролог|уз[ди]|медсест|фармацевт|провизор|педагог|дошколь|няня|'
    r'промоутер|визитк|кассир|продавец|риелтор|недвижимост|менеджер по продаж|уборщи|уборщик|поломоеч|'
    r'грузчик|подсобн|упаковщи|упаковщик|курьер|водител|такси|повар|пицца|бургер|официант|бариста|парикмахер|массаж|'
    r'маляр|штукатур|плотник|на дому\)|помощница по дому|страховой консультант|маркетолог|обзвон',
    re.I)
PAY = re.compile(r'(от\s+|до\s+)?([\d][\d\s]{2,})(\s*[–-]\s*([\d][\d\s]{2,}))?\s*(руб|₽)', re.I)
DATE = re.compile(r'\d{1,2}\s+[а-яё]+\s+\d{4},\s*\d{2}:\d{2}', re.I)
VAC = re.compile(r'joblab\.ru/vacancy/(\d+)')
EMP = re.compile(r'joblab\.ru/e/(\d+)')
CITY_NORM = {'Электростали': 'Электросталь', 'Ногинске': 'Ногинск',
             'Павловском Посаде': 'Павловский Посад', 'Лосино-Петровском': 'Лосино-Петровский',
             'Фрязино': 'Фрязино', 'Щелково': 'Щёлково', 'Мытищах': 'Мытищи'}


class Tok(HTMLParser):
    """Последовательность токенов: ('link', href, text) и ('text', str)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.toks = []
        self._href = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self._skip += 1
        if tag == 'a':
            self._href = dict(attrs).get('href', '')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self._skip:
            self._skip -= 1
        if tag == 'a':
            self._href = None

    def handle_data(self, data):
        if self._skip:
            return
        t = data.strip()
        if not t:
            return
        if self._href is not None:
            self.toks.append(('link', self._href, t))
        else:
            self.toks.append(('text', t))


def tokens(path):
    raw = open(path, encoding='utf-8', errors='replace').read()
    if '<html' in raw.lower() or '<a ' in raw.lower():
        p = Tok()
        p.feed(raw)
        return p.toks
    toks = []
    for line in raw.splitlines():
        pos = 0
        for m in re.finditer(r'\[([^\]]*)\]\((https?://[^)\s]+)\)|(https?://\S+)', line):
            pre = line[pos:m.start()].replace('*', '').strip(' |')
            if pre:
                toks.append(('text', pre))
            if m.group(2):
                toks.append(('link', m.group(2), m.group(1).replace('*', '')))
            else:
                toks.append(('link', m.group(3), ''))
            pos = m.end()
        txt = line[pos:].replace('*', '').strip(' |')
        if txt:
            toks.append(('text', txt))
    return toks


def parse(path):
    toks = tokens(path)
    city = ''
    for tok in toks:
        if tok[0] == 'text':
            m = re.search(r'(?:Подработка|Работа|Вакансии)\s+(?:в|во)\s+([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё]+)?)', tok[1])
            if m:
                city = CITY_NORM.get(m.group(1), m.group(1))
                break
    rows, cur = [], None
    for tok in toks:
        if tok[0] == 'link':
            href, text = tok[1], tok[2]
            mv = VAC.search(href)
            if mv:
                if cur:
                    rows.append(cur)
                cur = {'id': mv.group(1), 'title': text,
                       'url': 'https://joblab.ru/vacancy/' + mv.group(1),
                       'city': city, 'body': [], 'employer': '', 'pay': '', 'date': ''}
                continue
            if EMP.search(href) and cur is not None and not cur['employer']:
                cur['employer'] = text
                continue
        if cur is not None and tok[0] == 'text':
            cur['body'].append(tok[1])
    if cur:
        rows.append(cur)
    out = []
    for r in rows:
        body = ' '.join(r['body'])
        mp = PAY.search(body) or PAY.search(r['title'])
        if mp:
            r['pay'] = re.sub(r'\s+', ' ', mp.group(0)).strip()
        md = DATE.search(body)
        if md:
            r['date'] = md.group(0)
        r['schedule'] = 'гибкий' if 'Гибкий график' in body else ('подработка' if 'Подработка' in body else '')
        me = re.search(r'Опыт[^·\n]{0,30}', body)
        r['exp'] = me.group(0).strip() if me else ''
        r['body'] = body[:400]
        blob = r['title'] + ' ' + body
        if JUNK.search(blob):
            r['class'] = 'junk'
        elif TECH.search(blob):
            r['class'] = 'tech'
        else:
            r['class'] = 'other'
        out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='+')
    ap.add_argument('-o', '--csv', default='joblab-tech.csv')
    ap.add_argument('--md', default='joblab-tech.md')
    ap.add_argument('--all', action='store_true', help='выводить все классы, не только tech')
    a = ap.parse_args()
    seen, rows = set(), []
    for f in a.files:
        for r in parse(f):
            if r['id'] in seen:
                continue
            seen.add(r['id'])
            rows.append(r)
    keep = rows if a.all else [r for r in rows if r['class'] == 'tech']
    cols = ['city', 'id', 'title', 'pay', 'employer', 'schedule', 'exp', 'date', 'class', 'url', 'body']
    with open(a.csv, 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(keep)
    with open(a.md, 'w', encoding='utf-8') as fh:
        fh.write('# joblab: технические позиции\n\n')
        for city in sorted({r['city'] for r in keep}):
            fh.write('## ' + (city or 'город не определён') + '\n')
            for r in keep:
                if r['city'] != city:
                    continue
                fh.write('- [%s](%s) — %s | %s | %s | %s\n' % (
                    r['title'], r['url'], r['pay'] or 'з/п не указана',
                    r['employer'] or 'работодатель не указан', r['schedule'], r['date']))
            fh.write('\n')
    print('всего распознано: %d | tech: %d | junk: %d | other: %d' % (
        len(rows), sum(r['class'] == 'tech' for r in rows),
        sum(r['class'] == 'junk' for r in rows), sum(r['class'] == 'other' for r in rows)))
    print('csv:', a.csv, '| md:', a.md)


if __name__ == '__main__':
    main()
