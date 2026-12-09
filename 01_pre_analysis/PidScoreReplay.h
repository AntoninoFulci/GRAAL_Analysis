#ifndef GRAAL_PID_SCORE_REPLAY_H
#define GRAAL_PID_SCORE_REPLAY_H

#include "PidBoundary.h"
#include <array>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <vector>

namespace graal { namespace pid {

// Small, dependency-free SHA-256 for the ephemeral spool. No ROOT dependency:
// the same decoder and identity checks can be exercised in an ordinary C++ test.
class ReplaySha256 {
    std::array<std::uint32_t, 8> h{{0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
                                   0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19}};
    std::array<unsigned char, 64> buffer{};
    std::uint64_t size = 0;
    std::size_t used = 0;
    static std::uint32_t R(std::uint32_t x, unsigned n) { return (x >> n) | (x << (32 - n)); }
    void Block(const unsigned char* p) {
        static const std::uint32_t k[] = {
            0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
            0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
            0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
            0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
            0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
            0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
            0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
            0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
        std::uint32_t w[64];
        for (int i = 0; i < 16; ++i)
            w[i] = (std::uint32_t(p[4*i]) << 24) | (std::uint32_t(p[4*i+1]) << 16) |
                   (std::uint32_t(p[4*i+2]) << 8) | p[4*i+3];
        for (int i = 16; i < 64; ++i) {
            const auto a = w[i-15], b = w[i-2];
            w[i] = w[i-16] + (R(a,7)^R(a,18)^(a>>3)) + w[i-7] + (R(b,17)^R(b,19)^(b>>10));
        }
        auto a=h[0], b=h[1], c=h[2], d=h[3], e=h[4], f=h[5], g=h[6], z=h[7];
        for (int i = 0; i < 64; ++i) {
            const auto t1=z+(R(e,6)^R(e,11)^R(e,25))+((e&f)^((~e)&g))+k[i]+w[i];
            const auto t2=(R(a,2)^R(a,13)^R(a,22))+((a&b)^(a&c)^(b&c));
            z=g; g=f; f=e; e=d+t1; d=c; c=b; b=a; a=t1+t2;
        }
        h[0]+=a; h[1]+=b; h[2]+=c; h[3]+=d; h[4]+=e; h[5]+=f; h[6]+=g; h[7]+=z;
    }
public:
    void Update(const unsigned char* p, std::size_t n) {
        size += n;
        while (n--) {
            buffer[used++] = *p++;
            if (used == 64) { Block(buffer.data()); used = 0; }
        }
    }
    std::string Finish() {
        const auto bits = size * 8;
        buffer[used++] = 0x80;
        if (used > 56) { while (used < 64) buffer[used++] = 0; Block(buffer.data()); used = 0; }
        while (used < 56) buffer[used++] = 0;
        for (int i=7; i>=0; --i) buffer[used++] = static_cast<unsigned char>(bits >> (8*i));
        Block(buffer.data());
        std::ostringstream result; result << std::hex << std::setfill('0');
        for (auto v : h) result << std::setw(8) << v;
        return result.str();
    }
};

class ScoreReplayPid {
    static constexpr std::size_t HeaderBytes = 120, RecordBytes = 49;
    std::ifstream stream;
    std::string source_file;
    nlohmann::json policy;
    Detector detector;
    int source_run;
    std::uint64_t count = 0, consumed = 0;

