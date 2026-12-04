"""Every spell of our Spell.dbc with aura 21 (SPELL_AURA_OBS_MOD_POWER) on an effect: the stock spells a test must
show unchanged next to CoA's gate (SpellAuraEffects.cpp:7119, ids 93489-93509 only)."""
import struct
import sys
from pathlib import Path

ours, coa, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])


def read(p):
    b = p.read_bytes()
    _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
    sb = b[20 + n * rs:]
    rows = {}
    for i in range(n):
        u = struct.unpack_from(f'<{f}I', b, 20 + i * rs)
        rows[u[0]] = (u, sb)
    return rows


O = read(ours)
C = read(coa)
lines = ['spell\tname\teffect\tbase_points\tmisc_value (power)\tamplitude_ms\tin_coa_gate (93489-93509)\teffect fields (71-121) equal in CoA Spell.dbc']
n = 0
for sid in sorted(O):
    u, sb = O[sid]
    for k in range(3):
        if u[95 + k] == 21:
            nm = sb[u[136]:sb.index(bytes(1), u[136])].decode('utf-8', 'replace') if 0 < u[136] < len(sb) else ''
            bp = struct.unpack('<i', struct.pack('<I', u[80 + k]))[0] + 1
            same = 'yes' if sid in C and C[sid][0][71:122] == u[71:122] else ('absent in CoA' if sid not in C else 'differs')
            lines.append(f'{sid}\t{nm}\t{k}\t{bp}\t{u[110 + k]}\t{u[98 + k]}\t{"yes" if 93489 <= sid <= 93509 else "no"}\t{same}')
            n += 1
out.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print(n, 'aura-21 effects in our Spell.dbc;', sum(1 for l in lines[1:] if l.split('\t')[6] == 'yes'), 'inside the gate;',
      sum(1 for l in lines[1:] if l.split('\t')[3].startswith('-')), 'negative')
