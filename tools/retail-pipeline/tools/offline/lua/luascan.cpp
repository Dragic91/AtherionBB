// offline_check's reader of Lua: the client's own compiler (client/Engine/Source/lua-5.1) over each file, then its bytecode.
//
//   luascan -               reads lines "chunkname<TAB>path" on stdin, writes one record per line on stdout
//   luascan run <file.lua>  an ordinary interpreter over a script, with no io, for the headless run
//
// Records, tab separated. Everything is what the compiler itself produced, not a text search of the source:
//   E  chunk  line  message                a file the compiler refuses
//   G  chunk  line  name                   a global read
//   S  chunk  line  name                   a global written
//   K  chunk  line  name                   a table field written with a constant key (function X:Y, X.Y =, { Y = })
//   C  chunk  line  kind  callee  nargs  nret  literal   a call: kind g global, f global.field, m obj:method, o anything else;
//                                                        nargs/nret -1 when open; literal the first string argument
//   L  chunk  line  string                 a string constant used anywhere (for atlases, paths, CVars, events)
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

extern "C++" {
#include "lua.h"
#include "lauxlib.h"
#include "lualib.h"
#include "lobject.h"
#include "lopcodes.h"
#include "lstate.h"
#include "lfunc.h"
}

namespace {

std::string Clean(const char* s) {
    std::string out;
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        out += (c == '\t' || c == '\n' || c == '\r') ? ' ' : (char)c;
    }
    return out;
}

const char* KString(const Proto* p, int k) {
    return ttisstring(&p->k[k]) ? svalue(&p->k[k]) : nullptr;
}

struct Reg {
    char kind = 0;      // g global, f field of a global, m method, s string, 0 unknown
    std::string text;
};

// An RK operand's string: a constant, or past the 256 constants an RK can reach, a register an OP_LOADK filled just before.
const char* KeyOf(const Proto* p, const std::vector<Reg>& regs, int rk) {
    if (ISK(rk)) return KString(p, INDEXK(rk));
    return rk < (int)regs.size() && regs[rk].kind == 's' ? regs[rk].text.c_str() : nullptr;
}

void Walk(const Proto* p, const char* chunk) {
    std::vector<Reg> regs(p->maxstacksize + 2);

    for (int pc = 0; pc < p->sizecode; pc++) {
        Instruction i = p->code[pc];
        OpCode op = GET_OPCODE(i);
        int a = GETARG_A(i);
        int line = p->lineinfo ? p->lineinfo[pc] : 0;

        switch (op) {
        case OP_GETGLOBAL: {
            const char* name = KString(p, GETARG_Bx(i));
            printf("G\t%s\t%d\t%s\n", chunk, line, name);
            regs[a].kind = 'g';
            regs[a].text = name;
            break;
        }
        case OP_SETGLOBAL:
            printf("S\t%s\t%d\t%s\n", chunk, line, KString(p, GETARG_Bx(i)));
            break;
        case OP_LOADK: {
            const char* s = KString(p, GETARG_Bx(i));
            regs[a].kind = s ? 's' : 0;
            regs[a].text = s ? s : "";
            if (s) printf("L\t%s\t%d\t%s\n", chunk, line, Clean(s).c_str());
            break;
        }
        case OP_GETTABLE: {
            int b = GETARG_B(i), c = GETARG_C(i);
            const char* found = KeyOf(p, regs, c);
            std::string held = found ? found : "";
            const char* key = found ? held.c_str() : nullptr;
            if (key && regs[b].kind == 'g') {
                std::string t = regs[b].text + "." + key;
                regs[a].kind = 'f';
                regs[a].text = t;
            } else if (key) {
                regs[a].kind = 'x';
                regs[a].text = key;
            } else {
                regs[a].kind = 0;
            }
            if (key) printf("R\t%s\t%d\t%s\n", chunk, line, key);
            break;
        }
        case OP_SETTABLE: {
            int b = GETARG_B(i);
            const char* key = KeyOf(p, regs, b);
            if (key) printf("%c\t%s\t%d\t%s\n", regs[a].kind == 'g' && regs[a].text == "_G" ? 'S' : 'K', chunk, line, Clean(key).c_str());
            break;
        }
        case OP_SELF: {
            int c = GETARG_C(i);
            const char* found = KeyOf(p, regs, c);
            std::string key = found ? found : "";
            regs[a].kind = found ? 'm' : 0;
            regs[a].text = key;
            regs[a + 1].kind = 0;
            break;
        }
        case OP_CALL:
        case OP_TAILCALL: {
            int b = GETARG_B(i), c = op == OP_CALL ? GETARG_C(i) : 0;
            char kind = regs[a].kind;
            int nargs = b == 0 ? -1 : b - 1;
            const char* lit = "";
            int first = a + 1;
            if (kind == 'm') {
                first = a + 2;
                if (nargs > 0) nargs--;     // self
            }
            if ((b == 0 || first < a + b) && first < (int)regs.size() && regs[first].kind == 's') lit = regs[first].text.c_str();
            char k = (kind == 'g' || kind == 'f' || kind == 'm') ? kind : 'o';
            printf("C\t%s\t%d\t%c\t%s\t%d\t%d\t%s\n", chunk, line, k, Clean(regs[a].text.c_str()).c_str(), nargs, c == 0 ? -1 : c - 1, Clean(lit).c_str());
            for (int r = a; r < (int)regs.size(); r++) regs[r].kind = 0;
            break;
        }
        case OP_MOVE:
            regs[a] = regs[GETARG_B(i)];
            break;
        case OP_CONCAT: case OP_CLOSURE: case OP_NEWTABLE: case OP_LOADBOOL: case OP_LEN: case OP_NOT: case OP_UNM:
        case OP_ADD: case OP_SUB: case OP_MUL: case OP_DIV: case OP_MOD: case OP_POW: case OP_GETUPVAL:
            regs[a].kind = 0;
            break;
        case OP_LOADNIL:
            for (int r = a; r <= GETARG_B(i) && r < (int)regs.size(); r++) regs[r].kind = 0;
            break;
        case OP_VARARG:
            for (int r = a; r < (int)regs.size(); r++) regs[r].kind = 0;
            break;
        default:
            break;
        }

        // any string constant an instruction takes as an operand (comparisons, table values)
        if (op == OP_SETTABLE || op == OP_EQ || op == OP_SETGLOBAL) {
            int c = GETARG_C(i);
            if (op != OP_SETGLOBAL && ISK(c)) {
                const char* s = KString(p, INDEXK(c));
                if (s) printf("L\t%s\t%d\t%s\n", chunk, line, Clean(s).c_str());
            }
        }

        // a jump target forgets what the registers hold: a value from another branch may stand there
        if (op == OP_JMP || op == OP_TEST || op == OP_TESTSET || op == OP_EQ || op == OP_LT || op == OP_LE) {
            for (auto& r : regs) {
                if (r.kind == 's') r.kind = 0;
            }
        }
    }

    for (int i = 0; i < p->sizep; i++) Walk(p->p[i], chunk);
}

