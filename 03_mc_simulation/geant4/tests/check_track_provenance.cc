// Compiles the real serial callbacks and option gates, but never constructs a
// run manager or executes initialization/BeamOn.
#define main graal_transport_main
#include "../src/transport.cc"
#undef main
#define main legacy_root_writer_main
#include "check_root_output.cc"
#undef main
#define main legacy_ordered_writer_main
#include "check_ordered_transport.cc"
#undef main
#include <cassert>
#include "G4Proton.hh"
#include "G4PionPlus.hh"
#include "G4Gamma.hh"
#include "G4StackManager.hh"
#include <array>
#include <new>
#include <type_traits>

using truthprovenance::TrackRecord;
using truthprovenance::Recorder;

TrackRecord Created(int id, int parent, int pdg, unsigned long long token = 0) {
  TrackRecord record;
  record.track = id;
  record.parent = parent;
  record.pdg = pdg;
  record.creation_identity = token ? token : static_cast<unsigned long long>(id);
  record.creation_path = "/WRLD:1/PASS:2";
  record.creation_status = "recorded";
  record.creator_process = parent ? "hadronic" : "";
  record.creation_x_mm = 1.;
  record.creation_time_ns = 2.;
  return record;
}
void Primary(Recorder& recorder, int track, int particle) {
  auto record = Created(track, 0, 2212);
  recorder.RecordCreated(record);
  recorder.RecordTracked(record, {0, particle});
}
void Passive() {
  Recorder r;
  r.Begin(0, 0);
  r.AddPrimary(0, 0);
  r.AddPrimary(0, 1);
  Primary(r, 10, 0);
  Primary(r, 7, 1);
  auto secondary = Created(20, 10, 211);
  r.RecordCreated(secondary);
  r.RecordTracked(secondary);
  const auto event = r.End(false);
  assert(event.status == "complete" && event.tracks.size() == 3);
  assert(event.created_count == 3 && event.tracked_count == 3);
  assert(event.tracks.at(20).parent == 10 && event.tracks.at(20).pdg == 211);
  assert(event.tracks.at(10).pdg == 2212 && event.tracks.count(7));
  assert(event.primaries.at({0,0}) == 10 && event.primaries.at({0,1}) == 7);
}
void Identical() {
  G4Event event(0);
  auto* vertex = new G4PrimaryVertex;
  auto* first = new G4PrimaryParticle;
  auto* second = new G4PrimaryParticle;
  vertex->SetPrimary(first);
  vertex->SetPrimary(second);
  event.AddPrimaryVertex(vertex);
  PrimaryIdentityLookup lookup;
  lookup.Begin(event);
  auto dynamic_first = new G4DynamicParticle(G4Proton::Definition(),{1.,0.,0.},100.*MeV);
  auto dynamic_second = new G4DynamicParticle(G4Proton::Definition(),{1.,0.,0.},100.*MeV);
  dynamic_first->SetPrimaryParticle(first);
  dynamic_second->SetPrimaryParticle(second);
  G4Track tfirst(dynamic_first, 0., {}), tsecond(dynamic_second, 0., {});
  tfirst.SetTrackID(10);
  tsecond.SetTrackID(7);
  Recorder r;
  r.Begin(0,0);
  r.AddPrimary(0,0);
  r.AddPrimary(0,1);
  auto a = Created(10,0,2212), b = Created(7,0,2212);
  r.RecordCreated(a);
  r.RecordCreated(b);
  r.RecordTracked(b, lookup.Find(tsecond));
  r.RecordTracked(a, lookup.Find(tfirst));
  auto out = r.End(false);
  assert(out.status == "complete");
  assert(out.primaries.at({0,0}) == 10 && out.primaries.at({0,1}) == 7);
  G4Event reused(0);
  reused.AddPrimaryVertex(new G4PrimaryVertex);
  lookup.Begin(reused);
  assert(!lookup.Find(tfirst));
  // A previous event's object cannot map here.
}
void Untracked() {
  Recorder r;
  r.Begin(3,0);
  r.AddPrimary(0,0);
  Primary(r,10,0);
  r.RecordCreated(Created(20,10,211));
  auto out = r.End(false);
  assert(out.status == "incomplete" && out.created_count == 2 && out.tracked_count == 1);
  assert(out.tracks.at(20).tracking_status == "created_not_tracked");
  r.Begin(3,1);
  r.AddPrimary(0,0);
  Primary(r,10,0);
  auto pending = Created(0,10,211,100);
  r.RecordCreated(pending);
  out = r.End(false);
  assert(out.status == "incomplete" && out.created_count == 2 && out.tracks.size() == 1);
  assert(out.reason.find("unavailable_created_track") != std::string::npos);
  r.Begin(3,2);
  r.AddPrimary(0,0);
  Primary(r,10,0);
  r.RecordCreated(pending);
  pending.track=20;
  r.RecordCreated(pending);
  r.RecordTracked(pending);
  out = r.End(false);
  assert(out.status == "complete" && out.created_count == 2);
  r.Begin(3,3);
  r.AddPrimary(0,0);
  Primary(r,10,0);
  out = r.End(true);
  assert(out.status == "aborted");
  r.Begin(3,4);
  r.AddPrimary(0,0);
  out = r.End(false);
  assert(out.status == "incomplete" && out.primaries.at({0,0}) == -1);
}
void Invalid() {
  Recorder r;
  r.Begin(-1,0);r.AddPrimary(0,0);Primary(r,10,0);
  assert(r.End(false).status == "incomplete");
  r.Begin(0,0);
  r.AddPrimary(0,0);
  Primary(r,10,0);
  r.RecordCreated(Created(10,0,2212,90));
  assert(r.End(false).status == "incomplete");
  r.Begin(0,1);
  auto a=Created(20,21,211),b=Created(21,20,211);
  r.RecordCreated(a);r.RecordTracked(a);r.RecordCreated(b);r.RecordTracked(b);
  assert(r.End(false).reason.find("cycle") != std::string::npos);
  r.Begin(1,0);
  a=Created(20,10,211);r.RecordCreated(a);r.RecordTracked(a);
  assert(r.End(false).reason.find("missing_parent") != std::string::npos);
  r.Begin(2,0);
  r.AddPrimary(0,0);
  Primary(r,10,0);
  auto out=r.End(false);
  assert(out.status=="complete" && out.tracks.size()==1);
  // A new file uses a new recorder and cannot substitute the prior dictionary.
  Recorder file2;
  file2.Begin(2,0);file2.RecordCreated(a);file2.RecordTracked(a);
  assert(file2.End(false).status=="incomplete");
  r.Begin(3,0);r.AddPrimary(0,0);r.AddPrimary(0,1);Primary(r,10,0);
  r.RecordTracked(Created(10,0,2212),{0,1});
  assert(r.End(false).status=="incomplete");
}
G4DynamicParticle* Dynamic(const G4ParticleDefinition* definition = G4Proton::Definition()) {
  return new G4DynamicParticle(definition,{1.,0.,0.},100.*MeV);
}
std::array<int,4> StackCounts(bool observe, const std::string& scenario) {
  G4ParticleTable::GetParticleTable()->SetReadiness(true);
  Recorder recorder;
  G4Event event(0);
  ProvenanceCallbacks callbacks(recorder);
  callbacks.Begin(0,event);
  G4StackManager stack;
  auto* track = new G4Track(Dynamic(),0.,{});
  track->SetTrackID(10);
  if (scenario == "waiting") track->SetTrackStatus(fSuspendAndWait);
  if (scenario == "postponed") track->SetTrackStatus(fPostponeToNextEvent);
  if (scenario == "configured_status") stack.SetDefaultClassification(fAlive,fWaiting);
  if (scenario == "configured_particle") stack.SetDefaultClassification(G4Proton::Definition(),fPostpone);
  if (scenario == "configured_kill") stack.SetDefaultClassification(G4Proton::Definition(),fKill);
  if (observe) stack.SetUserStackingAction(new ProvenanceStackingAction(callbacks));
  stack.PushOneTrack(track);
  return {stack.GetNUrgentTrack(),stack.GetNWaitingTrack(),stack.GetNPostponedTrack(),stack.GetNTotalTrack()};
}
void NativeClassification(const std::string& scenario) {
  const auto native = StackCounts(false,scenario);
  const auto observed = StackCounts(true,scenario);
  assert(observed == native);
  if (scenario == "urgent") assert(native[0] == 1);
  if (scenario == "waiting" || scenario == "configured_status") assert(native[1] == 1);
  if (scenario == "postponed" || scenario == "configured_particle") assert(native[2] == 1);
  if (scenario == "configured_kill") assert(native[3] == 0);
}
void DeletedSecondaryAddressReuse() {
  G4ParticleTable::GetParticleTable()->SetReadiness(true);
  Recorder recorder;
  G4Event event(0);
  auto* vertex = new G4PrimaryVertex;
  auto* first = new G4PrimaryParticle;
  auto* second = new G4PrimaryParticle;
  vertex->SetPrimary(first);
  vertex->SetPrimary(second);
  event.AddPrimaryVertex(vertex);
  ProvenanceCallbacks callbacks(recorder);
  callbacks.Begin(0,event);
  auto tracking = std::make_unique<G4TrackingManager>();
  auto* action = new ProvenanceTrackingAction(callbacks);
  tracking->SetUserAction(action);
  auto* first_dynamic = Dynamic();
  first_dynamic->SetPrimaryParticle(first);
  G4Track first_parent(first_dynamic,0.,{});
  first_parent.SetTrackID(10);
  first_parent.SetTrackStatus(fKillTrackAndSecondaries);
  callbacks.Enqueued(first_parent);
  callbacks.Tracked(first_parent,"/WRLD:1/PASS:2");

  std::aligned_storage_t<sizeof(G4Track),alignof(G4Track)> storage;
  auto* child = ::new (&storage) G4Track(Dynamic(G4Gamma::Definition()),3.,{});
  child->SetParentID(10);
  tracking->GimmeSecondaries()->push_back(child);
  action->PostUserTrackingAction(&first_parent);
  // Match EventManager's deletion branch after Post without running transport.
  tracking->GimmeSecondaries()->clear();
  child->~G4Track();

  auto* second_dynamic = Dynamic();
  second_dynamic->SetPrimaryParticle(second);
  G4Track second_parent(second_dynamic,0.,{});
  second_parent.SetTrackID(11);
  second_parent.SetTrackStatus(fStopAndKill);
  callbacks.Enqueued(second_parent);
  callbacks.Tracked(second_parent,"/WRLD:1/PASS:2");
  child = ::new (&storage) G4Track(Dynamic(G4PionPlus::Definition()),9.,{});
  child->SetParentID(11);
  tracking->GimmeSecondaries()->push_back(child);
  action->PostUserTrackingAction(&second_parent);
  child->SetTrackID(20);
  callbacks.Enqueued(*child);
  callbacks.Tracked(*child,"/WRLD:1/PASS:2");
  const auto output = recorder.End(false);
  assert(output.created_count == 4);
  assert(output.tracked_count == 3 && output.mapped_primary_count == 2);
  assert(output.tracks.size() == 3);
  assert(output.tracks.at(20).parent == 11 && output.tracks.at(20).pdg == 211);
  assert(output.tracks.at(20).creation_time_ns == 9.);
  assert(output.status == "incomplete");
  assert(output.reason.find("unavailable_created_track") != std::string::npos);
  assert(output.reason.find("conflicting") == std::string::npos);
  tracking->GimmeSecondaries()->clear();
  child->~G4Track();
}
void ExpectRejected(std::vector<std::string> values, const std::string& reason) {
  std::vector<char*> argv;
  for (auto& value : values) argv.push_back(value.data());
  std::ostringstream errors;
  auto* previous = std::cerr.rdbuf(errors.rdbuf());
  const int code = graal_transport_main(static_cast<int>(argv.size()),argv.data());
  std::cerr.rdbuf(previous);
  assert(code == 1);
  assert(errors.str().find(reason) != std::string::npos);
}
void Options() {
  const std::vector<std::pair<std::vector<std::string>,std::string>> rejected{
    {{"--truth-provenance","bad"}, "must be on or off"},
    {{"--truth-provenance","on","--truth-provenance","off"}, "Duplicate --truth-provenance"},
    {{"--truth-provenance","on","--storage","compact"}, "requires serial full batch"},
    {{"--truth-provenance","on","--threads","1"}, "requires serial full batch"},
    {{"--truth-provenance"}, "Malformed or misplaced --truth-provenance"}};
  for (const auto& [options, reason] : rejected) {
    std::vector<std::string> values{"graal_g4","missing.gdml","missing.mac","missing-output"};
    values.insert(values.end(),options.begin(),options.end());
    ExpectRejected(values,reason);
  }
  ExpectRejected({"graal_g4","missing.gdml","--vis","missing.mac","--truth-provenance","on"},
                 "requires serial full batch");
  // Off and omitted modes reach the ordinary input validation unchanged.
  ExpectRejected({"graal_g4","missing.gdml","missing.mac","missing-output"}, "GDML file not found");
  ExpectRejected({"graal_g4","missing.gdml","missing.mac","missing-output","--truth-provenance","off"},
                 "GDML file not found");
  ExpectRejected({"graal_g4","missing.gdml","missing.mac","missing-output","--truth-provenance","off",
                  "--storage","compact"}, "GDML file not found");
}
void Tables(const std::filesystem::path& path) {
  RootOutput output(path);
  TruthProvenanceOutput tables(output);
  Recorder r;r.Begin(4,0);r.AddPrimary(0,0);Primary(r,10,0);
  r.RecordCreated(Created(20,10,211));tables.Write(r.End(false));
  r.Begin(4,1);r.AddPrimary(0,0);tables.Write(r.End(true));
  output.Finish("{}");
}
void MaterialPolicy(int argc, char** argv) {
  assert(argc >= 4);
  assert(G4RunManager::GetRunManager() == nullptr);
  std::ostringstream before, after;
  G4Random::saveFullState(before);
  if (std::string(argv[2]) == "resolver") {
    assert(argc == 5);
    PeriodConditions hydrogen(argv[3]), deuterium(argv[4]);
    assert(ResolveTargetMaterial("",nullptr) == "D");
    assert(ResolveTargetMaterial("",&hydrogen) == "P");
    assert(ResolveTargetMaterial("",&deuterium) == "D");
    assert(ResolveTargetMaterial("hydrogen",nullptr) == "P");
    assert(ResolveTargetMaterial("deuterium",nullptr) == "D");
    assert(ResolveTargetMaterial("hydrogen",&hydrogen) == "P");
    assert(ResolveTargetMaterial("deuterium",&deuterium) == "D");
    for (const auto& pair : {std::make_pair("deuterium",&hydrogen),std::make_pair("hydrogen",&deuterium),
                             std::make_pair("x",static_cast<PeriodConditions*>(nullptr))}) {
      bool rejected = false;
      try { ResolveTargetMaterial(pair.first,pair.second); }
      catch (const std::runtime_error&) { rejected = true; }
      assert(rejected);
    }
  } else {
    std::vector<std::string> values{"graal_g4"};
    for (int i = 3; i < argc; ++i) values.emplace_back(argv[i]);
    ExpectRejected(values,argv[2]);
  }
  G4Random::saveFullState(after);
  assert(before.str() == after.str());
  assert(G4RunManager::GetRunManager() == nullptr);
}
int main(int argc,char** argv) {
  if(argc<2)return 2;
  const std::string test=argv[1];
  if(test=="material_policy") { MaterialPolicy(argc,argv); return 0; }
  if(test=="native_classification" && argc==3) { NativeClassification(argv[2]); return 0; }
  if(test=="deleted_secondary_reuse") { DeletedSecondaryAddressReuse(); return 0; }
  if(test=="legacy_root_writer") return legacy_root_writer_main(argc-1,argv+1);
  if(test=="legacy_ordered_writer") return legacy_ordered_writer_main(argc-1,argv+1);
  if(test=="passive")Passive();else if(test=="identical")Identical();
  else if(test=="untracked")Untracked();else if(test=="invalid")Invalid();
  else if(test=="options")Options();else if(test=="tables" && argc==3)Tables(argv[2]);else return 2;
  return 0;
}
