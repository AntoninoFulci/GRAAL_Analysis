#ifndef GRAAL_LEGACY_FORWARD_PID_H
#define GRAAL_LEGACY_FORWARD_PID_H

// etadeu CUT_2D / CHECK_CUT_2D_OW / CHECK_CUT_2D_BGO and the charged
// PID branches. Runtime inputs are versioned JSON; PAW files are offline oracles.
// This is the original nearest-300-grid policy, not polygon containment.
#if defined(__FAST_MATH__)
#error "Legacy PID requires IEEE binary32 arithmetic without fast-math"
#endif
#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <limits>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#include <nlohmann/json.hpp>

namespace graal::legacy_pid {

struct Decision {
  bool proton = false;
  bool pion = false;
};

namespace detail {

class Grid300 {
 protected:
  static_assert(sizeof(float) == 4 && std::numeric_limits<float>::is_iec559 &&
                std::numeric_limits<float>::digits == 24,
                "Original PREAN REAL requires IEEE binary32");
  struct Point { float x, y; };
  struct Slice {
    float x = 0;
    std::vector<std::pair<float, float>> intervals;
  };
  using Grid = std::array<Slice, 300>;

  // Store every original REAL intermediate, even when a consumer is built
  // with FP contraction enabled. This prevents fused P*XX+Q or reassociation.
  static float add(float a, float b) { volatile float r = a + b; return r; }
  static float subtract(float a, float b) { volatile float r = a - b; return r; }
  static float multiply(float a, float b) { volatile float r = a * b; return r; }
  static float divide(float a, float b) { volatile float r = a / b; return r; }

  [[noreturn]] static void invalid(const std::string& path) {
    throw std::runtime_error("Invalid modern MC PID contour: " + path);
  }

  static Grid load(const std::string& directory, const std::string& profile,
                   const std::string& x_label, const std::string& y_label,
                   const std::string& x_unit) {
    const auto path = directory + "/" + profile + ".json";
    std::ifstream input(path);
    if (!input) invalid(path);
    using Json = nlohmann::json;
    std::vector<std::set<std::string>> keys;
    auto callback = [&](int, Json::parse_event_t event, Json& value) {
      if (event == Json::parse_event_t::object_start) keys.emplace_back();
      if (event == Json::parse_event_t::key && !keys.back().insert(value.get<std::string>()).second)
        invalid(path);
      if (event == Json::parse_event_t::object_end) keys.pop_back();
      return true;
    };
    std::vector<Point> points;
    try {
      const auto data = Json::parse(input, callback);
      const Json coordinates = {{"x", {{"observable", x_label}, {"unit", x_unit}}},
                                {"y", {{"observable", y_label}, {"unit", "MeV"}}}};
      if (!data.is_object() || data.size() != 6 || data.at("format") != "graal-pid-contour" ||
          !data.at("schema").is_number_integer() || data.at("schema") != 1 ||
          data.at("profile") != profile || data.at("coordinates") != coordinates) invalid(path);
      const auto& references = data.at("reference_sources");
      if (!references.is_array() || references.empty()) invalid(path);
      for (const auto& source : references) {
        if (!source.is_object() || source.size() != 2 || !source.at("path").is_string() ||
            source.at("path").get<std::string>().empty() || !source.at("sha256").is_string()) invalid(path);
        const auto hash = source.at("sha256").get<std::string>();
        if (hash.size() != 64 || hash.find_first_not_of("0123456789abcdef") != std::string::npos) invalid(path);
      }
      // Documentary references above are never opened. Only this JSON is input.
      const auto& values = data.at("points");
      if (!values.is_array() || values.size() < 3 || values.size() > 100) invalid(path);
      for (const auto& pair : values) {
        if (!pair.is_array() || pair.size() != 2 || !pair[0].is_number() || !pair[1].is_number()) invalid(path);
        const Point point{pair[0].get<float>(), pair[1].get<float>()};
        if (!std::isfinite(point.x) || !std::isfinite(point.y)) invalid(path);
        points.push_back(point);
      }
    } catch (const Json::exception&) {
      invalid(path);
    }

    std::size_t minimum = 0, maximum = 0;
    for (std::size_t i = 1; i < points.size(); ++i) {
      if (points[i].x < points[minimum].x) minimum = i;
      if (points[i].x > points[maximum].x) maximum = i;
    }
    const float step = divide(subtract(points[maximum].x, points[minimum].x), 300.f);
    if (!(step > 0) || !std::isfinite(step)) invalid(path);
    Grid grid;
    for (std::size_t k = 0; k < grid.size(); ++k) {
      auto& slice = grid[k];
      slice.x = add(points[minimum].x, multiply(static_cast<float>(k), step));
      if (!std::isfinite(slice.x)) invalid(path);
      std::vector<float> intersections;
      // Preserve both original walks from first minimum to first maximum.
      for (int direction : {1, -1}) {
        std::size_t current = minimum;
        while (current != maximum) {
          const std::size_t next = direction == 1 ? (current + 1) % points.size()
                                                   : (current + points.size() - 1) % points.size();
          const auto& a = points[current];
          const auto& b = points[next];
          if ((slice.x >= a.x && slice.x < b.x) ||
              (slice.x <= a.x && slice.x > b.x)) {
            float delta = subtract(b.x, a.x);
            if (delta == 0) delta = .001f;
            const float slope = divide(subtract(b.y, a.y), delta);
            const float intercept = subtract(a.y, multiply(a.x, slope));
            const float y = add(multiply(slope, slice.x), intercept);
            if (!std::isfinite(y) || intersections.size() == 20) invalid(path);
            intersections.push_back(y);
          }
          current = next;
        }
      }
      if (intersections.size() % 2 != 0) invalid(path);
      std::sort(intersections.begin(), intersections.end());
      for (std::size_t i = 0; i < intersections.size(); i += 2)
        slice.intervals.emplace_back(intersections[i], intersections[i + 1]);
    }
    return grid;
  }

