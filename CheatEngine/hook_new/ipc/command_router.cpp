#include "command_router.hpp"

#include "../core/logger.hpp"

namespace IPC {

namespace {
    // Trim ASCII whitespace (space, tab, CR, LF, vertical tab, form feed)
    // from both ends of `s` in-place.
    void TrimInPlace(std::string& s) {
        const auto is_ws = [](unsigned char c) {
            return c == ' ' || c == '\t' || c == '\r' ||
                   c == '\n' || c == '\v' || c == '\f';
        };
        size_t b = 0;
        while (b < s.size() && is_ws(static_cast<unsigned char>(s[b]))) ++b;
        size_t e = s.size();
        while (e > b && is_ws(static_cast<unsigned char>(s[e - 1]))) --e;
        if (b == 0 && e == s.size()) return;
        s.assign(s, b, e - b);
    }
}

void CommandRouter::Register(const std::string& cmd, Handler handler) {
    std::lock_guard<std::mutex> lock(m_);
    handlers_[cmd] = std::move(handler);
}

void CommandRouter::Dispatch(const std::string& line) {
    std::string cmd;
    std::string args;

    const auto colon = line.find(':');
    if (colon == std::string::npos) {
        cmd = line;
        args.clear();
    } else {
        cmd = line.substr(0, colon);
        args = line.substr(colon + 1);
    }

    TrimInPlace(cmd);
    TrimInPlace(args);

    Handler h;
    {
        std::lock_guard<std::mutex> lock(m_);
        auto it = handlers_.find(cmd);
        if (it == handlers_.end()) {
            Log::Warn("Unknown command: '%s'", cmd.c_str());
            return;
        }
        h = it->second;
    }

    // Handler is invoked outside the lock so it may re-enter the router
    // (e.g. Register a new command, Dispatch a nested line) safely.
    if (h) {
        h(args);
    }
}

} // namespace IPC
