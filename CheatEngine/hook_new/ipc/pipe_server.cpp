#include "pipe_server.hpp"

#include "../core/logger.hpp"

#include <windows.h>

#include <atomic>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace IPC {

namespace {

// ---------------------------------------------------------------------------
// Internal state
// ---------------------------------------------------------------------------
// All of these are owned by the pipe server worker thread except where noted.
// Only one pipe server instance per DLL; Start() is a no-op on re-entry.

constexpr DWORD       kPipeBufferSize = 4096;
constexpr DWORD       kReadChunkSize  = 1024;

LineHandler           g_handler;
std::thread           g_thread;
std::atomic<bool>     g_started      { false };  // Start() called and thread launched
std::atomic<bool>     g_stop         { false };  // Stop() requested

HANDLE                g_pipe         = INVALID_HANDLE_VALUE;  // server pipe handle
HANDLE                g_stopEvent    = nullptr;               // signals worker to abort
HANDLE                g_connectEvent = nullptr;               // OVERLAPPED event for ConnectNamedPipe
HANDLE                g_readEvent    = nullptr;               // OVERLAPPED event for ReadFile

std::atomic<bool>     g_connected    { false };  // a client is currently attached
std::mutex            g_writeMtx;                // serializes WriteFile + handle access

std::string           g_pipeName;                // for logging

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

// Close handle if valid; reset to null/INVALID_HANDLE_VALUE.
void SafeClose(HANDLE& h, HANDLE sentinel) {
    if (h != sentinel && h != nullptr) {
        CloseHandle(h);
        h = sentinel;
    }
}

// Process one chunk of bytes from the pipe: append to `accum`, then for
// every newline-terminated line, strip trailing \r/\n and invoke handler.
void ConsumeBytes(const char* data, DWORD len, std::string& accum) {
    accum.append(data, len);

    size_t start = 0;
    for (size_t i = 0; i < accum.size(); ++i) {
        if (accum[i] != '\n') continue;

        size_t end = i;
        // Strip trailing \r (and any \r\n quirks).
        while (end > start && (accum[end - 1] == '\r' || accum[end - 1] == '\n')) {
            --end;
        }

        if (end > start) {
            // Hand the line to the user callback.
            std::string line(accum, start, end - start);
            if (g_handler) {
                g_handler(line);
            }
        }
        start = i + 1;
    }

    if (start > 0) {
        accum.erase(0, start);
    }

    // Defensive cap: if the client is misbehaving and never sends a
    // newline, don't let the buffer grow without bound. 1 MiB is plenty.
    if (accum.size() > (1u << 20)) {
        Log::Warn("ipc: line buffer exceeded 1 MiB without newline, clearing");
        accum.clear();
    }
}

// Wait on (overlapped op event, stop event). Returns:
//   0  -> overlapped op signaled
//   1  -> stop requested
//  -1  -> wait failed
int WaitForOpOrStop(HANDLE opEvent) {
    HANDLE handles[2] = { opEvent, g_stopEvent };
    DWORD r = WaitForMultipleObjects(2, handles, FALSE, INFINITE);
    if (r == WAIT_OBJECT_0)     return 0;
    if (r == WAIT_OBJECT_0 + 1) return 1;
    Log::Error("ipc: WaitForMultipleObjects failed, err=%lu", GetLastError());
    return -1;
}

// Returns true on successful connect, false on stop/error.
bool AcceptOneClient() {
    OVERLAPPED ov = {};
    ResetEvent(g_connectEvent);
    ov.hEvent = g_connectEvent;

    BOOL ok = ConnectNamedPipe(g_pipe, &ov);
    if (ok) {
        // Per docs: ConnectNamedPipe in overlapped mode returns 0 on success path.
        // Defensive: treat as connected.
        return true;
    }

    DWORD err = GetLastError();
    if (err == ERROR_PIPE_CONNECTED) {
        // Client connected between CreateNamedPipe and ConnectNamedPipe.
        SetEvent(g_connectEvent);
        return true;
    }
    if (err != ERROR_IO_PENDING) {
        Log::Error("ipc: ConnectNamedPipe failed, err=%lu", err);
        return false;
    }

    int w = WaitForOpOrStop(g_connectEvent);
    if (w == 1) {
        // Stop requested while waiting for a client.
        CancelIoEx(g_pipe, &ov);
        // Drain the overlapped result so the OS doesn't trip on a stale OVERLAPPED.
        DWORD transferred = 0;
        GetOverlappedResult(g_pipe, &ov, &transferred, TRUE);
        return false;
    }
    if (w < 0) {
        return false;
    }

    DWORD transferred = 0;
    if (!GetOverlappedResult(g_pipe, &ov, &transferred, FALSE)) {
        DWORD gerr = GetLastError();
        if (gerr != ERROR_PIPE_CONNECTED) {
            Log::Error("ipc: ConnectNamedPipe overlapped result failed, err=%lu", gerr);
            return false;
        }
    }
    return true;
}

// Read loop for the currently-connected client.
// Returns when the client disconnects or Stop() is requested.
void ReadLoop() {
    std::vector<char> chunk(kReadChunkSize);
    std::string accum;
    accum.reserve(kReadChunkSize * 2);

    while (!g_stop.load(std::memory_order_acquire)) {
        OVERLAPPED ov = {};
        ResetEvent(g_readEvent);
        ov.hEvent = g_readEvent;

        DWORD bytesRead = 0;
        BOOL ok = ReadFile(g_pipe, chunk.data(),
                           static_cast<DWORD>(chunk.size()),
                           &bytesRead, &ov);
        DWORD err = ok ? ERROR_SUCCESS : GetLastError();

        if (!ok && err != ERROR_IO_PENDING) {
            if (err == ERROR_BROKEN_PIPE || err == ERROR_PIPE_NOT_CONNECTED) {
                Log::Info("ipc: client disconnected");
            } else if (err != ERROR_OPERATION_ABORTED) {
                Log::Error("ipc: ReadFile failed, err=%lu", err);
            }
            return;
        }

        if (!ok) {
            // ERROR_IO_PENDING: wait for completion or stop.
            int w = WaitForOpOrStop(g_readEvent);
            if (w == 1) {
                CancelIoEx(g_pipe, &ov);
                GetOverlappedResult(g_pipe, &ov, &bytesRead, TRUE);
                return;
            }
            if (w < 0) {
                CancelIoEx(g_pipe, &ov);
                GetOverlappedResult(g_pipe, &ov, &bytesRead, TRUE);
                return;
            }

            if (!GetOverlappedResult(g_pipe, &ov, &bytesRead, FALSE)) {
                DWORD gerr = GetLastError();
                if (gerr == ERROR_BROKEN_PIPE || gerr == ERROR_PIPE_NOT_CONNECTED) {
                    Log::Info("ipc: client disconnected");
                } else if (gerr != ERROR_OPERATION_ABORTED) {
                    Log::Error("ipc: ReadFile overlapped result failed, err=%lu", gerr);
                }
                return;
            }
        }

        if (bytesRead == 0) {
            // Zero-byte read => EOF / disconnect.
            Log::Info("ipc: client disconnected (eof)");
            return;
        }

        ConsumeBytes(chunk.data(), bytesRead, accum);
    }
}

// Worker thread: create pipe, accept clients in a loop until Stop().
void WorkerThread() {
    const std::string full = std::string("\\\\.\\pipe\\") + g_pipeName;
    Log::Info("ipc: worker starting, pipe='%s'", full.c_str());

    while (!g_stop.load(std::memory_order_acquire)) {
        // Create the pipe (one fresh instance per accept cycle).
        HANDLE p = CreateNamedPipeA(
            full.c_str(),
            PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED,
            PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE | PIPE_WAIT,
            1,                       // max instances
            kPipeBufferSize,         // out buffer
            kPipeBufferSize,         // in buffer
            0,                       // default timeout
            nullptr                  // default security
        );

        if (p == INVALID_HANDLE_VALUE) {
            Log::Error("ipc: CreateNamedPipeA failed, err=%lu", GetLastError());
            // Back off so we don't spin if something is wrong systemically.
            for (int i = 0; i < 10 && !g_stop.load(std::memory_order_acquire); ++i) {
                Sleep(100);
            }
            continue;
        }

        {
            std::lock_guard<std::mutex> lk(g_writeMtx);
            g_pipe = p;
        }

        bool accepted = AcceptOneClient();
        if (g_stop.load(std::memory_order_acquire)) {
            std::lock_guard<std::mutex> lk(g_writeMtx);
            g_connected.store(false, std::memory_order_release);
            if (g_pipe != INVALID_HANDLE_VALUE) {
                DisconnectNamedPipe(g_pipe);
                CloseHandle(g_pipe);
                g_pipe = INVALID_HANDLE_VALUE;
            }
            break;
        }

        if (accepted) {
            Log::Info("ipc: client connected");
            g_connected.store(true, std::memory_order_release);
            ReadLoop();
            g_connected.store(false, std::memory_order_release);
        }

        // Tear down this pipe instance and loop to create a fresh one.
        {
            std::lock_guard<std::mutex> lk(g_writeMtx);
            if (g_pipe != INVALID_HANDLE_VALUE) {
                DisconnectNamedPipe(g_pipe);
                CloseHandle(g_pipe);
                g_pipe = INVALID_HANDLE_VALUE;
            }
        }
    }

    Log::Info("ipc: worker exiting");
}

} // anonymous namespace

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

