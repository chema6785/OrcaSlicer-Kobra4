#include "Kobra4Bridge.hpp"

#include "Http.hpp"

#include <boost/log/trivial.hpp>
#include <boost/nowide/cstdlib.hpp>
#include <boost/nowide/fstream.hpp>

#include <iterator>
#include <memory>

namespace Slic3r {
namespace Kobra4Bridge {

std::optional<Endpoint> parse_endpoint(const std::string& text)
{
    const nlohmann::json data = nlohmann::json::parse(text, nullptr, false);
    if (!data.is_object() || !data.contains("port") || !data["port"].is_number_integer() || !data.contains("token") ||
        !data["token"].is_string())
        return std::nullopt;
    Endpoint endpoint;
    endpoint.port  = data["port"].get<int>();
    endpoint.token = data["token"].get<std::string>();
    if (endpoint.port <= 0 || endpoint.port > 65535 || endpoint.token.empty())
        return std::nullopt;
    return endpoint;
}

std::string bridge_file_path()
{
#ifdef _WIN32
    const char* base = boost::nowide::getenv("LOCALAPPDATA");
    if (!base || !*base)
        return {};
    // Kept in UTF-8 for boost::nowide (a boost path would go through the ANSI code page)
    return std::string(base) + "\\Kobra4Server\\orca_bridge.json";
#else
    const char* home = boost::nowide::getenv("HOME");
    if (!home || !*home)
        return {};
    return std::string(home) + "/.cache/Kobra4Server/orca_bridge.json";
#endif
}

std::optional<Endpoint> find()
{
    const std::string path = bridge_file_path();
    if (path.empty())
        return std::nullopt;
    boost::nowide::ifstream in(path, std::ios::binary);
    if (!in)
        return std::nullopt;
    return parse_endpoint(std::string(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()));
}

nlohmann::json check_body(const std::vector<FilamentUse>& uses)
{
    nlohmann::json grams = nlohmann::json::array();
    nlohmann::json map   = nlohmann::json::array();
    for (const FilamentUse& use : uses) {
        if (use.paint_index < 0)
            continue;
        if (grams.size() <= size_t(use.paint_index))
            grams.insert(grams.end(), size_t(use.paint_index) + 1 - grams.size(), 0.0);
        grams[use.paint_index] = use.grams;
        if (use.ams_index >= 0)
            map.push_back({{"paint_index", use.paint_index}, {"ams_index", use.ams_index}});
    }
    return {{"grams", grams}, {"map", map}};
}

nlohmann::json sent_body(const std::string& name, const std::vector<std::pair<int, int>>& mapping)
{
    nlohmann::json map = nlohmann::json::array();
    for (const auto& [paint_index, ams_index] : mapping)
        map.push_back({{"paint_index", paint_index}, {"ams_index", ams_index}});
    return {{"name", name}, {"map", map}};
}

namespace {
// POSTs `body` to `path` of the server; `done` (optional) gets the answer or a null json
bool post(const std::string& path, const nlohmann::json& body, std::function<void(nlohmann::json)> done)
{
    const auto endpoint = find();
    if (!endpoint)
        return false;
    auto finish = std::make_shared<std::function<void(nlohmann::json)>>(std::move(done));
    Http::post(endpoint->base_url() + path)
        .header(TOKEN_HEADER, endpoint->token)
        .header("Content-Type", "application/json")
        .timeout_connect(3)
        .timeout_max(30)
        .set_post_body(body.dump())
        .on_complete([finish](std::string answer, unsigned /*status*/) {
            if (*finish)
                (*finish)(nlohmann::json::parse(answer, nullptr, false));
        })
        .on_error([finish, path](std::string /*answer*/, std::string error, unsigned status) {
            BOOST_LOG_TRIVIAL(info) << "Kobra4Bridge: " << path << " failed (" << status << "): " << error;
            if (*finish)
                (*finish)(nlohmann::json());
        })
        .perform();
    return true;
}
} // namespace

bool check(const std::vector<FilamentUse>& uses, std::function<void(nlohmann::json)> done)
{
    return post("/api/orca/check", check_body(uses), [done = std::move(done)](nlohmann::json answer) {
        done(answer.is_object() ? std::move(answer) : nlohmann::json());
    });
}

void share_token(const std::string& token)
{
    if (!token.empty())
        post("/api/orca/token", nlohmann::json{{"token", token}}, nullptr);
}

void notify_sent(const std::string& name, const std::vector<std::pair<int, int>>& mapping)
{
    if (!name.empty() && !mapping.empty())
        post("/api/orca/sent", sent_body(name, mapping), nullptr);
}

std::string spools_page_url()
{
    const auto endpoint = find();
    // The token is made of URL-safe characters (secrets.token_urlsafe)
    return endpoint ? endpoint->base_url() + "/orca?t=" + endpoint->token : std::string();
}

} // namespace Kobra4Bridge
} // namespace Slic3r
