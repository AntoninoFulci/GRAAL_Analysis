// Diagnostic transport through the preserved geometry, not a GRAAL event producer.
#include "FTFP_BERT_HP.hh"
#include "G4EmParameters.hh"
#include "G4EmStandardPhysics_option4.hh"
#include "G4Event.hh"
#include "G4GDMLParser.hh"
#include "G4GeneralParticleSource.hh"
#include "G4HEPEvtInterface.hh"
#include "G4PrimaryParticle.hh"
#include "G4PrimaryVertex.hh"
#include "G4LogicalVolume.hh"
#include "G4Run.hh"
#include "G4RunManager.hh"
#ifdef G4MULTITHREADED
#include "G4MTRunManager.hh"
#endif
#include "G4VUserActionInitialization.hh"
#include "G4Step.hh"
#include "G4SystemOfUnits.hh"
#include "G4UImanager.hh"
#include "G4UserEventAction.hh"
#include "G4UserRunAction.hh"
#include "G4UserSteppingAction.hh"
#include "G4UserStackingAction.hh"
#include "G4StackManager.hh"
#include "G4UserTrackingAction.hh"
#include "G4TrackingManager.hh"
#include "G4VUserDetectorConstruction.hh"
#include "G4VUserPrimaryGeneratorAction.hh"
#include "G4Version.hh"
#include "Randomize.hh"
#include "TransportMaterials.hh"
#include "PeriodConditions.hh"
#include "DetectorHits.hh"
#include "RootReplay.hh"
#include "OrderedTransport.hh"
#include "TROOT.h"
#include "TMD5.h"
#include "G4PhysicalVolumeStore.hh"
#include "G4Tubs.hh"
#ifdef GRAAL_WITH_QT
#include "G4UIExecutive.hh"
#include "G4VisExecutive.hh"
#endif
#include <filesystem>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <map>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <cstdlib>

namespace fs = std::filesystem;

class PhysicsWithAtomicCuts final : public FTFP_BERT_HP {
public:
  void ConstructProcess() override {
    FTFP_BERT_HP::ConstructProcess();
    // RadioactiveDecayPhysics sets this flag during process construction.
    // Set it afterwards, before the atomic deexcitation module reads it.
    G4EmParameters::Instance()->SetDeexcitationIgnoreCut(false);
  }
};

// A target material declaration does not opt into period vertex sampling or seeds.
std::string ResolveTargetMaterial(const std::string& declared, const PeriodConditions* conditions) {
  if (declared.empty()) return conditions ? conditions->material : "D";
  if (declared != "hydrogen" && declared != "deuterium")
    throw std::runtime_error("--target-material must be hydrogen or deuterium");
  const std::string material = declared == "hydrogen" ? "P" : "D";
  if (conditions && material != conditions->material)
    throw std::runtime_error("--target-material conflicts with --conditions");
  return material;
}

class Detector final : public G4VUserDetectorConstruction {
public:
  Detector(const std::string& input, RootOutput* output, const PeriodConditions* conditions, bool compact = false, bool truth_provenance = false,
           const std::string& declared_target_material = {}) {
    parser.SetOverlapCheck(false); // The converter performs the sampled audit.
    parser.Read(input, false);     // Local GDML: no network schema lookup.
    std::ostringstream materials;
    ApplyTransportMaterials(parser, output ? &materials : nullptr,
                            ResolveTargetMaterial(declared_target_material,conditions));
    if (output) output->Metadata("materials", materials.str());
    if (conditions) {
      unsigned found = 0;
      for (const auto& [volume, auxiliary] : *parser.GetAuxMap())
        for (const auto& item : auxiliary)
          if (item.type == "geant3_volume" && item.value == "CIBM") {
            auto* tube = dynamic_cast<G4Tubs*>(volume->GetSolid());
            if (!tube || std::abs(2*tube->GetZHalfLength()/mm-conditions->length) > 1.e-6
                || std::abs(2*tube->GetOuterRadius()/mm-conditions->diameter) > 1.e-6)
              throw std::runtime_error("Period conditions do not match target solid");
            for (auto* placement : *G4PhysicalVolumeStore::GetInstance())
              if (placement->GetLogicalVolume() == volume) {
                ++found;
                const auto position = placement->GetTranslation();
                if (placement->GetMotherLogical() != parser.GetWorldVolume()->GetLogicalVolume()
                    || placement->GetRotation() || std::abs(position.x()) > 1.e-6*mm
                    || std::abs(position.y()) > 1.e-6*mm
                    || std::abs(position.z()/mm-conditions->center) > 1.e-6)
                  throw std::runtime_error("Period conditions do not match target placement");
              }
          }
      if (found != 1) throw std::runtime_error("Period conditions require one target placement");
    }
    for (const auto& [volume, auxiliary] : *parser.GetAuxMap()) {
      for (const auto& item : auxiliary) {
        if (item.type == "geant3_volume" && item.value == "BGO") bgo.insert(volume);
        if (item.type == "geant3_world_copy")
          parser.GetWorldVolume()->SetCopyNo(std::stoi(item.value));
      }
    }
    if (bgo.empty()) throw std::runtime_error("GDML has no GRAAL BGO metadata");
    if (output) hits = std::make_unique<DetectorHits>(parser, *output, compact, truth_provenance);
  }
  G4VPhysicalVolume* Construct() override { return parser.GetWorldVolume(); }
  bool IsBgo(const G4LogicalVolume* volume) const { return bgo.count(volume) != 0; }
  DetectorHits* Hits() const { return hits.get(); }
  std::unique_ptr<DetectorHits> WorkerHits(RootOutput& output, bool compact) const {
    return std::make_unique<DetectorHits>(parser, output, compact);
  }
private:
  G4GDMLParser parser;
  std::set<const G4LogicalVolume*> bgo;
  std::unique_ptr<DetectorHits> hits;
};

