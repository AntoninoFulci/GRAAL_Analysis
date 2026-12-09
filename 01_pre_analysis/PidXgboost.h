#ifndef GRAAL_PID_XGBOOST_H
#define GRAAL_PID_XGBOOST_H

#include "PidBoundary.h"

#include <TSystem.h>

#include <array>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <map>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace graal { namespace pid {

// The XGBoost 3.2.0 wheel does not ship c_api.h. Bind the public C ABI
// from the checked library in the isolated ROOT worker.
class XgboostApi {
    std::string library;

    template <class Function>
    Function Bind(const char* name) const {
        auto symbol = gSystem->DynFindSymbol(library.c_str(), name);
        if (!symbol) throw std::runtime_error(std::string("Missing XGBoost C API symbol: ") + name);
        return reinterpret_cast<Function>(symbol);
    }

public:
    using Size = std::uint64_t;
    using Handle = void*;

    explicit XgboostApi(const std::string& path) : library(path) {
        if (gSystem->Load(library.c_str()) < 0)
            throw std::runtime_error("Cannot load the checked XGBoost runtime: " + library);
        int major = 0, minor = 0, patch = 0;
        Bind<void (*)(int*, int*, int*)>("XGBoostVersion")(&major, &minor, &patch);
        if (major != 3 || minor != 2 || patch != 0)
            throw std::runtime_error("ML PID requires XGBoost C API 3.2.0");
        last_error = Bind<decltype(last_error)>("XGBGetLastError");
        create = Bind<decltype(create)>("XGBoosterCreate");
        free = Bind<decltype(free)>("XGBoosterFree");
        load_model = Bind<decltype(load_model)>("XGBoosterLoadModelFromBuffer");
        set_param = Bind<decltype(set_param)>("XGBoosterSetParam");
        get_num_feature = Bind<decltype(get_num_feature)>("XGBoosterGetNumFeature");
        get_feature_info = Bind<decltype(get_feature_info)>("XGBoosterGetStrFeatureInfo");
        get_rounds = Bind<decltype(get_rounds)>("XGBoosterBoostedRounds");
        save_config = Bind<decltype(save_config)>("XGBoosterSaveJsonConfig");
        predict_dense = Bind<decltype(predict_dense)>("XGBoosterPredictFromDense");
    }

    void Require(int result, const char* operation) const {
        if (result) throw std::runtime_error(std::string("XGBoost ") + operation + ": " + last_error());
    }

    const char* (*last_error)();
    int (*create)(Handle const*, Size, Handle*);
    int (*free)(Handle);
    int (*load_model)(Handle, const void*, Size);
    int (*set_param)(Handle, const char*, const char*);
    int (*get_num_feature)(Handle, Size*);
    int (*get_feature_info)(Handle, const char*, Size*, const char***);
    int (*get_rounds)(Handle, int*);
    int (*save_config)(Handle, Size*, const char**);
    int (*predict_dense)(Handle, const char*, const char*, Handle, const Size**, Size*, const float**);
};

class XgboostPid {
    struct BoosterDeleter {
        const XgboostApi& api;
        void operator()(XgboostApi::Handle handle) const { api.free(handle); }
    };
    struct Region {
        std::array<std::optional<std::pair<double, double>>, 3> bounds;
        bool missing_tof = false;
    };

    const XgboostApi& api;
    std::unique_ptr<void, BoosterDeleter> booster;
    nlohmann::json policy;
    Detector detector;
    int source_run;
    std::vector<std::string> features;
    std::map<int, Region> regions;
    double proton_threshold, pion_threshold;
    std::string prediction_config;

    static Decision Historical(Fallback reason, double proton = std::numeric_limits<double>::quiet_NaN(),
                               double pion = std::numeric_limits<double>::quiet_NaN()) {
        return {false, false, proton, pion, reason};
    }

    void ValidateBooster(int iteration_end) const {
        XgboostApi::Size nfeatures = 0, nnames = 0, length = 0;
        const char** names = nullptr;
        const char* configuration = nullptr;
        int rounds = 0;
        api.Require(api.get_num_feature(booster.get(), &nfeatures), "read feature count");
        api.Require(api.get_feature_info(booster.get(), "feature_name", &nnames, &names),
                    "read feature names");
        if (nfeatures != features.size() || nnames != features.size() || !names)
            throw std::invalid_argument("Frozen PID booster feature count or names differ");
        for (std::size_t i = 0; i < features.size(); ++i)
            if (!names[i] || features[i] != names[i])
                throw std::invalid_argument("Frozen PID booster feature order differs");
        api.Require(api.get_rounds(booster.get(), &rounds), "read booster rounds");
        if (iteration_end <= 0 || iteration_end > rounds)
            throw std::invalid_argument("Frozen PID iteration_end exceeds booster rounds");
        api.Require(api.save_config(booster.get(), &length, &configuration), "read booster configuration");
        const auto learner = nlohmann::json::parse(configuration).at("learner");
        const auto& params = learner.at("generic_param");
        const auto& model = learner.at("learner_model_param");
        const auto& training = learner.at("learner_train_param");
        if (params.at("device") != "cpu" || params.at("nthread") != "1" ||
            model.at("num_class") != "0" || model.at("num_target") != "1" ||
            training.at("booster") != "gbtree" || training.at("objective") != "binary:logistic")
            throw std::invalid_argument("Frozen PID booster requires one-thread CPU binary:logistic gbtree");
    }

