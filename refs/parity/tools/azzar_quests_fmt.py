"""SQL formatting shared by the Azzar Faire generators: upserts laid out like the package's (wrapped column lists)."""


def wrap(prefix, items, width=118):
    lines, cur = [], prefix
    for i, it in enumerate(items):
        piece = it + (", " if i < len(items) - 1 else "")
        if len(cur) + len(piece.rstrip()) > width:
            lines.append(cur.rstrip())
            cur = ""
        cur += piece
    lines.append(cur.rstrip())
    return "\n".join(lines)


def upsert(table, cols, rows, key):
    head = wrap("INSERT INTO `%s` (" % table, ["`%s`" % c for c in cols]) + ") VALUES"
    upd = wrap("ON DUPLICATE KEY UPDATE ", ["`%s` = VALUES(`%s`)" % (c, c) for c in cols if c not in key])
    return head + "\n" + ",\n".join(rows) + "\n" + upd + ";"