class Primary final : public G4VUserPrimaryGeneratorAction {
public:
  explicit Primary(const fs::path& input, PeriodConditions* period, const rootreplay::Input* root = nullptr)
      : conditions(period), root_replay(root) {
    if (root_replay) return;
    if (input.empty()) source = std::make_unique<G4GeneralParticleSource>();
    else replay = std::make_unique<G4HEPEvtInterface>(input.string().c_str(), 0);
  }
  void GeneratePrimaries(G4Event* event) override {
    if (root_replay) {
      if (G4RunManager::GetRunManager()->GetCurrentRun()->GetRunID() != 0
          || event->GetEventID() < 0 || std::size_t(event->GetEventID()) >= root_replay->events().size())
        throw std::runtime_error("ROOT replay event outside validated run zero");
      auto vertex = std::make_unique<G4PrimaryVertex>(G4ThreeVector(), 0.);
      for (const auto& p : root_replay->events().at(event->GetEventID()).primaries) {
        auto primary = std::make_unique<G4PrimaryParticle>(p.pdg);
        primary->SetMass(p.mass * GeV);
        primary->SetMomentum(p.px * GeV, p.py * GeV, p.pz * GeV);
        vertex->SetPrimary(primary.release());
      }
      event->AddPrimaryVertex(vertex.release());
    }
    else if (replay) replay->GeneratePrimaryVertex(event);
    else source->GeneratePrimaryVertex(event);
    if (conditions) conditions->Apply(event, G4RunManager::GetRunManager()->GetCurrentRun()->GetRunID());
  }
private:
  std::unique_ptr<G4GeneralParticleSource> source;
  std::unique_ptr<G4HEPEvtInterface> replay;
  PeriodConditions* conditions;
  const rootreplay::Input* root_replay;
};

// Object lookup is scoped to the actual G4Event and never uses kinematics or
// an assumed primary ordering of track IDs.
class PrimaryIdentityLookup {
public:
  void Begin(const G4Event& event) {
    primaries.clear();
    for (int i = 0; i < event.GetNumberOfPrimaryVertex(); ++i) {
      const auto* vertex = event.GetPrimaryVertex(i);
      for (int j = 0; j < vertex->GetNumberOfParticle(); ++j)
        primaries.emplace(vertex->GetPrimary(j),truthprovenance::PrimaryKey{i,j});
    }
  }
  truthprovenance::PrimaryKey Find(const G4Track& track) const {
    const auto* actual = track.GetDynamicParticle()->GetPrimaryParticle();
    const auto found = primaries.find(actual);
    return found == primaries.end() ? truthprovenance::PrimaryKey{} : found->second;
  }
private:
  std::map<const G4PrimaryParticle*,truthprovenance::PrimaryKey> primaries;
};