std::string ReadAll(const char* path) {
    std::string out;
    if (FILE* f = fopen(path, "rb")) {
        char buffer[65536];
        size_t n;
        while ((n = fread(buffer, 1, sizeof(buffer), f)) > 0) out.append(buffer, n);
        fclose(f);
    }
    return out;
}

int Scan() {
    char line[8192];
    lua_State* L = luaL_newstate();

    while (fgets(line, sizeof(line), stdin)) {
        line[strcspn(line, "\r\n")] = 0;
        char* tab = strchr(line, '\t');
        if (!tab) continue;
        *tab = 0;
        const char* chunk = line;
        std::string body = ReadAll(tab + 1);
        // a byte order mark, which the client's file reader skips (FrameScript_ExecuteFile)
        size_t skip = body.compare(0, 3, "\xEF\xBB\xBF") == 0 ? 3 : 0;
        int top = lua_gettop(L);

        if (luaL_loadbuffer(L, body.data() + skip, body.size() - skip, chunk)) {
            printf("E\t%s\t0\t%s\n", chunk, Clean(lua_tostring(L, -1)).c_str());
        } else {
            const Closure* cl = (const Closure*)lua_topointer(L, -1);
            Walk(cl->l.p, chunk);
        }

        lua_settop(L, top);
        lua_gc(L, LUA_GCCOLLECT, 0);
    }

    lua_close(L);
    return 0;
}

// The client's lua.lib has no file functions in its base library: the run's own.
int RunLoadFile(lua_State* L) {
    if (luaL_loadfile(L, luaL_checkstring(L, 1))) {
        lua_pushnil(L);
        lua_insert(L, -2);
        return 2;
    }
    return 1;
}

int RunDoFile(lua_State* L) {
    if (luaL_loadfile(L, luaL_checkstring(L, 1))) lua_error(L);
    lua_call(L, 0, LUA_MULTRET);
    return lua_gettop(L) - 1;
}

int RunOut(lua_State* L) {
    fputs(luaL_checkstring(L, 1), stdout);
    fputc('\n', stdout);
    return 0;
}

int Run(int argc, char** argv) {
    lua_State* L = luaL_newstate();
    luaL_openlibs(L);
    lua_register(L, "loadfile", RunLoadFile);
    lua_register(L, "dofile", RunDoFile);
    lua_register(L, "__out", RunOut);
    lua_newtable(L);
    for (int i = 3; i < argc; i++) {
        lua_pushstring(L, argv[i]);
        lua_rawseti(L, -2, i - 2);
    }
    lua_setglobal(L, "arg");
    if (luaL_dofile(L, argv[2])) {
        fprintf(stderr, "%s\n", lua_tostring(L, -1));
        return 1;
    }
    return 0;
}

}

int main(int argc, char** argv) {
    setvbuf(stdout, nullptr, _IOFBF, 1 << 20);
    if (argc >= 3 && !strcmp(argv[1], "run")) return Run(argc, argv);
    return Scan();
}
