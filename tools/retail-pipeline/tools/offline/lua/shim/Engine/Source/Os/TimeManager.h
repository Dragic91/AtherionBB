// offline_check's stand-in for the engine's clock: the client's Lua sources, built for a tool with no engine.
#pragma once
#include <cstdint>
#include <ctime>
inline int64_t OsGetAsyncTimeClocks() { return (int64_t)clock(); }
inline int64_t OsGetAsyncClocksPerSecond() { return CLOCKS_PER_SEC; }