class ProvenanceCallbacks {
public:
  explicit ProvenanceCallbacks(truthprovenance::Recorder& value) : recorder(value) {}
  void Begin(int run, const G4Event& event) {
    recorder.Begin(run,event.GetEventID());
    primary_lookup.Begin(event);
    pending.clear(); identities.clear(); next_creation = 0;
    for (int i = 0; i < event.GetNumberOfPrimaryVertex(); ++i)
      for (int j = 0; j < event.GetPrimaryVertex(i)->GetNumberOfParticle(); ++j)
        recorder.AddPrimary(i,j);
  }
  void Enqueued(const G4Track& track) {
    // Suspended tracks can return to the stack with their established identity.
    if (track.GetTrackID() > 0 && identities.count(track.GetTrackID())) return;
    auto pending_track = pending.find(&track);
    const auto token = pending_track == pending.end() ? ++next_creation : pending_track->second;
    auto record = Created(track,token);
    recorder.RecordCreated(record);
    if (track.GetTrackID() > 0) {
      identities.emplace(track.GetTrackID(),token);
      if (pending_track != pending.end()) pending.erase(pending_track);
    } else pending.emplace(&track,token);
  }
  void Tracked(const G4Track& track, const std::string& creation_path) {
    const auto found = identities.find(track.GetTrackID());
    auto record = Created(track,found == identities.end() ? 0 : found->second);
    // On the first tracking callback the touchable is initialized by Geant4.
    // Resumed tracks retain the earlier creation evidence in the value recorder.
    record.creation_path = creation_path;
    record.creation_status = record.creation_path.empty() ? "unavailable" : "recorded";
    recorder.RecordTracked(record,primary_lookup.Find(track));
  }
  void SecondaryDiscarded(const G4Track& secondary) {
    // The value census survives deletion, but its pre-enqueue address must not.
    pending.erase(&secondary);
  }
  void SecondaryCreated(const G4Track& secondary, int parent) {
    if (pending.count(&secondary)) return;
    const auto token = ++next_creation;
    pending.emplace(&secondary,token);
    auto record = Created(secondary,token);
    record.parent = parent;
    recorder.RecordCreated(record);
  }
private:
  static truthprovenance::TrackRecord Created(const G4Track& track, std::uint64_t token) {
    truthprovenance::TrackRecord record;
    record.creation_identity = token;
    record.track = track.GetTrackID(); record.parent = track.GetParentID();
    record.pdg = track.GetDefinition()->GetPDGEncoding();
    const auto* creator = track.GetCreatorProcess();
    record.creator_process = creator ? std::string(creator->GetProcessName()) : "";
    record.creation_x_mm = track.GetPosition().x()/mm;
    record.creation_y_mm = track.GetPosition().y()/mm;
    record.creation_z_mm = track.GetPosition().z()/mm;
    record.creation_time_ns = track.GetGlobalTime()/ns;
    return record;
  }
  truthprovenance::Recorder& recorder;
  PrimaryIdentityLookup primary_lookup;
  std::uint64_t next_creation = 0;
  // Pointers live only across the pre-enqueue window. Positive-ID enqueue and
  // the known pre-enqueue deletion disposition both retire the bridge.
  std::map<const G4Track*,std::uint64_t> pending;
  std::map<int,std::uint64_t> identities;
};
class ProvenanceStackingAction final : public G4UserStackingAction {
public:
  explicit ProvenanceStackingAction(ProvenanceCallbacks& value) : callbacks(value) {}
  G4ClassificationOfNewTrack ClassifyNewTrack(const G4Track* track) override {
    callbacks.Enqueued(*track);
    return stackManager->GetDefaultClassification();
  }
private:
  ProvenanceCallbacks& callbacks;
};
class ProvenanceTrackingAction final : public G4UserTrackingAction {
public:
  explicit ProvenanceTrackingAction(ProvenanceCallbacks& value, const DetectorHits* output = nullptr)
      : callbacks(value), hits(output) {}
  void PreUserTrackingAction(const G4Track* track) override {
    callbacks.Tracked(*track,hits ? hits->TruthPath(track->GetTouchable()) : std::string{});
  }
  void PostUserTrackingAction(const G4Track* track) override {
    for (const auto* secondary : *fpTrackingManager->GimmeSecondaries()) {
      callbacks.SecondaryCreated(*secondary,track->GetTrackID());
      // EventManager deletes this vector without enqueueing in this disposition.
      if (track->GetTrackStatus() == fKillTrackAndSecondaries)
        callbacks.SecondaryDiscarded(*secondary);
    }
  }
private:
  ProvenanceCallbacks& callbacks;
  const DetectorHits* hits;
};

