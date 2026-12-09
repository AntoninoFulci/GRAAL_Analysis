#pragma once

// Event-local value bookkeeping. Geant4 object lookup belongs to the callbacks.
#include <cmath>
#include <cstdint>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace truthprovenance {
struct PrimaryKey {
  int vertex = -1, particle = -1;
  explicit operator bool() const { return vertex >= 0 && particle >= 0; }
};
struct TrackRecord {
  // A callback-assigned event-local token survives the zero-ID enqueue window.
  // It is never a pointer, a track ID guess, or a persisted cross-event key.
  std::uint64_t creation_identity = 0;
  int track = 0, parent = -1, pdg = 0;
  std::string creator_process, creation_path;
  double creation_x_mm = 0., creation_y_mm = 0., creation_z_mm = 0., creation_time_ns = 0.;
  std::string creation_status = "unavailable", tracking_status = "created_not_tracked";
};
struct EventRecord {
  int run = -1, event = -1;
  std::string status, reason;
  std::uint64_t created_count = 0, tracked_count = 0, primary_count = 0, mapped_primary_count = 0;
  std::map<int, TrackRecord> tracks;
  std::map<std::pair<int,int>, int> primaries;
};
class Recorder {
public:
  void Begin(int run, int event) {
    if (active) throw std::runtime_error("Unfinished truth provenance event");
    result = EventRecord{}; result.run = run; result.event = event;
    creations.clear(); identities.clear(); reasons.clear(); active = true;
    if (run < 0 || event < 0) reasons.insert("invalid_event_namespace");
  }
  bool Active() const { return active; }
  void AddPrimary(int vertex, int particle) {
    RequireActive();
    if (vertex < 0 || particle < 0 || !result.primaries.emplace(std::make_pair(vertex,particle),-1).second)
      reasons.insert("duplicate_or_invalid_primary_identity");
  }
  void RecordCreated(const TrackRecord& record) {
    RequireActive();
    if (record.creation_identity == 0) {
      reasons.insert("unavailable_creation_identity");
      return;
    }
    auto [position, inserted] = creations.emplace(record.creation_identity, record);
    auto& existing = position->second;
    if (!inserted) {
      if (existing.parent != record.parent || existing.pdg != record.pdg
          || (existing.track > 0 && existing.track != record.track))
        reasons.insert("conflicting_creation_identity");
      // Only a previously unresolved enqueue can acquire a final track ID.
      if (existing.track <= 0 && record.track > 0) existing.track = record.track;
    }
    if (record.track > 0) {
      auto [key, unique] = identities.emplace(record.track, record.creation_identity);
      if (!unique && key->second != record.creation_identity) reasons.insert("duplicate_track_identity");
    }
  }
  void RecordTracked(const TrackRecord& record, PrimaryKey primary = {}) {
    RequireActive();
    const auto key = identities.find(record.track);
    if (record.track <= 0 || key == identities.end() || key->second != record.creation_identity) {
      reasons.insert("tracking_without_created_identity");
      return;
    }
    auto& existing = creations.at(key->second);
    if (existing.parent != record.parent || existing.pdg != record.pdg) reasons.insert("conflicting_track_identity");
    if (existing.tracking_status != "tracked") {
      existing.tracking_status = "tracked";
      // Pre-tracking has initialized geometry and still has the creation point.
      existing.creation_path = record.creation_path;
      existing.creation_status = record.creation_status;
    }
    if (primary) {
      const auto identity = result.primaries.find({primary.vertex,primary.particle});
      if (existing.parent != 0 || identity == result.primaries.end()) reasons.insert("invalid_primary_mapping");
      else if (identity->second != -1 && identity->second != record.track) reasons.insert("conflicting_primary_mapping");
      else {
        for (const auto& [other, track] : result.primaries)
          if (other != identity->first && track == record.track) reasons.insert("duplicate_primary_track");
        identity->second = record.track;
      }
    }
  }
  EventRecord End(bool aborted) {
    RequireActive(); active = false;
    result.created_count = creations.size();
    for (const auto& [token, record] : creations) {
      if (record.track <= 0) { reasons.insert("unavailable_created_track"); continue; }
      result.tracks.emplace(record.track, record);
      if (record.tracking_status == "tracked") ++result.tracked_count;
      else reasons.insert("created_not_tracked");
      if (record.parent < 0) reasons.insert("invalid_parent");
      if (record.creation_status != "recorded" || record.creation_path.empty()
          || !std::isfinite(record.creation_x_mm) || !std::isfinite(record.creation_y_mm)
          || !std::isfinite(record.creation_z_mm) || !std::isfinite(record.creation_time_ns))
        reasons.insert("unavailable_creation_evidence");
    }
    std::set<int> primary_tracks;
    result.primary_count = result.primaries.size();
    if (!result.primary_count) reasons.insert("no_primary");
    for (const auto& [primary, track] : result.primaries) {
      if (track > 0) { ++result.mapped_primary_count; primary_tracks.insert(track); }
      else reasons.insert("unavailable_primary_mapping");
    }
    // Each chain is traversed once. The dictionary is strictly event-local.
    std::set<int> checked;
    for (const auto& [track, record] : result.tracks) {
      std::set<int> chain;
      int current = track;
      while (current > 0 && !checked.count(current)) {
        if (!chain.insert(current).second) { reasons.insert("ancestry_cycle"); break; }
        auto found = result.tracks.find(current);
        if (found == result.tracks.end()) { reasons.insert("missing_parent"); break; }
        if (found->second.parent == 0 && !primary_tracks.count(current)) reasons.insert("unmapped_root");
        current = found->second.parent;
      }
      checked.insert(chain.begin(),chain.end());
    }
    if (aborted) reasons.insert("event_aborted_or_unfinished");
    result.status = aborted ? "aborted" : reasons.empty() ? "complete" : "incomplete";
    for (const auto& reason : reasons) {
      if (!result.reason.empty()) result.reason += ',';
      result.reason += reason;
    }
    return result;
  }
private:
  void RequireActive() const { if (!active) throw std::runtime_error("No active truth provenance event"); }
  bool active = false;
  EventRecord result;
  std::map<std::uint64_t,TrackRecord> creations;
  std::map<int,std::uint64_t> identities;
  std::set<std::string> reasons;
};

// Shared by the real CLI and synthetic option checks.
struct Mode {
  bool enabled = false, seen = false;
  void Parse(const std::string& value) {
    if (seen) throw std::runtime_error("Duplicate --truth-provenance option");
    seen = true;
    if (value != "on" && value != "off") throw std::runtime_error("--truth-provenance must be on or off");
    enabled = value == "on";
  }
  void Validate(bool compact, bool explicit_threads, bool visual) const {
    if (enabled && (compact || explicit_threads || visual))
      throw std::runtime_error("--truth-provenance on requires serial full batch transport");
  }
};
} // namespace truthprovenance