    static std::uint64_t U(const unsigned char* p, unsigned n) {
        std::uint64_t v=0;
        for (unsigned i=0; i<n; ++i) v |= std::uint64_t(p[i]) << (8*i);
        return v;
    }
    static std::string Hex(const unsigned char* p, unsigned n) {
        std::ostringstream s; s << std::hex << std::setfill('0');
        for (unsigned i=0; i<n; ++i) s << std::setw(2) << unsigned(p[i]);
        return s.str();
    }
    static float F(const unsigned char* p) {
        const std::uint32_t bits = static_cast<std::uint32_t>(U(p,4));
        float value; std::memcpy(&value, &bits, 4); return value;
    }
    static double D(const unsigned char* p) {
        const auto bits = U(p,8); double value; std::memcpy(&value, &bits, 8); return value;
    }
    static bool Same(float a, float b) { return a == b || (std::isnan(a) && std::isnan(b)); }
    static void Require(bool ok, const char* message) {
        if (!ok) throw std::runtime_error(std::string("PID score replay: ") + message);
    }
    unsigned Disposition(const Candidate& c) const {
        for (const auto& region : policy.at("domain").at("regions")) {
            if (region.at("type_or_association").get<int>() != c.type_or_association) continue;
            const std::array<float,3> values = detector == Detector::Central
                ? std::array<float,3>{{c.energy,c.dedx,c.tof}} : std::array<float,3>{{c.dedx,c.tof,0}};
            for (std::size_t i=0; i<policy.at("features").size(); ++i)
                if (!std::isfinite(values[i])) return 3;
            for (std::size_t i=0; i<policy.at("features").size(); ++i) {
                const auto name = policy.at("features").at(i).at("name").get<std::string>();
                const auto& bounds = region.at("feature_ranges").at(name);
                if (bounds.is_null() || values[i] < bounds.at(0).get<double>() ||
                    values[i] > bounds.at(1).get<double>()) return 1;
            }
            return 0;
        }
        return 1;
    }
    Decision Classify(const Candidate& c) {
        Require(c.detector == detector && c.source_file == source_file && c.run == source_run,
                "source, run or detector identity differs");
        Require(consumed < count, "missing record for candidate");
        std::array<unsigned char,RecordBytes> r{};
        Require(bool(stream.read(reinterpret_cast<char*>(r.data()), r.size())), "truncated record");
        Require(c.source_entry >= 0 && U(r.data(),8) == static_cast<std::uint64_t>(c.source_entry) &&
                U(r.data()+8,4) == static_cast<std::uint32_t>(c.run) &&
                U(r.data()+12,4) == static_cast<std::uint32_t>(c.index) &&
                U(r.data()+16,4) == static_cast<std::uint32_t>(c.type_or_association),
                "entry, run, original slot or region differs");
        const std::array<float,5> values{{c.energy,c.dedx,c.tof,c.theta,c.phi}};
        for (std::size_t i=0; i<values.size(); ++i)
            Require(Same(values[i],F(r.data()+20+4*i)), "raw float32 signal differs");
        ++consumed;
        const auto status = unsigned(r[48]); const double proton = D(r.data()+40);
        Require(status == Disposition(c), "domain disposition differs");
        if (status) {
            Require(std::isnan(proton), "fallback record carries a model score");
            return {false,false,proton,proton,status==1 ? Fallback::UnsupportedDomain : Fallback::InvalidSignal};
        }
        Require(std::isfinite(proton) && proton >= 0 && proton <= 1, "invalid model score");
        const double pion = 1-proton;
        const bool p = proton >= policy.at("decision").at("thresholds").at("proton").get<double>();
        const bool pi = pion >= policy.at("decision").at("thresholds").at("pion").get<double>();
        if (proton == .5 || p == pi) return {false,false,proton,pion,Fallback::AmbiguousScore};
        return {p,pi,proton,pion,Fallback::None};
    }
public:
    ScoreReplayPid(const std::string& path, const std::string& source, const std::string& source_sha256,
                   const std::string& deployment_sha256, const std::string& data_sha256,
                   nlohmann::json descriptor, Detector kind, int run)
        : stream(path,std::ios::binary), source_file(source), policy(std::move(descriptor)), detector(kind), source_run(run) {
        static_assert(sizeof(float)==4 && sizeof(double)==8 && std::numeric_limits<float>::is_iec559 &&
                      std::numeric_limits<double>::is_iec559, "replay requires IEEE-754 float32/64");
        Require(bool(stream), "cannot open spool");
        std::array<unsigned char,HeaderBytes> h{};
        Require(bool(stream.read(reinterpret_cast<char*>(h.data()),h.size())), "truncated header");
        Require(std::memcmp(h.data(),"GRAALPR1",8)==0 && U(h.data()+8,4)==1 && U(h.data()+12,4)==RecordBytes,
                "incompatible version or record schema");
        count=U(h.data()+16,8);
        Require(Hex(h.data()+24,32)==source_sha256 && Hex(h.data()+56,32)==deployment_sha256 &&
                Hex(h.data()+88,32)==data_sha256, "source, deployment or data hash differs");
        ReplaySha256 hash; std::array<unsigned char,65536> bytes{}; std::uint64_t size=0;
        while (stream.read(reinterpret_cast<char*>(bytes.data()),bytes.size()) || stream.gcount()) {
            const auto n=static_cast<std::size_t>(stream.gcount()); hash.Update(bytes.data(),n); size+=n;
        }
        Require(stream.eof() && count<=std::numeric_limits<std::uint64_t>::max()/RecordBytes &&
                size==count*RecordBytes && hash.Finish()==data_sha256, "truncated, extra or altered spool data");
        stream.clear(); stream.seekg(HeaderBytes);
        const std::vector<std::string> expected = detector==Detector::Central
            ? std::vector<std::string>{"energy","dedx","tof"} : std::vector<std::string>{"dedx","tof"};
        std::vector<std::string> observed;
        for (const auto& f : policy.at("features")) observed.push_back(f.at("name").get<std::string>());
        Require(observed==expected && policy.at("runtime").at("name")=="python_batch_score_replay",
                "incompatible feature order or runtime");
        ValidateAdapter(AsAdapter());
    }
    Adapter AsAdapter() {
        return {[this](const Candidate& c) { return Classify(c); },policy,true};
    }
    void Finish() {
        Require(consumed==count && stream.peek()==std::char_traits<char>::eof(), "unconsumed spool records");
    }
};

}} // namespace graal::pid
#endif