// Validate our flat final-state subset before handing it to Geant4's reader.
int CountPrimaries(const fs::path& path) {
  std::ifstream input(path);
  if (!input) throw std::runtime_error("Cannot read HEPEvt input");
  std::string line, extra;
  int events = 0;
  while (std::getline(input, line)) {
    std::istringstream count(line);
    int particles;
    if (!(count >> particles) || (count >> extra) || particles < 2 || particles > 9)
      throw std::runtime_error("Invalid HEPEvt particle count (expected proton and 1..8 photons)");
    for (int i = 0; i < particles; ++i) {
      if (!std::getline(input, line)) throw std::runtime_error("Truncated HEPEvt event");
      std::istringstream record(line);
      int status, pdg, first, last;
      double px, py, pz, mass;
      if (!(record >> status >> pdg >> first >> last >> px >> py >> pz >> mass)
          || (record >> extra) || status != 1 || first != 0 || last != 0
          || pdg != (i == 0 ? 2212 : 22)
          || !std::isfinite(px) || !std::isfinite(py) || !std::isfinite(pz) || !std::isfinite(mass)
          || std::abs(mass - (i == 0 ? 0.938272 : 0.)) > 1.e-9
          || (i != 0 && px == 0 && py == 0 && pz == 0)
          || std::hypot(px, py, pz) > 10.)
        throw std::runtime_error("Invalid HEPEvt final-state particle (GeV, proton then photons required)");
    }
    if (events == std::numeric_limits<int>::max()) throw std::runtime_error("Too many HEPEvt events");
    ++events;
  }
  if (!input.eof() || events == 0) throw std::runtime_error("Empty or unreadable HEPEvt input");
  return events;
}

struct CrystalScore { double energy = 0, first_time = 0; };
struct Scores {
  double total = 0, bgo = 0;
  unsigned long steps = 0, events = 0, aborted = 0;
  unsigned long attempted = 0, hit_steps = 0, all_hit_steps = 0;
  int run = 0, event = 0;
  RootTable *ledger = nullptr, *hits = nullptr;
  std::map<int, CrystalScore> crystals;
};

class EventAction final : public G4UserEventAction {
public:
  EventAction(Scores& value, const Detector& geometry, DetectorHits* local = nullptr,
              ProvenanceCallbacks* provenance = nullptr)
      : scores(value), hits(local ? local : geometry.Hits()), truth(provenance) {}
  void BeginOfEventAction(const G4Event* event) override {
    scores.total = scores.bgo = 0;
    scores.steps = 0;
    scores.crystals.clear();
    scores.hit_steps = 0;
    scores.run = G4RunManager::GetRunManager()->GetCurrentRun()->GetRunID();
    scores.event = event->GetEventID();
    ++scores.attempted;
    if (truth) truth->Begin(scores.run,*event);
    if (hits) {
      hits->BeginEvent();
      hits->Primaries(event, scores.run);
    }
  }
  void EndOfEventAction(const G4Event* event) override {
    if (truth) hits->EndTruth(event->IsAborted());
    if (hits) hits->EndEvent(scores.run, event->GetEventID());
    if (event->IsAborted()) ++scores.aborted;
    else ++scores.events;
    if (scores.ledger) {
      scores.ledger->Fill({scores.run, event->GetEventID(), scores.total/MeV, scores.bgo/MeV,
                          ULong64_t{scores.steps}, int(event->IsAborted()), ULong64_t{scores.hit_steps}});
      for (const auto& [crystal, hit] : scores.crystals)
        scores.hits->Fill({scores.run, event->GetEventID(), crystal, hit.energy/MeV, hit.first_time/ns});
    }
  }
private:
  Scores& scores;
  DetectorHits* hits;
  ProvenanceCallbacks* truth;
};

