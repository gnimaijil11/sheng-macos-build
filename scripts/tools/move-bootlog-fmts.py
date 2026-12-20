import os
TOP_MAX = 10**9
MIN_LEN = int(os.environ.get('MOVE_MIN', '60'))
#!/usr/bin/env python3
"""Move remaining inline snprintf format literals in BootLog.c to __DATA_CONST,__const
(follows upstream fmt_86 pattern). Prints a summary; rewrites the file."""
import re, sys

src_path = 'package/BootLog.c'
text = open(src_path).read()

def split_args(s, i):
    """s[i] == '(' after snprintf. Return (args_list, end_index_of_closing_paren)."""
    assert s[i] == '('
    depth, start, args = 0, i + 1, []
    j = i + 1
    while j < len(s):
        c = s[j]
        if c == '"':
            j += 1
            while j < len(s) and s[j] != '"':
                j += 2 if s[j] == '\\' else 1
        elif c in '([{':
            depth += 1
        elif c in ')]}':
            if depth == 0:
                args.append(s[start:j])
                return args, j
            depth -= 1
        elif c == ',' and depth == 0:
            args.append(s[start:j]); start = j + 1
        j += 1
    raise SystemExit('unbalanced parens')

# collect literal-only format args
used = {}          # raw literal text -> symbol
edits = []         # (start, end, symbol)
pat = re.compile(r'\b(?:sn|vsn)printf\s*\(')
pos = 0
while True:
    m = pat.search(text, pos)
    if not m: break
    open_paren = m.end() - 1
    try:
        args, close = split_args(text, open_paren)
    except SystemExit:
        pos = m.end(); continue
    if len(args) >= 3:
        fmt = args[2].strip()
        # pure string literal (allow adjacent concat) >=14 chars total
        if re.fullmatch(r'(?:\s*"(?:[^"\\]|\\.)*"\s*)+', fmt):
            lits = re.findall(r'"(?:[^"\\]|\\.)*"', fmt)
            total = sum(len(l) for l in lits)
            if total >= MIN_LEN and total <= TOP_MAX:
                raw = ''.join(lits)
                if raw not in used:
                    used[raw] = f'boot_log_dc_fmt_{87 + len(used)}'
                # find fmt span inside args[2] and replace whole arg
                a_start = open_paren + 1
                for a in args[:2]:
                    a_start += len(a) + 1
                a_off = a_start + args[2].index(fmt.split('\n')[0].strip()) if '\n' in args[2] else a_start + len(args[2]) - len(args[2].lstrip()) - (len(args[2]) - len(args[2].rstrip()))
                # simpler: locate the first quote of fmt from a_start
                q = text.find('"', a_start)
                if q >= 0 and q <= a_start + 200:
                    e = q + 1          # skip opening quote
                    while True:
                        while e < len(text) and text[e] != '"':
                            e += 2 if text[e] == '\\' else 1
                        e += 1         # include closing quote
                        nxt = text[e:e + 200]
                        m2 = re.match(r'\s*"', nxt)
                        if m2:
                            e = e + m2.end()
                            while e < len(text) and text[e] != '"':
                                e += 2 if text[e] == '\\' else 1
                            e += 1
                        else:
                            break
                    edits.append((q, e, used[raw]))
    pos = m.end()

# apply edits back-to-front
for q, e, sym in sorted(edits, key=lambda x: -x[0]):
    text = text[:q] + sym + text[e:]

# insert declarations after the fmt_86 line
anchor = re.search(r'static const char boot_log_dc_fmt_86\[\].*?;\n', text, re.S)
if not anchor: raise SystemExit('anchor fmt_86 not found')
decls = ''.join(
    f'static const char {sym}[] __attribute__((section("__DATA_CONST,__const"), unused)) = {raw};\n'
    for raw, sym in used.items())
text = text[:anchor.end()] + decls + text[anchor.end():]

open(src_path, 'w').write(text)
print(f'moved {len(edits)} call sites, {len(used)} unique strings, '
      f'~{sum(len(r) for r in used)} source bytes -> {sorted(used.values())[:3]}...')