void Start(const std::string& pipe_name, LineHandler handler) {
    bool expected = false;
    if (!g_started.compare_exchange_strong(expected, true)) {
        Log::Warn("ipc: Start called twice; ignoring (pipe='%s' already running)",
                  g_pipeName.c_str());
        return;
    }

    g_handler  = std::move(handler);
    g_pipeName = pipe_name;
    g_stop.store(false, std::memory_order_release);

    g_stopEvent    = CreateEventA(nullptr, TRUE,  FALSE, nullptr); // manual-reset
    g_connectEvent = CreateEventA(nullptr, TRUE,  FALSE, nullptr);
    g_readEvent    = CreateEventA(nullptr, TRUE,  FALSE, nullptr);

    if (!g_stopEvent || !g_connectEvent || !g_readEvent) {
        Log::Error("ipc: CreateEventA failed, err=%lu", GetLastError());
        SafeClose(g_stopEvent,    nullptr);
        SafeClose(g_connectEvent, nullptr);
        SafeClose(g_readEvent,    nullptr);
        g_started.store(false, std::memory_order_release);
        return;
    }

    g_thread = std::thread(WorkerThread);

    Log::Info("ipc: server started on \\\\.\\pipe\\%s", pipe_name.c_str());
}

void Stop() {
    if (!g_started.load(std::memory_order_acquire)) {
        return;
    }

    g_stop.store(true, std::memory_order_release);

    // Wake the worker if it's parked in WaitForMultipleObjects.
    if (g_stopEvent) {
        SetEvent(g_stopEvent);
    }

    // If the worker is mid-ReadFile/ConnectNamedPipe, kick it loose.
    {
        std::lock_guard<std::mutex> lk(g_writeMtx);
        if (g_pipe != INVALID_HANDLE_VALUE) {
            CancelIoEx(g_pipe, nullptr);
        }
    }

    if (g_thread.joinable()) {
        g_thread.join();
    }

    {
        std::lock_guard<std::mutex> lk(g_writeMtx);
        if (g_pipe != INVALID_HANDLE_VALUE) {
            CloseHandle(g_pipe);
            g_pipe = INVALID_HANDLE_VALUE;
        }
    }

    SafeClose(g_stopEvent,    nullptr);
    SafeClose(g_connectEvent, nullptr);
    SafeClose(g_readEvent,    nullptr);

    g_handler  = nullptr;
    g_connected.store(false, std::memory_order_release);
    g_started.store(false,   std::memory_order_release);

    Log::Info("ipc: server stopped");
}

