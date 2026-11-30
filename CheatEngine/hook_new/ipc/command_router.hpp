#pragma once
#include <string>
#include <functional>
#include <unordered_map>
#include <mutex>

namespace IPC {
    class CommandRouter {
    public:
        using Handler = std::function<void(const std::string& args)>;

        // Register a handler for the given command name (case-sensitive).
        // Re-registration replaces.
        void Register(const std::string& cmd, Handler handler);

        // Parse "CMD:args" and dispatch. Args may be empty.
        // Lines without ':' are dispatched as cmd="LINE", args="".
        // Unknown commands log a warning and return.
        void Dispatch(const std::string& line);

    private:
        std::mutex m_;
        std::unordered_map<std::string, Handler> handlers_;
    };
}