    Decision Classify(const Candidate& candidate) const {
        if (candidate.detector != detector)
            throw std::invalid_argument("PID adapter invoked for the wrong detector");
        const auto region = regions.find(candidate.type_or_association);
        if (candidate.run != source_run || !source_run || region == regions.end())
            return Historical(Fallback::UnsupportedDomain);
        const bool central = detector == Detector::Central;
        const std::array<float, 3> values = central
            ? std::array<float, 3>{candidate.energy, candidate.dedx, candidate.tof}
            : std::array<float, 3>{candidate.dedx, candidate.tof, 0};
        for (std::size_t i = 0; i < features.size(); ++i) {
            const auto value = values[i];
            if (!std::isfinite(value)) {
                if (!central || i != 2 || !std::isnan(value))
                    return Historical(Fallback::InvalidSignal);
                if (!region->second.missing_tof)
                    return Historical(Fallback::UnsupportedDomain);
                continue;
            }
            const auto& bounds = region->second.bounds[i];
            if (!bounds || value < bounds->first || value > bounds->second)
                return Historical(Fallback::UnsupportedDomain);
        }

        char dense[160];
        std::snprintf(dense, sizeof(dense),
                      "{\"data\":[%llu,false],\"shape\":[1,%zu],\"typestr\":\"<f4\",\"version\":3}",
                      static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(values.data())),
                      features.size());
        XgboostApi::Size dimensions = 0;
        const XgboostApi::Size* shape = nullptr;
        const float* scores = nullptr;
        api.Require(api.predict_dense(booster.get(), dense, prediction_config.c_str(), nullptr,
                                       &shape, &dimensions, &scores), "predict charged PID");
        if (dimensions != 2 || !shape || shape[0] != 1 || shape[1] != 1 || !scores)
            throw std::runtime_error("Frozen PID booster returned incompatible score shape");
        const double proton = scores[0];
        if (!std::isfinite(proton) || proton < 0. || proton > 1.)
            throw std::runtime_error("Frozen PID booster returned invalid probability");
        const double pion = 1. - proton;
        const bool pass_proton = proton >= proton_threshold;
        const bool pass_pion = pion >= pion_threshold;
        if (proton == 0.5 || pass_proton == pass_pion)
            return Historical(Fallback::AmbiguousScore, proton, pion);
        return {pass_proton, pass_pion, proton, pion};
    }

public:
    XgboostPid(const XgboostApi& runtime, const std::string& model_file, nlohmann::json descriptor,
               Detector kind, int supported_source_run)
        : api(runtime), booster(nullptr, BoosterDeleter{runtime}), policy(std::move(descriptor)),
          detector(kind), source_run(supported_source_run),
          proton_threshold(policy.at("decision").at("thresholds").at("proton").get<double>()),
          pion_threshold(policy.at("decision").at("thresholds").at("pion").get<double>()) {
        for (const auto& feature : policy.at("features"))
            features.push_back(feature.at("name").get<std::string>());
        const std::vector<std::string> expected = detector == Detector::Central
            ? std::vector<std::string>{"energy", "dedx", "tof"} : std::vector<std::string>{"dedx", "tof"};
        if (features != expected)
            throw std::invalid_argument("Frozen PID descriptor has an unsupported feature order");
        const auto iteration_end = policy.at("runtime").at("config").at("iteration_end").get<int>();
        prediction_config = "{\"type\":0,\"iteration_begin\":0,\"iteration_end\":" +
            std::to_string(iteration_end) + ",\"strict_shape\":true,\"cache_id\":0,\"missing\":NaN}";
        for (const auto& declaration : policy.at("domain").at("regions")) {
            Region region;
            for (std::size_t i = 0; i < features.size(); ++i) {
                const auto& limits = declaration.at("feature_ranges").at(features[i]);
                if (!limits.is_null())
                    region.bounds[i] = std::make_pair(limits.at(0).get<double>(), limits.at(1).get<double>());
            }
            for (const auto& missing : declaration.at("allowed_missing_features"))
                if (missing == nlohmann::json::array({"tof"})) region.missing_tof = true;
            regions.emplace(declaration.at("type_or_association").get<int>(), region);
        }
        std::ifstream stream(model_file, std::ios::binary);
        const std::string bytes((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
        if (!stream || bytes.empty())
            throw std::runtime_error("Cannot read checked PID model snapshot: " + model_file);
        XgboostApi::Handle handle = nullptr;
        api.Require(api.create(nullptr, 0, &handle), "create booster");
        booster.reset(handle);
        api.Require(api.load_model(booster.get(), bytes.data(), bytes.size()), "load frozen booster");
        api.Require(api.set_param(booster.get(), "device", "cpu"), "pin CPU");
        api.Require(api.set_param(booster.get(), "nthread", "1"), "pin one thread");
        ValidateBooster(iteration_end);
    }

    Adapter AsAdapter() const {
        return {[this](const Candidate& candidate) { return Classify(candidate); }, policy, true};
    }
};

}} // namespace graal::pid
#endif
