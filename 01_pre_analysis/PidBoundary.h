#ifndef GRAAL_PID_BOUNDARY_H
#define GRAAL_PID_BOUNDARY_H

#include <cmath>
#include <functional>
#include <limits>
#include <set>
#include <stdexcept>
#include <string>
#include <nlohmann/json.hpp>

namespace graal { namespace pid {

enum class Detector { Central, Forward };
enum class Fallback { None, UnsupportedDomain, AmbiguousScore, InvalidSignal };

// Raw h70 signals, before any PID cut. Angles are degrees; no proton hypothesis.
// energy: Eclusc_track [GeV], or NaN for forward (not measured by this contract).
// dedx: Dedx_track/De_trf [MeV]; tof: T_bar_track/Tof_trf [ns].
// NaN is a measurement absence; zero remains a measurement. Missing branches fail.
// Identity uses the actual chain file, file-local entry and original detector index.
struct Candidate {
    Detector detector;
    std::string source_file;
    long long source_entry;
    int run, index, type_or_association;
    float energy, dedx, tof, theta, phi;
};

struct Decision {
    bool proton, pion;
    double proton_score, pion_score; // Diagnostics only; NaN means unavailable, no probability range.
    Fallback fallback = Fallback::None;
};

struct Adapter {
    std::function<Decision(const Candidate&)> classify;
    nlohmann::json provenance;
    bool uses_historical_fallback = false;
};

// The JSON is persisted as the central_pid_policy / forward_pid_policy object.
// features is ordered; names identify only the raw Candidate signal fields.
// missingness is an explicit adapter-owned description, not a schema fallback.
inline void ValidateAdapter(const Adapter& adapter) {
    const auto fail = [](const std::string& key) {
        throw std::invalid_argument("Invalid ML PID adapter: " + key);
    };
    if (!adapter.classify) fail("missing callback");
    const auto& p = adapter.provenance;
    const auto text = [&](const nlohmann::json& object, const char* key) {
        if (!object.is_object() || !object.contains(key) || !object[key].is_string() ||
            object[key].get<std::string>().empty()) fail(key);
    };
    if (!p.is_object()) fail("provenance must be an object");
    text(p, "name");
    if (p["name"] != "ml") fail("name must be ml");
    for (const auto* key : {"model", "runtime", "decision", "domain", "controls", "splits", "input_identity"})
        if (!p.contains(key) || !p[key].is_object() || p[key].empty()) fail(key);
    for (const auto* key : {"name", "version", "sha256"}) text(p["model"], key);
    const auto hash = p["model"]["sha256"].get<std::string>();
    if (hash.size() != 64 || hash.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos)
        fail("model.sha256 must be SHA-256 hex");
    for (const auto* key : {"name", "version"}) text(p["runtime"], key);
    if (!p["runtime"].contains("config") || !p["runtime"]["config"].is_object()) fail("runtime.config");
    for (const auto* key : {"controls", "splits", "input_identity"}) text(p[key], "id");
    if (!p.contains("features") || !p["features"].is_array() || p["features"].empty()) fail("features");
    std::set<std::string> names;
    for (const auto& f : p["features"]) {
        for (const auto* key : {"name", "unit", "transform", "missingness"}) text(f, key);
        const auto name = f["name"].get<std::string>();
        const char* unit = name == "energy" ? "GeV" : name == "dedx" ? "MeV" :
                           name == "tof" ? "ns" : (name == "theta" || name == "phi") ? "deg" : nullptr;
        if (!unit || f["unit"] != unit || !names.insert(name).second) fail("feature name/order/unit");
    }
    text(p["decision"], "rule");
    if (adapter.uses_historical_fallback && p["decision"].value("fallback", "") != "data_period")
        fail("decision.fallback must declare data_period");
    if (!p["decision"].contains("thresholds") || !p["decision"]["thresholds"].is_object())
        fail("decision.thresholds");
    for (const auto* species : {"proton", "pion"}) {
        const auto& thresholds = p["decision"]["thresholds"];
        if (!thresholds.contains(species) || !thresholds[species].is_number() ||
            !std::isfinite(thresholds[species].get<double>())) fail("decision.thresholds");
    }
}

// Ambiguity must be resolved by the adapter's declared decision rule. This is
// a contract error, not an implicit physical rejection or historical precedence.
inline void ValidateDecision(const Decision& decision) {
    if (decision.proton && decision.pion)
        throw std::invalid_argument("Invalid ML PID decision: ambiguous proton and pion");
    if (decision.fallback != Fallback::None && (decision.proton || decision.pion))
        throw std::invalid_argument("Invalid ML PID decision: historical fallback carries a model decision");
}

inline nlohmann::json PolicyProvenance(const Adapter& adapter) {
    ValidateAdapter(adapter);
    auto policy = adapter.provenance;
    policy["requested"] = "ml";
    policy["algorithm"] = adapter.uses_historical_fallback ? policy["runtime"]["name"] : nlohmann::json("in_memory_callback");
    policy["precedence"] = adapter.uses_historical_fallback ? "exclusive_model_decision_or_data_period" : "adapter_booleans";
    return policy;
}

inline void ValidatePolicyAdapter(const std::string& policy, const Adapter* adapter) {
    if (policy == "ml") {
        if (!adapter) throw std::invalid_argument("ML PID requires an adapter");
        ValidateAdapter(*adapter);
    } else if (adapter) {
        throw std::invalid_argument("ML PID adapter supplied with historical policy: " + policy);
    }
}

}} // namespace graal::pid
#endif
