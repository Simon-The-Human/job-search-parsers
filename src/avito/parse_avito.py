#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Парсер ЕДИНИЧНОГО объявления Авито (вакансия/услуга) из сохранённого файла.

Авито блокирует прямые fetch (антибот), поэтому: открой объявление в браузере,
сохрани страницу (Ctrl+S -> HTML) ИЛИ скопируй видимый текст в .txt и пришли файл.
Скрипт офлайн, только stdlib, сеть не использует. Списки объявлений присылаются
вручную; запускай скрипт по каждому файлу.

Запуск:
    python3 scripts/parse_avito.py listing.html [-o out.md] [--json out.json]

Извлекает: заголовок, зарплату/цену, график/вахту, работодателя, адрес/метро,
описание, телефоны (только локально, в чат не выносить), красные флаги (взнос
вперёд, плата за обучение/материалы) и bait-цифры для учеников/без опыта.
"""
import argparse
import json
import re
from html.parser import HTMLParser

SAL = re.compile(r'(\d[\d\s]{2,})(\s*[–-]\s*(\d[\d\s]{2,}))?\s*(₽|руб\.?)', re.I)
SCHED = re.compile(r'(вахт[аы][^\n.;]{0,60}|график[^\n.;]{0,60}|смен[аы][^\n.;]{0,40}|'
                   r'\b\d/\d\b[^\n.;]{0,30}|полн[ая][^\n.;]{0,30}занятост[^\n.;]{0,20}|'
                   r'подработк[аи][^\n.;]{0,30}|удал[её]нн[^\n.;]{0,30})', re.I)
ADDR = re.compile(r'(метро\s+[А-ЯЁ][а-яё\-]+|[А-ЯЁ][а-яё]+\s+(?:область|край|республика)|'
                  r'\bг\.\s*[А-ЯЁ][а-яё\-]+|ул\.\s*[А-ЯЁ][а-яё\-]+|просп[^\n,;]{0,40}|шоссе[^\n,;]{0,30})', re.I)
PHONE = re.compile(r'(\+7|8)[\s(]?\d{3}[)\s]?\d{3}[\s-]?\d{2}[\s-]?\d{2}')
RED = re.compile(r'(взнос[^.\n]{0,40}|депозит[^.\n]{0,30}|залог[^.\n]{0,30}|'
                 r'оплат[аи] (обучени|материал|форм|доступ)[^.\n]{0,40}|'
                 r'купить (обучени|курс|материал)[^.\n]{0,30}|'
                 r'оплата (обучения|расходников|инструмента) за ваш[^.\n]{0,30})', re.I)
BAIT = re.compile(r'(ученик|без опыта|стаж[её]р|напарник)[\s\S]{0,160}?(от\s*)?(3\d{2}|[4-9]\d{2})\s*000', re.I)


class Txt(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.title = ''
        self._skip = 0
        self._h1 = False

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self._skip += 1
        if tag == 'h1':
            self._h1 = True
        if tag in ('br', 'p', 'div', 'li', 'tr'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self._skip:
            self._skip -= 1
        if tag == 'h1':
            self._h1 = False

    def handle_data(self, d):
        if self._skip:
            return
        if self._h1 and not self.title:
            self.title = d.strip()
        self.parts.append(d)


def load(path):
    raw = open(path, encoding='utf-8', errors='replace').read()
    if '<html' in raw.lower() or '<div' in raw.lower():
        p = Txt()
        p.feed(raw)
        text = re.sub(r'\n{3,}', '\n\n', ''.join(p.parts))
        return p.title, text
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    return (lines[0] if lines else ''), '\n'.join(lines[1:])


def parse(path):
    title, text = load(path)
    blob = title + '\n' + text
    sal = [re.sub(r'\s+', ' ', m.group(0)).strip() for m in SAL.finditer(blob)]
    sched = sorted({re.sub(r'\s+', ' ', m.group(0)).strip() for m in SCHED.finditer(blob)})
    addr = sorted({m.group(0).strip() for m in ADDR.finditer(blob)})
    phones = sorted({m.group(0) for m in PHONE.finditer(blob)})
    emp = ''
    m = re.search(r'(?:Компания|Работодатель|Организация)[:\s]+([^\n]{3,80})', blob)
    if m:
        emp = m.group(1).strip()
    red = sorted({m.group(0).strip() for m in RED.finditer(blob)})
    bait = bool(BAIT.search(blob))
    paras = [p.strip() for p in re.split(r'\n\n|\n', text) if len(p.strip()) > 80]
    desc = '\n'.join(paras[:6])
    return {'title': title, 'salary': sal[:6], 'schedule': sched[:8], 'address': addr[:6],
            'employer': emp, 'phones_local_only': phones, 'red_flags': red,
            'bait_number_for_trainee': bait, 'description': desc[:2000], 'source_file': path}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('-o', '--md', default='avito-listing.md')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    d = parse(a.file)
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump(d, fh, ensure_ascii=False, indent=2)
    with open(a.md, 'w', encoding='utf-8') as fh:
        fh.write('# Авито: разбор объявления\n\n')
        fh.write('**Заголовок:** %s\n\n' % d['title'])
        fh.write('**Зарплата/цена:** %s\n\n' % ('; '.join(d['salary']) or 'не найдена'))
        fh.write('**График/формат:** %s\n\n' % ('; '.join(d['schedule']) or 'не найден'))
        fh.write('**Адрес/метро:** %s\n\n' % ('; '.join(d['address']) or 'не найден'))
        fh.write('**Работодатель:** %s\n\n' % (d['employer'] or 'не найден'))
        fh.write('**Красные флаги:** %s\n\n' % ('; '.join(d['red_flags']) or 'нет'))
        fh.write('**Bait-цифра для ученика/без опыта:** %s\n\n' % (
            'ДА — проверить чек-листом' if d['bait_number_for_trainee'] else 'нет'))
        fh.write('**Телефоны (только локально, в чат не выносить):** %s\n\n' % (
            '; '.join(d['phones_local_only']) or 'нет'))
        fh.write('## Описание\n\n%s\n' % d['description'])
    print('md:', a.md, ('| json: ' + a.json) if a.json else '')
    print('флаги:', d['red_flags'] or 'нет', '| bait:', d['bait_number_for_trainee'])


if __name__ == '__main__':
    main()
