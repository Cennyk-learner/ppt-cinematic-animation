# -*- coding: utf-8 -*-
"""比单款字体，或在同一画面上比较标题、数字与说明的搭配。用法见 references/typography.md。"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    from fontTools.ttLib import TTFont, TTLibError
except ImportError:
    TTFont = None
    TTLibError = OSError


def coverage(path, text):
    """返回缺失的字符。缺少检查能力时明确标记，避免把未查当成通过。"""
    if TTFont is None:
        return None
    with TTFont(path, fontNumber=0, lazy=True) as face:
        cmap = face.getBestCmap() or {}
        return ''.join(c for c in dict.fromkeys(text) if not c.isspace() and ord(c) not in cmap)


def candidates(parser, args):
    if args.combo:
        if args.sources or not args.title:
            parser.error('组合模式需提供 --title，字体文件放在各自的 --combo 后面')
        if args.unit and not args.number:
            parser.error('--unit 需要同时提供 --number')
        args.line = args.line or ''
        return args.combo
    if args.background or args.number or args.unit or args.dark_ink:
        parser.error('底图、数字、单位和深色字用于 --combo 模式')
    args.title = args.title or '江山如此多娇'
    args.line = args.line if args.line is not None else '须晴日，看红装素裹，分外妖娆。一九三六'
    paths = []
    for source in args.sources:
        if source.is_dir():
            paths.extend(sorted(p for p in source.iterdir() if p.suffix.lower() in {'.ttf', '.otf', '.ttc', '.otc'}))
        else:
            paths.append(source)
    if not paths:
        parser.error('请提供字体文件、目录或 --combo')
    return [(path, path, path) for path in paths]


def render(panel, roles, args, index):
    draw = ImageDraw.Draw(panel)
    ink = '#18191d' if args.dark_ink else '#f6f4ee'
    issues = []
    names = {}

    def put(role, path, value, size, x, y, color=ink):
        if not value:
            return x
        if not path.is_file():
            raise FileNotFoundError(path)
        font = ImageFont.truetype(str(path), size)
        family = ' '.join(part for part in font.getname() if part) or path.name
        names['body' if role in ('line', 'unit') else role] = family
        missing = coverage(path, value)
        if missing is None:
            issues.append('unchecked (install fonttools)')
        elif missing:
            issues.append(role + ' missing ' + ' '.join(f'U+{ord(c):04X}' for c in missing))
            print(f'{index} {role} {path.name} 缺字 {missing}')
        left, top, right, bottom = draw.textbbox((x, y), value, font=font, anchor='ls')
        if left < 0 or right > panel.width or top < 0 or bottom > panel.height:
            issues.append(role + ' overflow')
        draw.text((x, y), value, font=font, anchor='ls', fill=color)
        return right

    title, number, body = roles
    if args.combo:
        put('title', title, args.title, 94, 56, 154)
        put('line', body, args.line, 29, 58, 222)
        end = put('number', number, args.number, 112, 54, 452)
        put('unit', body, args.unit, 32, end + 16, 452)
    else:
        put('title', title, args.title, 92, 24, 118)
        put('line', body, args.line, 34, 24, 179, '#cdb996')
    caption = title.name
    if args.combo:
        caption = '     '.join(f'{role.upper()}  {names[role]}'
                               for role in ('title', 'number', 'body') if role in names)
    status = ' | '.join(dict.fromkeys(issues))
    print(f'{index:02d}  {caption}  {status}')
    return f'{index:02d}   {status}   {caption}', bool(issues)


def legend(label, roles, issue, width):
    strip = Image.new('RGB', (width, 32), '#101113')
    draw = ImageDraw.Draw(strip)
    font = ImageFont.load_default()
    if not label.isascii():
        # 部分中文字体文件名也含生僻字，标签缺字时按序号查终端完整记录。
        for path in dict.fromkeys(reversed(roles)):
            if path.is_file() and coverage(path, label) == '':
                font = ImageFont.truetype(str(path), 14)
                break
        else:
            label = label.split('   ')[0] + '   see console for font names and status'
    draw.text((15, 16), label, font=font, anchor='lm', fill='#ff7867' if issue else '#c0c2c7')
    return strip


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('sources', nargs='*', type=Path, help='单款字体文件或目录')
    parser.add_argument('--combo', action='append', nargs=3, type=Path, metavar=('TITLE', 'NUMBER', 'BODY'),
                        help='依次提供标题、数字、说明与单位的字体路径。重复此选项可并排比较')
    parser.add_argument('--title')
    parser.add_argument('--line')
    parser.add_argument('--number', default='')
    parser.add_argument('--unit', default='')
    parser.add_argument('--background', type=Path)
    parser.add_argument('--dark-ink', action='store_true', help='浅色底图用深色字')
    parser.add_argument('--strict', action='store_true', help='缺字、越界或未检查时仍输出样张并返回非零状态')
    args = parser.parse_intermixed_args()
    choices = candidates(parser, args)
    size = (960, 540) if args.combo else (960, 210)
    if args.background:
        with Image.open(args.background) as image:
            base = ImageOps.fit(image.convert('RGB'), size)
    else:
        base = Image.new('RGB', size, '#f5f3ed' if args.dark_ink else '#161310')

    cols = min(len(choices), 2)
    height = size[1] + 32
    sheet = Image.new('RGB', (cols * size[0], height * ((len(choices) + cols - 1) // cols)), '#101113')
    failed = False
    for i, roles in enumerate(choices):
        panel = base.copy()
        try:
            label, issue = render(panel, roles, args, i + 1)
        except (OSError, ValueError, TTLibError) as exc:
            print(f'{i + 1:02d} {roles} {exc}')
            label, issue = f'{i + 1:02d}   ERROR   {type(exc).__name__}   see console', True
        failed |= issue
        x, y = i % cols * size[0], i // cols * height
        sheet.paste(panel, (x, y))
        sheet.paste(legend(label, roles, issue, size[0]), (x, y + size[1]))
    sheet.save(args.out, quality=92)
    print(args.out, len(choices), 'combinations' if args.combo else 'fonts')
    return int(args.strict and failed)


if __name__ == '__main__':
    raise SystemExit(main())
