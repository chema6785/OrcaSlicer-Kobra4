#pragma once

// Orca: the bridge to Kobra 4 Server (tools/kobra4_server, orca_bridge.py) running on this PC. The server keeps what
// each ACE spool holds (typed grams or Spoolman through Home Assistant) and what the printer's history cost, so the
// print dialog asks it before sending a print to the Kobra 4 and tells it which slots the print uses. Without the
// server running nothing is asked and nothing is shown.

#include <functional>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include <nlohmann/json.hpp>

namespace Slic3r {
namespace Kobra4Bridge {

// The header that carries the token
inline constexpr char TOKEN_HEADER[] = "X-Kobra4-Token";

// Where the server listens for this PC's Orca. The token changes at every start of the server.
struct Endpoint
{
    int         port = 0;
    std::string token;

    std::string base_url() const { return "http://127.0.0.1:" + std::to_string(port); }
};

// The bridge file's text ({"port": 8765, "token": "..."}) as an endpoint; nullopt when it is not one
std::optional<Endpoint> parse_endpoint(const std::string& text);

// %LOCALAPPDATA%\Kobra4Server\orca_bridge.json on Windows, ~/.cache/Kobra4Server/orca_bridge.json elsewhere
std::string bridge_file_path();

// The running server's endpoint, read from the bridge file on every call; nullopt when the server is not running
std::optional<Endpoint> find();

// One filament of the project: the grams it takes and the ACE slot (0-based) it prints from, or -1 without one
struct FilamentUse
{
    int   paint_index = 0;
    float grams       = 0.f;
    int   ams_index   = -1;
};

// The body of /api/orca/check: {"grams": [per paint index], "map": [{"paint_index", "ams_index"}]}
nlohmann::json check_body(const std::vector<FilamentUse>& uses);

// The body of /api/orca/sent for the print `name` (the uploaded G-code's name) and its (paint index, slot) pairs
nlohmann::json sent_body(const std::string& name, const std::vector<std::pair<int, int>>& mapping);

// Asks the server what the slots of these uses hold. `done` runs on an HTTP worker thread with the answer, or with a
// null json when there is no server or it did not answer. Returns false (and never calls `done`) without a server.
bool check(const std::vector<FilamentUse>& uses, std::function<void(nlohmann::json)> done);

// Tells the server, in the background, which slots the print `name` uses; nothing happens without a server
void notify_sent(const std::string& name, const std::vector<std::pair<int, int>>& mapping);

// Hands the server this Orca's Anycubic token in the background: a login here expires the server's, and the preset
// keeps the new one only in memory until it is saved. The server takes it only if it works; nothing without a server
void share_token(const std::string& token);

// The server's page on the spools and the month's spending, signed in for this PC; empty without a server
std::string spools_page_url();

} // namespace Kobra4Bridge
} // namespace Slic3r