class StepAction final : public G4UserSteppingAction {
public:
  StepAction(Scores& value, const Detector& geometry, DetectorHits* local = nullptr)
      : scores(value), detector(geometry), hits(local ? local : geometry.Hits()) {}
  void UserSteppingAction(const G4Step* step) override {
    ++scores.steps;
    const auto deposit = step->GetTotalEnergyDeposit();
    scores.total += deposit;
    if (hits && hits->Record(step, scores.run, scores.event)) {
      ++scores.hit_steps;
      ++scores.all_hit_steps;
    }
    const auto* volume = step->GetPreStepPoint()->GetPhysicalVolume();
    if (volume && detector.IsBgo(volume->GetLogicalVolume()) && deposit > 0) {
      scores.bgo += deposit;
      const auto* point = step->GetPreStepPoint();
      const int crystal = point->GetTouchableHandle()->GetCopyNumber();
      if (crystal < 1 || crystal > 480) throw std::runtime_error("Invalid BGO crystal copy number");
      auto& hit = scores.crystals[crystal];
      const double time = point->GetGlobalTime();
      if (hit.energy == 0 || time < hit.first_time) hit.first_time = time;
      hit.energy += deposit;
    }
  }
private:
  Scores& scores;
  const Detector& detector;
  DetectorHits* hits;
};

#include "TransportActions.hh"

class RunAction final : public G4UserRunAction {
public:
  explicit RunAction(RootOutput* data, const PeriodConditions* period)
      : output(data), conditions(period) {}
  void BeginOfRunAction(const G4Run* run) override {
    if (conditions) {
      const long seed = conditions->seed + run->GetRunID();
      if (seed > 2147483647) throw std::runtime_error("Period run seed exceeds supported range");
      // A macro's /random/setSeeds must not silently override period provenance.
      G4Random::setTheSeed(seed);
    }
    if (output) {
      std::ostringstream state;
      G4Random::saveFullState(state);
      output->Metadata("random_state_run_" + std::to_string(run->GetRunID()), state.str());
    }
  }
private:
  RootOutput* output;

  const PeriodConditions* conditions;
};

std::string ReadText(const fs::path& path) {
  std::ifstream input(path);
  if (!input) throw std::runtime_error("Cannot read input metadata");
  std::ostringstream text;
  text << input.rdbuf();
  if (input.bad()) throw std::runtime_error("Failed reading input metadata");
  return text.str();
}

std::string InputDigest(const fs::path& path) {
  std::unique_ptr<TMD5> digest(TMD5::FileChecksum(path.string().c_str()));
  if (!digest) throw std::runtime_error("Cannot hash transport input");
  return digest->AsString();
}

