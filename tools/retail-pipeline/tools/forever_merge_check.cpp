// The client's own WDC5 decoder (WoW/Source/DB/Retail/Db2Format.cpp) run over a table forever_merge.py wrote: every
// record, every field, as the client would hold it, written out for forever_merge.py to compare with the rows it meant.
//
//   forever_merge_check.exe <Table> <file.db2> <out.tsv>
//
// Built by forever_merge.py (cl.exe, with Db2Format.cpp and Records.cpp of the client tree). Output: a header line of
// field names (an array field once per element, name[i]), then one line per record in the decoder's order; integers as
// the client stores them (signed or unsigned by the field), floats as their 32-bit pattern in hex, strings escaped
// (\\ \t \n). Exit 1 and the decoder's message on stderr when it refuses the file.
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include "WoW/Source/DB/Retail/Records.h"

using namespace Retail;

static void Escape(FILE* out, const char* text) {
    for (const char* p = text; *p; p++) {
        if (*p == '\\') {
            fputs("\\\\", out);
        } else if (*p == '\t') {
            fputs("\\t", out);
        } else if (*p == '\n') {
            fputs("\\n", out);
        } else if (*p == '\r') {
            fputs("\\r", out);
        } else {
            fputc(*p, out);
        }
    }
}

int main(int argc, char** argv) {
    if (argc != 4) {
        fprintf(stderr, "usage: forever_merge_check <Table> <file.db2> <out.tsv>\n");
        return 2;
    }

    const Db2Meta* meta = nullptr;

    for (const Db2Meta* m : g_tables) {
        if (!strcmp(m->m_name, argv[1])) {
            meta = m;
        }
    }

    if (!meta) {
        fprintf(stderr, "%s: not a table of the client\n", argv[1]);
        return 2;
    }

    FILE* in = fopen(argv[2], "rb");

    if (!in) {
        fprintf(stderr, "cannot open %s\n", argv[2]);
        return 2;
    }

    std::vector<uint8_t> data;
    uint8_t buffer[65536];
    size_t got;

    while ((got = fread(buffer, 1, sizeof(buffer), in)) > 0) {
        data.insert(data.end(), buffer, buffer + got);
    }

    fclose(in);
    Db2Contents contents;
    std::string error;

    if (!Db2Decode(*meta, data.data(), data.size(), contents, error)) {
        fprintf(stderr, "refused: %s\n", error.c_str());
        return 1;
    }

    FILE* out = fopen(argv[3], "wb");

    if (!out) {
        fprintf(stderr, "cannot write %s\n", argv[3]);
        return 2;
    }

    for (uint32_t i = 0; i < meta->m_fieldCount; i++) {
        const Db2Field& field = meta->m_fields[i];

        for (uint32_t e = 0; e < field.m_array; e++) {
            fprintf(out, "%s%s", i || e ? "\t" : "", field.m_name);

            if (field.m_array > 1) {
                fprintf(out, "[%u]", e);
            }
        }
    }

    fputc('\n', out);

    for (uint32_t r = 0; r < contents.m_count; r++) {
        const uint8_t* record = contents.m_records.data() + size_t(r) * meta->m_recordSize;

        for (uint32_t i = 0; i < meta->m_fieldCount; i++) {
            const Db2Field& field = meta->m_fields[i];

            for (uint32_t e = 0; e < field.m_array; e++) {
                if (i || e) {
                    fputc('\t', out);
                }

                if (field.m_kind == DB2_STRING) {
                    const char* text;
                    memcpy(&text, record + field.m_offset + size_t(e) * sizeof(const char*), sizeof(const char*));
                    Escape(out, text ? text : "");
                } else if (field.m_kind == DB2_FLOAT) {
                    uint32_t word;
                    memcpy(&word, record + field.m_offset + size_t(e) * 4, 4);
                    fprintf(out, "f%08X", word);
                } else {
                    const uint8_t* at = record + field.m_offset + size_t(e) * field.m_size;
                    uint64_t raw = 0;
                    memcpy(&raw, at, field.m_size);

                    if (field.m_flags & DB2_UNSIGNED) {
                        fprintf(out, "%llu", static_cast<unsigned long long>(raw));
                    } else {
                        uint32_t bits = field.m_size * 8u;

                        if (bits < 64 && (raw >> (bits - 1)) & 1) {
                            raw |= ~uint64_t(0) << bits;
                        }

                        fprintf(out, "%lld", static_cast<long long>(raw));
                    }
                }
            }
        }

        fputc('\n', out);
    }

    fclose(out);
    printf("%u records, %u skipped sections\n", contents.m_count, contents.m_skippedSections);
    return 0;
}
