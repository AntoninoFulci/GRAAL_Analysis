#include <Compression.h>
#include <TDirectory.h>
#include <TFile.h>
#include <TObjString.h>
#include <TTree.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <cstddef>
#include <string>
#include <utility>
#include <unordered_set>

namespace {
TFile* output = nullptr;
TTree* ledger = nullptr;
TTree* callbacks = nullptr;
TTree* regions = nullptr;
TTree* tracks = nullptr;
std::unordered_set<int> track_ids;
struct Birth {
  int track, parent, particle, kind, process, time_available;
  double x, y, z, time;
} birth{};
int region_id = 0;
std::string region_name;
int current_case = 0;
Long64_t origin = -1;
bool event_open = false;
bool closed = false;

struct Callback {
  int kind, track, region, particle, icode, old_region, new_region;
  double charge, deposit, pre_x, pre_y, pre_z, post_x, post_y, post_z, time, native_energy, weight;
} row{};

void check(bool condition, const char* message) {
  if (!condition) {
    std::fprintf(stderr, "FLUKA scoring error: %s (case %d)\n", message, current_case);
    std::abort();
  }
}

void write_ledger(bool completed) {
  closed = completed;
  check(ledger->Fill() >= 0, "ledger write failed");
  event_open = false;
}
}  // namespace

extern "C" {
void graalopen_() {
  check(!output, "duplicate USRICALL");
  output = gDirectory->GetFile();
  check(output && output->IsWritable(), "FlukaROOTOutput file unavailable");
  // Set lossless compression before the scoring trees and lazy native branches.
  output->SetCompressionSettings(ROOT::CompressionSettings(ROOT::RCompressionSetting::EAlgorithm::kZSTD, 1));
  TDirectory::TContext context(output);
  ledger = new TTree("GraalLedger", "One row per FLUKA history");
  callbacks = new TTree("GraalCallbacks", "Unquenched FLUKA scoring callbacks");
  tracks = new TTree("GraalTracks", "Native direct parent and birth evidence");
  regions = new TTree("GraalRegions", "Native FLUKA region names and indices");
  tracks->SetAutoSave(0);
  tracks->Branch("NCase", &current_case, "NCase/I");
  for (const auto& [name, value] : {std::pair{"Track",&birth.track}, {"Parent",&birth.parent},
       {"ParticleID",&birth.particle}, {"BirthKind",&birth.kind}, {"BirthProcess",&birth.process},
       {"BirthTimeAvailable",&birth.time_available}}) tracks->Branch(name, value);
  for (const auto& [name, value] : {std::pair{"BirthX",&birth.x}, {"BirthY",&birth.y},
       {"BirthZ",&birth.z}, {"BirthTime",&birth.time}}) tracks->Branch(name, value);
  regions->SetAutoSave(0);
  regions->Branch("Region", &region_id, "Region/I");
  regions->Branch("Name", &region_name);
  ledger->SetAutoSave(0);
  callbacks->SetAutoSave(0);
  ledger->Branch("NCase", &current_case, "NCase/I");
  ledger->Branch("Origin", &origin, "Origin/L");
  ledger->Branch("Closed", &closed, "Closed/O");
  callbacks->Branch("NCase", &current_case, "NCase/I");
  for (const auto& [name, value] : {std::pair{"Kind",&row.kind}, {"Track",&row.track},
                                  {"Region",&row.region}, {"ParticleID",&row.particle},
                                  {"ICode",&row.icode}, {"OldRegion",&row.old_region}, {"NewRegion",&row.new_region}})
    callbacks->Branch(name, value);
  for (const auto& [name, value] : {std::pair{"Charge",&row.charge}, {"Deposit",&row.deposit},
                                  {"PreX",&row.pre_x}, {"PreY",&row.pre_y}, {"PreZ",&row.pre_z},
                                  {"PostX",&row.post_x}, {"PostY",&row.post_y}, {"PostZ",&row.post_z},
                                  {"Time",&row.time}, {"NativeEnergy",&row.native_energy}, {"Weight",&row.weight}})
    callbacks->Branch(name, value);
}

void graalregion_(const int& id, const char* name, std::size_t length) {
  check(!event_open && id == region_id + 1 && length == 8, "invalid native region inventory");
  region_id = id;
  region_name.assign(name, length);
  const auto last = region_name.find_last_not_of(' ');
  check(last != std::string::npos, "missing native region name");
  region_name.erase(last + 1);
  check(regions->Fill() >= 0, "region write failed");
}

void graalbegin_(const int& ncase, const Long64_t& key) {
  check(ledger && callbacks, "missing USRICALL");
  check(current_case < std::numeric_limits<int>::max() &&
        ncase == current_case + 1 && key >= 0, "invalid history identity");
  if (event_open) write_ledger(false);
  track_ids.clear();
  current_case = ncase;
  origin = key;
  event_open = true;
}

void graalbirth_(const int& track, const int& parent, const int& particle,
                 const int& kind, const int& process, const int& available,
                 const double& x, const double& y, const double& z, const double& time) {
  check(event_open && track > 0 && parent >= 0 && track != parent &&
        (parent == 0 || track_ids.count(parent)) && track_ids.insert(track).second,
        "invalid direct parent or duplicate birth");
  check(kind >= 1 && kind <= 3 && (parent == 0) == (kind == 1) && process == -1 &&
        (available == 0 || available == 1) && time >= 0. && (available || time == 0.),
        "invalid birth availability");
  for (const double value : {x, y, z, time}) check(std::isfinite(value), "nonfinite birth");
  birth = {track, parent, particle, kind, process, available, x, y, z, time};
  check(tracks->Fill() >= 0, "birth write failed");
}

void graalscore_(const int& ncase, const int& kind, const int& track,
                 const int& region, const int& particle, const double& charge,
                 const double& deposit, const double& pre_x, const double& pre_y,
                 const double& pre_z, const double& post_x, const double& post_y,
                 const double& post_z, const double& time,
                 const int& icode, const int& old_region, const int& new_region,
                 const double& native_energy, const double& weight) {
  check(event_open && ncase == current_case, "callback outside active history");
  check(region > 0 && region <= region_id && kind >= 1 && kind <= 5 && deposit >= 0. && time >= 0. &&
        icode >= 0 && old_region > 0 && old_region <= region_id &&
        new_region > 0 && new_region <= region_id && native_energy >= 0. && weight > 0. && track_ids.count(track),
        "invalid native scoring callback");
  for (const double value : {charge, deposit, pre_x, pre_y, pre_z, post_x, post_y, post_z, time, native_energy, weight})
    check(std::isfinite(value), "nonfinite native scoring value");
  row = {kind, track, region, particle, icode, old_region, new_region,
         charge, deposit, pre_x, pre_y, pre_z, post_x, post_y, post_z, time, native_energy, weight};
  check(callbacks->Fill() >= 0, "callback write failed");
}

void graalend_(const int& ncase, const int& status) {
  check(event_open && ncase == current_case, "history end outside active history");
  write_ledger(status == 0);
}

void graalclose_() {
  check(output && current_case > 0, "missing or empty USRICALL output");
  if (event_open) write_ledger(false);
  TDirectory::TContext context(output);
  TObjString schema("graal_fluka_scoring_v2");
  check(ledger->Write() > 0 && callbacks->Write() > 0 && regions->Write() > 0 && tracks->Write() > 0 && schema.Write("GraalScoring") > 0 &&
        !output->TestBit(TFile::kWriteError), "persisting scoring failed");
}
}
