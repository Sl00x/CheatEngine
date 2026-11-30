#pragma once
#include <string>
#include <functional>

namespace IPC {
    // Handler signature: receives the full incoming line (already stripped of newline).
    // The line is expected to be "CMD" or "CMD:args".
    using LineHandler = std::function<void(const std::string& line)>;

    // Start the pipe server in a background thread. Returns immediately.
    // pipe_name format: "pyngine_hook" (will be prefixed with \\.\pipe\)
    void Start(const std::string& pipe_name, LineHandler handler);

    // Stop the server cleanly. Joins the thread.
    void Stop();

    // Push a message back to the connected client.
    // Returns false if no client is connected or the write fails.
    bool SendBack(const std::string& msg);
}