  static bool contains(const Grid& grid, float x, float y) {
    // The last sampled abscissa is XMIN+299*DELTAX, not polygon XMAX.
    if (x < grid.front().x || x > grid.back().x) return false;
    std::size_t nearest = 0;
    float distance = std::fabs(subtract(grid[0].x, x));
    for (std::size_t i = 1; i < grid.size(); ++i) {
      const float candidate = std::fabs(subtract(grid[i].x, x));
      if (candidate < distance) { nearest = i; distance = candidate; }
    }
    for (const auto& interval : grid[nearest].intervals)
      if (y >= interval.first && y <= interval.second) return true;
    return false;
  }
};

}  // namespace detail

class ForwardPid : private detail::Grid300 {
 public:
  explicit ForwardPid(const std::string& cut_directory)
      : proton_(load(cut_directory, "proton_ow_sim", "tof_trf(1)", "de_trf(1)", "ns")),
        pion_(load(cut_directory, "pion_ow_sim", "tof_trf(1)", "de_trf(1)", "ns")) {}

  Decision classify(float tof, float de, int association) const {
    if ((association != 6 && association != 7) ||
        !std::isfinite(tof) || !std::isfinite(de)) return {};
    // The original charged classifier checks pion first, including overlap.
    if (contains(pion_, tof, de)) return {false, true};
    const float distance = multiply(multiply(tof, 29979245800.f), 1.e-9f);
    return {distance > 301.53f && contains(proton_, tof, de), false};
  }

 private:
  Grid proton_, pion_;
};

class CentralPid : private detail::Grid300 {
 public:
  explicit CentralPid(const std::string& cut_directory)
      : proton_(load(cut_directory, "proton_bgo_sim", "eclusc_track(1)", "dedx_track(1)", "GeV")),
        pion_(load(cut_directory, "pion_bgo_sim", "eclusc_track(1)", "dedx_track(1)", "GeV")) {}

  Decision classify(float energy, float dedx, int type) const {
    if ((type != 13 && type != 14) ||
        !std::isfinite(energy) || !std::isfinite(dedx)) return {};
    // TRACK_CENTR_CLASSIFY charged branch: proton wins any overlap.
    if (contains(proton_, energy, dedx)) return {true, false};
    return {false, contains(pion_, energy, dedx)};
  }

 private:
  Grid proton_, pion_;
};

}  // namespace graal::legacy_pid
#endif