bool SendBack(const std::string& msg) {
    if (!g_connected.load(std::memory_order_acquire)) {
        return false;
    }

    // Compose the wire payload outside the lock; only the WriteFile is locked.
    std::string out;
    out.reserve(msg.size() + 1);
    out.assign(msg);
    if (out.empty() || out.back() != '\n') {
        out.push_back('\n');
    }

    std::lock_guard<std::mutex> lk(g_writeMtx);
    if (g_pipe == INVALID_HANDLE_VALUE) {
        return false;
    }

    // The pipe was opened OVERLAPPED, so WriteFile needs an OVERLAPPED.
    // Use a local event and block until completion (or failure). This call
    // is serialized by g_writeMtx, so a per-call event is cheap and avoids
    // sharing one with the reader thread.
    HANDLE evt = CreateEventA(nullptr, TRUE, FALSE, nullptr);
    if (!evt) {
        Log::Error("ipc: SendBack CreateEvent failed, err=%lu", GetLastError());
        return false;
    }

    OVERLAPPED ov = {};
    ov.hEvent = evt;

    DWORD written = 0;
    BOOL ok = WriteFile(g_pipe, out.data(),
                        static_cast<DWORD>(out.size()),
                        &written, &ov);
    if (!ok && GetLastError() == ERROR_IO_PENDING) {
        ok = GetOverlappedResult(g_pipe, &ov, &written, TRUE);
    }

    bool success = ok && written == out.size();
    if (!ok) {
        DWORD err = GetLastError();
        if (err != ERROR_BROKEN_PIPE && err != ERROR_NO_DATA &&
            err != ERROR_PIPE_NOT_CONNECTED && err != ERROR_OPERATION_ABORTED) {
            Log::Error("ipc: WriteFile failed, err=%lu", err);
        }
    }

    CloseHandle(evt);
    return success;
}

} // namespace IPC