int main(int argc, char** argv) {
  try {
    std::unique_ptr<PeriodConditions> conditions;
    std::string conditions_path;
    std::string target_material_option;
    std::string atomic_cuts;
    bool compact = false, storage_seen = false;
    truthprovenance::Mode truth_mode;
    int threads = 0; // Absent option preserves the historical serial stream.
    bool threads_seen = false;
    // Trailing options may appear in either order; duplicate options fail closed.
    while (argc >= 3) {
      const std::string option = argv[argc-2];
      if (option == "--atomic-cuts") {
        if (!atomic_cuts.empty()) throw std::runtime_error("Duplicate --atomic-cuts option");
        atomic_cuts = argv[argc-1];
        if (atomic_cuts != "reference" && atomic_cuts != "apply")
          throw std::runtime_error("--atomic-cuts must be reference or apply");
      } else if (option == "--target-material") {
        if (!target_material_option.empty()) throw std::runtime_error("Duplicate --target-material option");
        target_material_option = argv[argc-1];
        // Validate immediately, including an explicitly empty argument.
        if (target_material_option.empty())
          throw std::runtime_error("--target-material must be hydrogen or deuterium");
        ResolveTargetMaterial(target_material_option,nullptr);
      } else if (option == "--truth-provenance") {
        truth_mode.Parse(argv[argc-1]);
      } else if (option == "--threads") {
        if (threads_seen) throw std::runtime_error("Duplicate --threads option");
        threads_seen = true;
        const std::string value = argv[argc-1];
        if (value.empty() || value.find_first_not_of("0123456789") != std::string::npos
            || value.size() > 10 || std::stoll(value) < 1 || std::stoll(value) > 2147483647)
          throw std::runtime_error("--threads must be a positive integer <= 2147483647");
        threads = std::stoi(value);
      } else if (option == "--conditions") {
        if (conditions) throw std::runtime_error("Duplicate --conditions option");
        conditions_path = argv[argc-1];
        conditions = std::make_unique<PeriodConditions>(conditions_path);
      } else if (option == "--storage") {
        if (storage_seen) throw std::runtime_error("Duplicate --storage option");
        storage_seen = true;
        const std::string mode = argv[argc-1];
        if (mode != "full" && mode != "compact") throw std::runtime_error("Storage mode must be full or compact");
        compact = mode == "compact";
      } else break;
      argc -= 2;
    }
    for (int i = 1; i < argc; ++i)
      if (std::string(argv[i]).rfind("--truth-provenance",0) == 0)
        throw std::runtime_error("Malformed or misplaced --truth-provenance option");
    for (int i = 1; i < argc; ++i)
      if (std::string(argv[i]).rfind("--target-material",0) == 0)
        throw std::runtime_error("Malformed or misplaced --target-material option");
    for (int i = 1; i < argc; ++i)
      if (std::string(argv[i]).rfind("--atomic-cuts",0) == 0)
        throw std::runtime_error("Malformed or misplaced --atomic-cuts option");
    const std::string target_material = ResolveTargetMaterial(target_material_option,conditions.get());
    const bool prospective_visual = argc >= 3 && std::string(argv[2]) == "--vis";
    truth_mode.Validate(compact,threads_seen,prospective_visual);
    const bool root_mode = argc == 5 && std::string(argv[2]) == "--root-events";
    const bool replay = root_mode || (argc == 5 && std::string(argv[2]) == "--hepevt");
    if (!atomic_cuts.empty() && !replay) throw std::runtime_error("--atomic-cuts requires replay");
    if (replay && atomic_cuts.empty())
      atomic_cuts = target_material == "P" ? "apply" : "reference";
    if (threads_seen && !root_mode) throw std::runtime_error("--threads requires ROOT replay");
    if (threads_seen && std::getenv("G4FORCENUMBEROFTHREADS"))
      throw std::runtime_error("Unset G4FORCENUMBEROFTHREADS; use explicit --threads");
#ifndef G4MULTITHREADED
    if (threads_seen) throw std::runtime_error("--threads requires a multithread-capable Geant4 build");
#endif
    if (argc != 4 && !replay)
      throw std::runtime_error("Usage: graal_g4 geometry.gdml macro.mac NEW_OUTPUT_DIR\n"
                               "   or: graal_g4 geometry.gdml --vis vis.mac\n"
                               "   or: graal_g4 geometry.gdml --hepevt primaries.dat NEW_OUTPUT_DIR\n"
                               "   or: graal_g4 geometry.gdml --root-events truth.root NEW_OUTPUT_DIR --conditions period.dat\n"
                               "Batch option: --truth-provenance on|off (default off, on requires serial/full)\n"
                               "Target option: --target-material hydrogen|deuterium (default from conditions or deuterium)\n"
                               "Replay option: --atomic-cuts reference|apply (hydrogen default apply; deuterium default reference)");
    const bool visual = !replay && std::string(argv[2]) == "--vis";
    if (storage_seen && visual) throw std::runtime_error("Storage option requires batch transport");
    if (conditions && visual) throw std::runtime_error("Period conditions require batch transport");
    if (conditions && replay && conditions->material != "P")
      throw std::runtime_error("Free-proton replay cannot represent a deuterium period");
    if (root_mode && !conditions)
      throw std::runtime_error("ROOT replay requires hydrogen period conditions");
    const fs::path macro = fs::absolute(argv[visual || replay ? 3 : 2]);
    if (!fs::is_regular_file(argv[1])) throw std::runtime_error("GDML file not found");
    if (!fs::is_regular_file(macro)) throw std::runtime_error("Primary input or macro file not found");
#ifndef GRAAL_WITH_QT
    if (visual) throw std::runtime_error("Rebuild with -DGRAAL_WITH_QT=ON for --vis");
#endif
    Scores scores;
    std::unique_ptr<RootOutput> data;
    fs::path output;
    const auto input_digest = InputDigest(macro);
    int expected_events = 0;
    std::unique_ptr<rootreplay::Input> root_events;
    if (root_mode) {
      root_events = std::make_unique<rootreplay::Input>(macro);
      expected_events = static_cast<int>(root_events->events().size());
      if (InputDigest(macro) != input_digest)
        throw std::runtime_error("ROOT truth input changed during preflight");
    }
    if (!visual) {
      output = fs::absolute(argv[replay ? 4 : 3]);
      if (!fs::create_directory(output)) throw std::runtime_error("Output exists; refusing overwrite");
      data = std::make_unique<RootOutput>(output);
      data->Metadata("input_source", macro.string());
      data->Metadata("input_md5", input_digest);
      if (!target_material_option.empty())
        data->Metadata("target_material_policy", "{\"declared\":\"" + target_material_option
          + "\",\"effective\":\"" + (target_material == "P" ? "hydrogen" : "deuterium")
          + "\",\"source\":\"explicit_cli\"}");
      // The launcher retains the authoritative SHA-256 truth provenance separately.
      if (replay && !root_mode) expected_events = CountPrimaries(macro);
      else if (!replay) data->Metadata("input_macro", ReadText(macro));
      auto& vertices = BookScores(*data, scores);
      if (conditions) {
        data->Metadata("conditions", ReadText(conditions_path));
        conditions->SetVertices(vertices);
      }
    }
    std::cerr << "DIAGNOSTIC ONLY: " << (conditions ? "period target geometry; " : target_material == "P" ? "declared hydrogen geometry; " : "frozen GRAAL_26 deuterium geometry; ")
              << "runtime material "
                 "policy diagnostic_materials_v1; response and acceptance are not validated.\n";
    G4Random::setTheSeed(conditions ? conditions->seed : 20261026);
    std::unique_ptr<ProvenanceCallbacks> provenance;
    std::unique_ptr<OrderedTransport> ordered;
    std::unique_ptr<G4RunManager> manager;
#ifdef G4MULTITHREADED
    if (threads_seen) {
      ROOT::EnableThreadSafety();
      auto mt = std::make_unique<G4MTRunManager>();
      mt->SetNumberOfThreads(threads);
      if (mt->GetNumberOfThreads() != threads) throw std::runtime_error("Effective MT thread count differs");
      mt->SetEventModulo(1);
      G4MTRunManager::SetSeedOncePerCommunication(0);
      ordered = std::make_unique<OrderedTransport>(*data, expected_events);
      ordered->compact = compact;
      manager = std::move(mt);
      std::ostringstream state;
      G4Random::saveFullState(state);
      data->Metadata("random_state_run_0", state.str());
    } else
#endif
      manager = std::make_unique<G4RunManager>();
    auto* detector = new Detector(argv[1], data.get(), conditions.get(), compact, truth_mode.enabled, target_material_option);
    manager->SetUserInitialization(detector);
    auto* physics = atomic_cuts == "apply" ? new PhysicsWithAtomicCuts : new FTFP_BERT_HP;
    physics->ReplacePhysics(new G4EmStandardPhysics_option4);
    physics->SetDefaultCutValue(0.1 * mm);
    physics->SetCutValue(0., "proton");
    manager->SetUserInitialization(physics);
    if (ordered) manager->SetUserInitialization(
        new ParallelActions(*detector, *conditions, *root_events, *ordered, compact));
    else {
      manager->SetUserAction(new Primary(replay ? macro : fs::path{}, conditions.get(), root_events.get()));
      manager->SetUserAction(new RunAction(data.get(), conditions.get()));
      if (truth_mode.enabled) {
        provenance = std::make_unique<ProvenanceCallbacks>(*detector->Hits()->Truth());
        manager->SetUserAction(new ProvenanceStackingAction(*provenance));
        manager->SetUserAction(new ProvenanceTrackingAction(*provenance,detector->Hits()));
      }
      manager->SetUserAction(new EventAction(scores, *detector, nullptr, provenance.get()));
      manager->SetUserAction(new StepAction(scores, *detector));
    }
    auto* ui = G4UImanager::GetUIpointer();
#ifdef GRAAL_WITH_QT
    if (visual) {
      // Only pass the application name to Qt, not our batch arguments.
      G4UIExecutive session(1, argv, "Qt");
      manager->Initialize();
      G4VisExecutive vis;
      vis.Initialize();
      ui->ExecuteMacroFile(macro.string().c_str());
      if (ui->GetLastReturnCode() != 0) throw std::runtime_error("Visualization macro failed");
      session.SessionStart();
      return 0;
    }
#endif
    if (replay) {
      manager->Initialize();
      manager->BeamOn(expected_events);
      if (ordered) {
        ordered->Finish();
        scores.events = ordered->next - ordered->aborts;
        scores.attempted = ordered->next;
        scores.aborted = ordered->aborts;
        scores.all_hit_steps = ordered->total.sensitive;
      }
      if (scores.events != static_cast<unsigned long>(expected_events))
        throw std::runtime_error("Replay event count mismatch");
    } else {
      ui->ExecuteMacroFile(macro.string().c_str());
      if (ui->GetLastReturnCode() != 0) throw std::runtime_error("Transport macro failed");
    }
    if (scores.events == 0 || scores.aborted != 0)
      throw std::runtime_error("No completed events or aborted events; diagnostic run failed");
    if (InputDigest(macro) != input_digest) throw std::runtime_error("Transport input changed during execution");
    const auto* em = G4EmParameters::Instance();
    if (replay && (em->DeexcitationIgnoreCut() != (atomic_cuts != "apply") || !em->Fluo() || !em->Auger()))
      throw std::runtime_error("Effective atomic deexcitation differs from requested replay physics");
    std::ostringstream summary;
    summary << std::setprecision(17)
            << "{\"status\":\"diagnostic_transport_only\",\"physics_list\":\"FTFP_BERT_HP_EMZ\","
            << "\"geant4_version\":" << std::quoted(std::string(G4Version))
            << ",\"execution_mode\":\"" << (ordered ? "multithreaded" : "serial") << '\"'
            << ",\"threads\":" << (ordered ? threads : 1)
            << ",\"event_modulo\":" << (ordered ? 1 : 0)
            << ",\"random_engine\":" << std::quoted(G4Random::getTheEngine()->name())
            << ",\"events\":" << scores.events << ",\"aborted\":" << scores.aborted
            << ",\"attempted_events\":" << scores.attempted
            << ",\"hit_schema_version\":" << (compact ? 3 : 2)
            << ",\"storage_mode\":\"" << (compact ? "compact" : "full") << '\"'
            << ",\"stored_detector_steps\":" << (ordered ? ordered->total.stored : detector->Hits()->StoredCount())
            << ",\"output_format\":\"ROOT_TTree\",\"compression\":\"ZSTD_5\",\"detector_steps\":" << scores.all_hit_steps
            << ",\"cylinder_context_schema\":1,\"cylinder_context_rows\":" << (ordered ? ordered->total.cylinder : detector->Hits()->CylinderContextCount())
            << ",\"all_callbacks\":" << (ordered ? ordered->total.callbacks : detector->Hits()->CallbackCount())
            << ",\"passive_callbacks\":" << (ordered ? ordered->total.passive : detector->Hits()->PassiveCount())
            << ",\"hit_policy\":\"" << (compact ? "compact_response_inputs_v1" : "all_steps_in_sensitive_volumes_no_response_cuts") << '\"'
            << ",\"source_mode\":\"" << (root_mode ? "root_replay" : replay ? "hepevt" : "gps") << '"'
            << ",\"em_range_cut_mm\":" << physics->GetCutValue("gamma") / mm
            << ",\"deexcitation_ignore_cut\":" << (em->DeexcitationIgnoreCut() ? "true" : "false")
            << ",\"fluorescence_enabled\":" << (em->Fluo() ? "true" : "false")
            << ",\"auger_enabled\":" << (em->Auger() ? "true" : "false")
            << ",\"electron_range_cut_mm\":" << physics->GetCutValue("e-") / mm
            << ",\"positron_range_cut_mm\":" << physics->GetCutValue("e+") / mm
            << ",\"proton_range_cut_mm\":" << physics->GetCutValue("proton") / mm
            << ",\"materials\":\"diagnostic_materials_v1\",\"target\":\""
            << (target_material == "P" ? "hydrogen" : "deuterium") << '"';
    if (root_mode) summary << ",\"input_source\":" << std::quoted(macro.string())
                           << ",\"input_md5\":" << std::quoted(input_digest)
                           << ",\"replay_input_path\":" << std::quoted(macro.string())
                           << ",\"replay_input_md5\":" << std::quoted(input_digest);
    if (conditions) summary << ",\"period\":" << std::quoted(conditions->period)
                            << ",\"seed\":" << conditions->seed
                            << ",\"run_seed_policy\":\"" << (ordered ? "geant4_mt_per_event" : "base_seed_plus_run_id") << '\"'
                            << ",\"vertex_policy\":\"observed_xy_conditioned_on_nominal_cell_radius; independent_uniform_z\"";
    summary << "}\n";
    data->Finish(summary.str());
    std::cout << "DIAGNOSTIC_TRANSPORT_COMPLETE events=" << scores.events << '\n';
    return 0;
  } catch (const std::exception& error) {
    std::cerr << "ERROR: " << error.what() << '\n';
    return 1;
  }
}
