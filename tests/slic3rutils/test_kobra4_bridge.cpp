#include <catch2/catch_test_macros.hpp>

#include <nlohmann/json.hpp>

#include "slic3r/Utils/Kobra4Bridge.hpp"

using namespace Slic3r::Kobra4Bridge;

TEST_CASE("The bridge file gives the server's port and token", "[Kobra4Bridge]")
{
    const auto endpoint = parse_endpoint(R"({"port": 8765, "token": "abc_-1"})");
    REQUIRE(endpoint);
    CHECK(endpoint->port == 8765);
    CHECK(endpoint->token == "abc_-1");
    CHECK(endpoint->base_url() == "http://127.0.0.1:8765");

    CHECK_FALSE(parse_endpoint(""));
    CHECK_FALSE(parse_endpoint("not json"));
    CHECK_FALSE(parse_endpoint(R"({"port": 8765})"));
    CHECK_FALSE(parse_endpoint(R"({"port": 0, "token": "x"})"));
    CHECK_FALSE(parse_endpoint(R"({"port": "8765", "token": "x"})"));
}

TEST_CASE("The check sends the grams of every filament and the slots of the mapped ones", "[Kobra4Bridge]")
{
    // Filament 2 (index 1) has no slot; filament 3 prints from the second ACE's first slot
    const auto body = check_body({{0, 12.5f, 0}, {1, 3.f, -1}, {2, 40.f, 4}});
    CHECK(body["grams"] == nlohmann::json::array({12.5, 3.0, 40.0}));
    CHECK(body["map"] == nlohmann::json::array({{{"paint_index", 0}, {"ams_index", 0}}, {{"paint_index", 2}, {"ams_index", 4}}}));

    // Grams stay at their paint index even when the filaments come out of order
    CHECK(check_body({{2, 5.f, 1}})["grams"] == nlohmann::json::array({0.0, 0.0, 5.0}));
}

TEST_CASE("The sent notice names the print and its slots", "[Kobra4Bridge]")
{
    const auto body = sent_body("pieza.gcode", {{0, 2}, {1, 3}});
    CHECK(body["name"] == "pieza.gcode");
    CHECK(body["map"] == nlohmann::json::array({{{"paint_index", 0}, {"ams_index", 2}}, {{"paint_index", 1}, {"ams_index", 3}}}));
}
