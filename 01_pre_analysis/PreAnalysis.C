#define PreAnalysis_cxx

#include "PreAnalysis.h"
#include "CutManager.h"
#include "RawTrackContract.h"
#include "LegacyForwardPid.h"

#include <TCanvas.h>
#include <TH2.h>
#include <TStyle.h>
#include <TParameter.h>
#include <TObjString.h>
#include <TNamed.h>
#include <TChainElement.h>
#include <nlohmann/json.hpp>

#include <iostream>
#include <string>
#include <utility>
#include <vector>
#include <stdexcept>
#include <filesystem>
#include <map>
#include <memory>
#include <tuple>
#include <Math/Vector4D.h>

#include <TList.h>
#include <TSystem.h>
#include <TSystemDirectory.h>
#include <TSystemFile.h>

using std::pair;
using std::string;
using std::vector;

namespace {
// Check the embedded producer identity, including for empty or untagged files.
// Run numbers identify acquisition conditions, not whether events are simulated.
bool UseLegacyPid(TChain* chain, const std::string& requested, const std::string& mc_policy) {
   if (requested != "auto" && requested != "data_period" && requested != mc_policy && requested != "ml")
      throw std::invalid_argument("Unknown PID policy: " + requested);
   int kind = -1;
   TIter next(chain->GetListOfFiles());
   while (auto* element = dynamic_cast<TChainElement*>(next())) {
      std::unique_ptr<TFile> source(TFile::Open(element->GetTitle(), "READ"));
      if (!source || source->IsZombie())
         throw std::runtime_error("Cannot inspect h70 producer identity");
      bool is_mc = false;
      if (auto* marker = source->Get("metadata")) {
         auto* text = dynamic_cast<TObjString*>(marker);
         if (!text) throw std::runtime_error("Invalid h70 producer metadata");
         const auto metadata = nlohmann::json::parse(text->GetString().Data());
         if (!metadata.is_object()) throw std::runtime_error("Invalid h70 producer metadata");
         is_mc = metadata.value("mode", std::string()) == "measured_h70_diagnostic";
      }
      if (kind != -1 && kind != static_cast<int>(is_mc))
         throw std::runtime_error("Mixed data and MC h70 inputs are not supported");
      kind = is_mc;
   }
   if (requested == mc_policy && kind != 1)
      throw std::runtime_error("Legacy MC PID requires Geant4 h70 producer metadata");
   return requested == mc_policy || (requested == "auto" && kind == 1);
}

void CheckMlSchema(TTree* tree, bool central, bool forward) {
   if (!tree) throw std::runtime_error("Missing h70 tree for ML PID");
   struct Field { const char* name; const char* type; const char* count; };
   const auto check = [&](const Field& f) {
      auto* leaf = tree->GetLeaf(f.name);
      if (!leaf || std::string(leaf->GetTypeName()) != f.type || leaf->GetLenStatic() != 1 ||
          std::string(leaf->GetLeafCount() ? leaf->GetLeafCount()->GetName() : "") != f.count)
         throw std::runtime_error(std::string("Missing/incompatible ML PID branch: ") + f.name);
   };
   check({"Idrun", "UInt_t", ""});
   if (central) {
      check({"Nass_3", "Int_t", ""});
      check({"Itipo_track", "Int_t", "Nass_3"});
      for (const auto* name : {"Eclusc_track", "Dedx_track", "T_bar_track", "Thet_centr_track", "Phi_centr_track"})
         check({name, "Float_t", "Nass_3"});
   }
   if (forward) {
      check({"Nparf", "Int_t", ""});
      check({"N_traf", "Int_t", ""});
      check({"Index_trf", "UChar_t", "Nparf"});
      check({"Iass_trf", "UChar_t", "N_traf"});
      for (const auto* name : {"Tof_trf", "De_trf", "Theta_trf", "Phi_trf"})
         check({name, "Float_t", "Nparf"});
   }
}

void PreflightMlSchema(TChain* chain, bool central, bool forward) {
   if (!central && !forward) return;
   TIter next(chain->GetListOfFiles());
   while (auto* element = dynamic_cast<TChainElement*>(next())) {
      std::unique_ptr<TFile> source(TFile::Open(element->GetTitle(), "READ"));
      if (!source || source->IsZombie()) throw std::runtime_error("Cannot inspect ML h70 schema");
      CheckMlSchema(dynamic_cast<TTree*>(source->Get("h70")), central, forward);
   }
   // A direct Loop call may have used EnableOnly without the new timing signal.
   // Enable all populated Candidate signals after validating each source schema.
   if (central)
      for (const auto* name : {"Idrun", "Nass_3", "Itipo_track", "Eclusc_track", "Dedx_track", "T_bar_track", "Thet_centr_track", "Phi_centr_track"})
         chain->SetBranchStatus(name, 1);
   if (forward)
      for (const auto* name : {"Idrun", "Nparf", "N_traf", "Index_trf", "Iass_trf", "Tof_trf", "De_trf", "Theta_trf", "Phi_trf"})
         chain->SetBranchStatus(name, 1);
}

class PidDecisionAudit {
   struct Counts {
      Long64_t candidates = 0, proton = 0, pion = 0;
      Long64_t unsupported = 0, ambiguous = 0, invalid = 0;
   };
   std::map<std::tuple<graal::pid::Detector, int, int>, Counts> counts;

public:
   bool UseModel(const graal::pid::Adapter* adapter, graal::pid::Detector detector,
                 int run, int region, const graal::pid::Decision& decision) {
      if (!adapter) return false;
      graal::pid::ValidateDecision(decision);
      using graal::pid::Fallback;
      if (!adapter->uses_historical_fallback) {
         if (decision.fallback != Fallback::None)
            throw std::invalid_argument("ML PID adapter did not declare historical fallback");
         return true;
      }
      auto& row = counts[{detector, run, region}];
      ++row.candidates;
      switch (decision.fallback) {
      case Fallback::None:
         if (decision.proton) ++row.proton;
         else if (decision.pion) ++row.pion;
         else throw std::invalid_argument("Hybrid PID decision must classify or fall back");
         return true;
      case Fallback::UnsupportedDomain: ++row.unsupported; return false;
      case Fallback::AmbiguousScore: ++row.ambiguous; return false;
      case Fallback::InvalidSignal: ++row.invalid; return false;
      }
      throw std::invalid_argument("Unknown historical PID fallback reason");
   }

   nlohmann::json Records() const {
      auto rows = nlohmann::json::array();
      for (const auto& [key, value] : counts) {
         const auto& [detector, run, region] = key;
         rows.push_back({{"detector", detector == graal::pid::Detector::Central ? "central" : "forward"},
                         {"run", run}, {"type_or_association", region}, {"candidates", value.candidates},
                         {"ml_proton", value.proton}, {"ml_pion", value.pion},
                         {"fallback_unsupported_domain", value.unsupported},
                         {"fallback_ambiguous_score", value.ambiguous},
                         {"fallback_invalid_signal", value.invalid}});
      }
      return rows;
   }
};

}

void PreAnalysis::Loop(std::string output_file, const std::string& forward_pid_policy,
                       const std::string& mc_cut_directory, const std::string& central_pid_policy,
                       const graal::pid::Adapter* central_ml, const graal::pid::Adapter* forward_ml) {

   graal::pid::ValidatePolicyAdapter(central_pid_policy, central_ml);
   graal::pid::ValidatePolicyAdapter(forward_pid_policy, forward_ml);
   PreflightMlSchema(h70chain, central_ml != nullptr, forward_ml != nullptr);
   const bool central_needs_contours = !central_ml || central_ml->uses_historical_fallback;
   const bool forward_needs_contours = !forward_ml || forward_ml->uses_historical_fallback;
   PidDecisionAudit pid_audit;

   const bool use_mc_pid = UseLegacyPid(h70chain, forward_pid_policy, "legacy_mc_etadeu_ow");
   const bool use_central_mc_pid = UseLegacyPid(h70chain, central_pid_policy, "legacy_mc_etadeu_bgo");
   std::unique_ptr<graal::legacy_pid::ForwardPid> mc_pid;
   std::unique_ptr<graal::legacy_pid::CentralPid> central_mc_pid;
   std::string resolved_mc_cut_directory;
   if (use_mc_pid || use_central_mc_pid) {
      resolved_mc_cut_directory = mc_cut_directory.empty()
         ? (std::filesystem::path(__FILE__).parent_path().parent_path() /
            "data/mc_pid/etadeu_v1").string()
         : mc_cut_directory;
      if (use_mc_pid)
         mc_pid = std::make_unique<graal::legacy_pid::ForwardPid>(resolved_mc_cut_directory);
      if (use_central_mc_pid)
         central_mc_pid = std::make_unique<graal::legacy_pid::CentralPid>(resolved_mc_cut_directory);
   }


   double RMP    = 0.9382720813;
   double RMN    = 0.939485;
   double RMD = 1.877;
   double CLIGHT = 29979245800.; //! cm/sec
   double DIST_WALL;
   int Polarization;
   int RunNumber;
   float tagger_strip;
   std::string raw_source_file;
   Long64_t raw_source_entry;
   vector<int> raw_itipo_track;
   vector<unsigned char> raw_index_trf, raw_iass_trf;

   // Create output file and tree
   TFile *dati = new TFile(output_file.c_str(), "RECREATE");
   TTree *output_tree = new TTree("h80", "Graal data Analysis");

 
   ROOT::Math::PxPyPzEVector beam;
   vector<ROOT::Math::PxPyPzEVector> gammas;
   vector<ROOT::Math::PxPyPzEVector> neutrons;
   vector<ROOT::Math::PxPyPzEVector> protons;
   vector<ROOT::Math::PxPyPzEVector> deuterons;

   // Gamma Angles (Forward neutral tracks identified as photons)
   vector<double> gamma_theta;
   vector<double> gamma_phi;
   
   // Pion Angles (Central and Forward)
   vector<double> pions_theta;
   vector<double> pions_phi;
   
   // Deuteron Angles (Forward)
   vector<double> deuterons_theta;
   vector<double> deuterons_phi;

   // charged (Forward)
   vector<double> fcharged_theta;
   vector<double> fcharged_phi;
   vector<double> fcharged_beta;
   vector<double> fcharged_tof;
   vector<double> fcharded_de;
   

   // Output branches
   output_tree->Branch("beam",      "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >", &beam);
   output_tree->Branch("gammas",    "vector<ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> > >", &gammas);
   output_tree->Branch("neutrons",  "vector<ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> > >", &neutrons);
   output_tree->Branch("protons",   "vector<ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> > >", &protons);
   output_tree->Branch("deuterons", "vector<ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> > >", &deuterons);
   
   // New, fast angle branches
   output_tree->Branch("gamma_theta",     "vector<double>", &gamma_theta);
   output_tree->Branch("gamma_phi",       "vector<double>", &gamma_phi);
   output_tree->Branch("pions_theta",     "vector<double>", &pions_theta);
   output_tree->Branch("pions_phi",       "vector<double>", &pions_phi);
   output_tree->Branch("deuterons_theta", "vector<double>", &deuterons_theta);
   output_tree->Branch("deuterons_phi",   "vector<double>", &deuterons_phi);
   output_tree->Branch("fcharged_theta",  "vector<double>", &fcharged_theta);
   output_tree->Branch("fcharged_phi",    "vector<double>", &fcharged_phi);
   output_tree->Branch("fcharged_beta",   "vector<double>", &fcharged_beta);
   output_tree->Branch("fcharged_tof",    "vector<double>", &fcharged_tof);
   output_tree->Branch("fcharded_de",     "vector<double>", &fcharded_de);

   output_tree->Branch("Polarization", &Polarization, "Polarization/I");
   output_tree->Branch("RunNumber", &RunNumber, "RunNumber/I");
   output_tree->Branch("Xstrip", &tagger_strip, "Xstrip/F");
   // Diagnostic payload: original values and order, without a physics selection.
   output_tree->Branch("Nass_3", &Nass_3, "Nass_3/I");
   output_tree->Branch("Nparf", &Nparf, "Nparf/I");
   output_tree->Branch("N_traf", &N_traf, "N_traf/I");
   output_tree->Branch("Nparf_strange", &Nparf_strange, "Nparf_strange/b");
   output_tree->Branch("Itipo_track", &raw_itipo_track);
   output_tree->Branch("Index_trf", &raw_index_trf);
   output_tree->Branch("Iass_trf", &raw_iass_trf);
   output_tree->Branch("RawSourceFile", &raw_source_file);
   output_tree->Branch("RawSourceEntry", &raw_source_entry, "RawSourceEntry/L");

   // Check to see if we have a chain
   if (fChain == nullptr) {
      std::cerr << "PreAnalysis::Loop - fChain is null, nothing to do." << std::endl;
      delete dati;
      return;
   }

   Long64_t nentries = fChain->GetEntriesFast();
   Long64_t skipped_no_tagger = 0;
   int raw_schema_tree = -1;

   for (Long64_t jentry = 0; jentry < nentries; ++jentry) {

      Long64_t ientry = LoadTree(jentry);
      if (ientry < 0) break;
      // Read counts before GetEntry can write past the generated fixed arrays.
      auto *raw_tree = fChain->GetTree();
      if (raw_schema_tree != fChain->GetTreeNumber()) {
         graal_raw_tracks::CheckSchema(raw_tree);
         if (central_ml || forward_ml) CheckMlSchema(raw_tree, central_ml != nullptr, forward_ml != nullptr);
         raw_schema_tree = fChain->GetTreeNumber();
      }
      if (raw_tree->GetBranch("Ncstrip")->GetEntry(ientry) <= 0)
         throw std::runtime_error("Cannot read raw tagger count: Ncstrip");
      graal_raw_tracks::CheckTaggerCount(Ncstrip);
      // Empty variable-length branches retain the previous event's buffers.
      // Reject before reading payloads or using element zero as the beam tag.
      if (Ncstrip == 0) {
         ++skipped_no_tagger;
         continue;
      }
      for (const auto *name : {"Nass_3", "Nparf", "N_traf"}) {
         if (raw_tree->GetBranch(name)->GetEntry(ientry) <= 0)
            throw std::runtime_error(std::string("Cannot read raw-track count: ") + name);
      }
      graal_raw_tracks::CheckCounts(Nass_3, Nparf, N_traf);
      raw_source_file = fChain->GetCurrentFile()->GetName();
      if (fChain->GetEntry(jentry) <= 0)
         throw std::runtime_error("Cannot read tagged h70 entry " + std::to_string(ientry) +
                                  " from " + raw_source_file);
      raw_source_entry = ientry; // file-local entry, not the TChain/global entry
      raw_itipo_track.assign(Itipo_track, Itipo_track + Nass_3);
      raw_index_trf.assign(Index_trf, Index_trf + Nparf);
      raw_iass_trf.assign(Iass_trf, Iass_trf + N_traf);

      // Clear all vectors at the start of the event
      gammas.clear();
      neutrons.clear();
      protons.clear();
      deuterons.clear();
      gamma_theta.clear();
      gamma_phi.clear();
      pions_theta.clear();
      pions_phi.clear();
      deuterons_theta.clear();
      deuterons_phi.clear();
      fcharged_theta.clear();
      fcharged_phi.clear();
      fcharged_beta.clear();
      fcharged_tof.clear();
      fcharded_de.clear();

      beam.SetPxPyPzE(0., 0., Eg_tag_strip[0], Eg_tag_strip[0]);
      Polarization = int(Ipol);
      RunNumber    = Idrun;
      tagger_strip = Xstrip[0];

      // Fatal if a cut this run needs is not on disk. Checked once per run, so a
      // bad run stops here instead of silently misclassifying every track in it.
      if (central_needs_contours && forward_needs_contours) {
         ValidateRunCuts(Idrun);
      } else {
         // ML replaces only its charged contours. Neutrals and deuterons retain
         // their original paths, including the period-specific forward exclusion.
         if (central_needs_contours) {
            RequireCut("Proton", "Cnt", Idrun);
            RequireCut("Pion", "Cnt", Idrun);
         }
         if (!IsForwardExcluded(Idrun)) {
            if (forward_needs_contours) {
               RequireCut("Proton", "Fwd", Idrun);
               RequireCut("Pion", "Fwd", Idrun);
            }
            if (IsDeuteriumRun(Idrun)) RequireCut("Deuteron", "Fwd", Idrun);
         }
      }

      // Central Tracks Loop
      for (int i = 0; i < Nass_3; ++i) {
         double Theta_centr_track_rad   = Thet_centr_track[i] / 180. * M_PI;
         double Phi_centr_track_rad    = Phi_centr_track[i] / 180. * M_PI;

         // Centrally detected neutral tracks
         if (Itipo_track[i] == 11) {
            ROOT::Math::PxPyPzEVector CandidatePhoton;
            CandidatePhoton.SetPxPyPzE(
               Eclusc_track[i] * sin(Theta_centr_track_rad) * cos(Phi_centr_track_rad),
               Eclusc_track[i] * sin(Theta_centr_track_rad) * sin(Phi_centr_track_rad),
               Eclusc_track[i] * cos(Theta_centr_track_rad),
               Eclusc_track[i]);
            gammas.push_back(CandidatePhoton);
         }

         // Centrally detected charged tracks (candidate protons / pions)
         if (Itipo_track[i] == 13 || Itipo_track[i] == 14) {
            // RequireCut, not GetCut: a null proton cut used to short-circuit the
            // && and send every proton candidate down the pion branch below.
            const auto mc_decision = central_mc_pid
               ? central_mc_pid->classify(Eclusc_track[i], Dedx_track[i], Itipo_track[i])
               : graal::legacy_pid::Decision{};
            const auto ml_decision = central_ml
               ? central_ml->classify({graal::pid::Detector::Central, raw_source_file, raw_source_entry,
                    static_cast<int>(Idrun), i, Itipo_track[i], Eclusc_track[i], Dedx_track[i],
                    T_bar_track[i], Thet_centr_track[i], Phi_centr_track[i]})
               : graal::pid::Decision{};
            const bool use_ml = pid_audit.UseModel(central_ml, graal::pid::Detector::Central,
                                                   Idrun, Itipo_track[i], ml_decision);
            const bool is_proton = use_ml ? ml_decision.proton : central_mc_pid ? mc_decision.proton
               : RequireCut("Proton", "Cnt", Idrun)->IsInside(Eclusc_track[i], Dedx_track[i]);
            if (is_proton) {
               // Proton Candidate
               double Etotpro = Eclusc_track[i] + RMP;
               double Ppro_sq = Etotpro * Etotpro - RMP * RMP;
               
               if (Ppro_sq >= 0) {
                   double Ppro = sqrt(Ppro_sq);
                   ROOT::Math::PxPyPzEVector CandidateProton;
                   CandidateProton.SetPxPyPzE(
                      Ppro * sin(Theta_centr_track_rad) * cos(Phi_centr_track_rad),
                      Ppro * sin(Theta_centr_track_rad) * sin(Phi_centr_track_rad),
                      Ppro * cos(Theta_centr_track_rad),
                      Etotpro);
                   protons.push_back(CandidateProton);
               }
            } 
            if (use_ml || !is_proton) {

               const bool is_pion = use_ml ? ml_decision.pion : central_mc_pid ? mc_decision.pion
                  : RequireCut("Pion", "Cnt", Idrun)->IsInside(Eclusc_track[i], Dedx_track[i]);
               if (is_pion) {

                  // Pion Candidate (Central)
                  pions_theta.push_back(Thet_centr_track[i]);
                  pions_phi.push_back(Phi_centr_track[i]);               
               } 
            }
         }
      }

      // Forward Tracks Loop
      for (int i = 0; i < Nparf; ++i) {

         double Theta_trf_rad = Theta_trf[i] / 180. * M_PI;
         double Phi_trf_rad   = Phi_trf[i] / 180. * M_PI;

         const int index_trf_ = graal_raw_tracks::LegacyAssociationIndex(Index_trf[i], N_traf);

         int index = static_cast<int>(Iass_trf[index_trf_]);

         if (index == 1) {                                                       // Neutral Forward Particles
            if (Tof_trf[i] >= 12) {                                              // Neutron Region
               double beta = 335. / (Tof_trf[i] * CLIGHT * 1.E-09);
               if ((1 - beta * beta) > 0) {
                  ROOT::Math::PxPyPzEVector CandidatefNeutron;
                  double gamma       = 1. / sqrt(1 - beta * beta);
                  double ENE_FNeutron = gamma * RMN;
                  double Pfneu_sq     = ENE_FNeutron * ENE_FNeutron - RMN * RMN;
                  if (Pfneu_sq >= 0) {
                      double Pfneu        = sqrt(Pfneu_sq);
                      CandidatefNeutron.SetPxPyPzE(
                         Pfneu * sin(Theta_trf_rad) * cos(Phi_trf_rad),
                         Pfneu * sin(Theta_trf_rad) * sin(Phi_trf_rad),
                         Pfneu * cos(Theta_trf_rad),
                         ENE_FNeutron);
                      neutrons.push_back(CandidatefNeutron);
                  }
               }
            } else if (Tof_trf[i] >= 7.5 && Tof_trf[i] <= 12.5) {                // Photon Region
               // Photon Angle Candidate (Forward)
               gamma_theta.push_back(Theta_trf[i]);
               gamma_phi.push_back(Phi_trf[i]);
            }
         }

         // Charged Forward Particles
         if (index != 1) {
            if (index == 5) {
               DIST_WALL = 335.; // in cm
            } else {
               DIST_WALL = 301.53;
            }

            if (!IsForwardExcluded(Idrun)) { // forward detector unusable over 2005_d1
                  double beta    = DIST_WALL / (Tof_trf[i] * CLIGHT * 1.E-09);
                  fcharged_theta.push_back(Theta_trf_rad);
                  fcharged_phi.push_back(Phi_trf_rad);
                  fcharged_beta.push_back(beta);
                  fcharged_tof.push_back(Tof_trf[i]);
                  fcharded_de.push_back(De_trf[i]);

               // MC uses the original SIM grid and pion-first classifier.
               // Measured data retain their independent period polygon checks.
               const auto mc_decision = mc_pid
                  ? mc_pid->classify(Tof_trf[i], De_trf[i], index)
                  : graal::legacy_pid::Decision{};
               const auto ml_decision = forward_ml
                  ? forward_ml->classify({graal::pid::Detector::Forward, raw_source_file, raw_source_entry,
                       static_cast<int>(Idrun), i, index, std::numeric_limits<float>::quiet_NaN(),
                       De_trf[i], Tof_trf[i], Theta_trf[i], Phi_trf[i]})
                  : graal::pid::Decision{};
               const bool use_ml = pid_audit.UseModel(forward_ml, graal::pid::Detector::Forward,
                                                      Idrun, index, ml_decision);
               const bool is_proton = use_ml ? ml_decision.proton : mc_pid ? mc_decision.proton
                  : RequireCut("Proton", "Fwd", Idrun)->IsInside(Tof_trf[i], De_trf[i]);
               if (is_proton) {

                  if ((1 - beta * beta) > 0) {
                     ROOT::Math::PxPyPzEVector CandidatefProton;
                     double gamma        = 1. / sqrt(1 - beta * beta);
                     double ENE_FPROTON  = gamma * RMP;
                     double Pfpro_sq     = ENE_FPROTON * ENE_FPROTON - RMP * RMP;
                     if (Pfpro_sq >= 0) {
                         double Pfpro        = sqrt(Pfpro_sq);
                         CandidatefProton.SetPxPyPzE(
                            Pfpro * sin(Theta_trf_rad) * cos(Phi_trf_rad ),
                            Pfpro * sin(Theta_trf_rad) * sin(Phi_trf_rad ),
                            Pfpro * cos(Theta_trf_rad),
                            ENE_FPROTON);
                         protons.push_back(CandidatefProton);
                     }
                  }
               }

               // Pion Forward Region
               const bool is_pion = use_ml ? ml_decision.pion : mc_pid ? mc_decision.pion
                  : RequireCut("Pion", "Fwd", Idrun)->IsInside(Tof_trf[i], De_trf[i]);
               if (is_pion) {
                  // Pion Angle Candidate (Forward)
                  pions_theta.push_back(Theta_trf[i]);
                  pions_phi.push_back(Phi_trf[i]);
               }

               // Deuteron Forward Region.
               // Only deuterium-target runs can produce a deuteron, and only they
               // have a deuteron cut. Asking on a hydrogen run used to return null
               // and skip on the &&, which looked exactly like a failed cut.
               TCutG *DeuteronCut = IsDeuteriumRun(Idrun)
                                       ? RequireCut("Deuteron", "Fwd", Idrun)
                                       : nullptr;
               if (DeuteronCut != nullptr && DeuteronCut->IsInside(Tof_trf[i], De_trf[i])) {
                  
                  // Deuteron Angle Candidate (Forward)
                  deuterons_theta.push_back(Theta_trf[i]);
                  deuterons_phi.push_back(Phi_trf[i]);
                  
                  if ((1 - beta * beta) > 0) {
                     ROOT::Math::PxPyPzEVector CandidatefDeu;
                     double gamma          = 1. / sqrt(1 - beta * beta);
                     double ENE_FDEUTERON  = gamma * RMD;
                     double Pfdeu_sq       = ENE_FDEUTERON * ENE_FDEUTERON - RMD * RMD;
                     if (Pfdeu_sq >= 0) {
                         double Pfdeu          = sqrt(Pfdeu_sq);
                         CandidatefDeu.SetPxPyPzE(
                            Pfdeu * sin(Theta_trf_rad) * cos(Phi_trf_rad ),
                            Pfdeu * sin(Theta_trf_rad) * sin(Phi_trf_rad ),
                            Pfdeu * cos(Theta_trf_rad),
                            ENE_FDEUTERON);
                            deuterons.push_back(CandidatefDeu);
                     }
                  }
               }
            }
         }
      }

      // Basic event selection and fill of the output tree
      output_tree->Fill();
   }

   dati->cd();
   output_tree->Write("", TObject::kOverwrite);  // reuse the key, avoid extra ;N cycles
   TParameter<Long64_t>("preanalysis_skipped_no_tagger", skipped_no_tagger).Write();
   // Direct ROOT use must also declare the policy. The Python launcher adds
   // full source/input SHA256 identities and run counters when merging shards.
   nlohmann::json pid = {{"name", use_mc_pid ? "legacy_mc_etadeu_ow" : "data_period"},
                        {"requested", forward_pid_policy},
                        {"algorithm", use_mc_pid ? "legacy_binary32_nearest_300" : "TCutG"},
                        {"precedence", use_mc_pid ? "pion_first" : "independent_proton_and_pion"},
                        {"central_pid_policy", central_ml ? "ml" : use_central_mc_pid ? "legacy_mc_etadeu_bgo" : "data_period"}};
   if (use_mc_pid) {
      pid["cut_directory"] = resolved_mc_cut_directory;
      pid["charged_masks"] = {6, 7};
      pid["proton_gate"] = "binary32 TOF * CLIGHT * 1e-9 > 301.53 cm; existing beta validity retained";
   }
   nlohmann::json central_pid = {{"name", use_central_mc_pid ? "legacy_mc_etadeu_bgo" : "data_period"},
                                {"requested", central_pid_policy},
                                {"algorithm", use_central_mc_pid ? "legacy_binary32_nearest_300" : "TCutG"},
                                {"precedence", "proton_first"}, {"charged_types", {13, 14}}};
   if (use_central_mc_pid) central_pid["cut_directory"] = resolved_mc_cut_directory;
   if (central_ml) central_pid = graal::pid::PolicyProvenance(*central_ml);
   if (forward_ml) pid = graal::pid::PolicyProvenance(*forward_ml);
   nlohmann::json provenance = {{"schema", 1}, {"tagger_policy", "discard_zero"},
                                      {"forward_pid_policy", pid}, {"central_pid_policy", central_pid}};
   if ((central_ml && central_ml->uses_historical_fallback) || (forward_ml && forward_ml->uses_historical_fallback))
      provenance["pid_candidate_counts"] = pid_audit.Records();
   TNamed("preanalysis_provenance", provenance.dump().c_str()).Write();
   std::cout << "PreAnalysis: written=" << output_tree->GetEntries()
             << " skipped_no_tagger=" << skipped_no_tagger << std::endl;
   dati->Close();

}

// Convenience wrapper to run the analysis from ROOT
void PreAnalysis(string input = "", string output = "pre_analisi.root",
                 const std::string& forward_pid_policy = "auto",
                 const std::string& mc_cut_directory = "",
                 const std::string& central_pid_policy = "auto",
                 const graal::pid::Adapter* central_ml = nullptr,
                 const graal::pid::Adapter* forward_ml = nullptr) {

   if (input == "") {
      std::cerr << "!!! PreAnalysis: No input files specified." << std::endl;
      return;
   }

   // Branches to enable
   std::vector<std::string> branches{"Ncstrip", "Eg_tag_strip", "Xstrip",
      "Idrun","Ipol", 
      "Nass_3", 
      "Thet_centr_track", 
      "Phi_centr_track", 
      "Itipo_track", 
      "Eclusc_track", 
      "Dedx_track", 
      "Nparf",      
      "Nparf_strange",
      "N_traf",
      "Theta_trf", 
      "Phi_trf", 
      "Index_trf",  
      "Iass_trf",   
      "Tof_trf", 
      "De_trf"      
   };

   if (central_ml) branches.push_back("T_bar_track");
   class PreAnalysis t(input, branches);

   std::cout << "Beginning analysis..." << std::endl;
   t.Loop(output, forward_pid_policy, mc_cut_directory, central_pid_policy, central_ml, forward_ml);
   std::cout << "Finished" << std::endl;
}

void AnalyzeAll(const std::string &base_in  = "graal_data",
                const std::string &base_out = "pre_analyzed",
                const std::string &cuts_dir = "01_pre_analysis/cuts") {
   // One output ROOT file per run subdirectory:
   //   <base_out>/pre_analisi_<run_name>.root
   // The "pre_" prefix is what 02_event_selector/select_events.py looks for.

   // AccessPathName returns FALSE when the path exists. The sense is inverted;
   // this is correct as written.
   if (gSystem->AccessPathName(base_in.c_str())) {
      std::cerr << "!!! AnalyzeAll: input directory not found: " << base_in << std::endl;
      gSystem->Exit(1);
   }
   if (gSystem->AccessPathName(cuts_dir.c_str())) {
      std::cerr << "!!! AnalyzeAll: cuts directory not found: " << cuts_dir << std::endl;
      gSystem->Exit(1);
   }

   gSystem->mkdir(base_out.c_str(), true);

   // Build the cut map once (faster than doing it for every folder).
   BuildCutMap((base_in + "/").c_str(), cuts_dir.c_str());
   PrintCutMap();

   TSystemDirectory baseDir("graal_data", base_in.c_str());
   TList *entries = baseDir.GetListOfFiles();
   if (!entries) {
      std::cerr << "!!! AnalyzeAll: cannot list directory: " << base_in << std::endl;
      gSystem->Exit(1);
   }

   entries->Sort(); // nicer/consistent ordering

   int n_runs = 0;

   TIter next(entries);
   while (TObject *obj = next()) {
      auto *f = dynamic_cast<TSystemFile *>(obj);
      if (!f) continue;

      const std::string name = f->GetName();
      if (name == "." || name == "..") continue;
      if (!f->IsDirectory()) continue;

      const std::string in_pattern = base_in + "/" + name + "/*.root";
      const std::string out_file = base_out + "/pre_analisi_" + name + ".root";

      std::cout << "==> " << name << std::endl;
      std::cout << "    input:  " << in_pattern << std::endl;
      std::cout << "    output: " << out_file << std::endl;

      PreAnalysis(in_pattern, out_file);
      ++n_runs;
   }

   // An empty input directory is an error, not a quiet success: the pipeline
   // would otherwise carry on into a selection stage with nothing to select.
   if (n_runs == 0) {
      std::cerr << "!!! AnalyzeAll: no run subdirectories found in " << base_in << std::endl;
      std::cerr << "    Expected one directory per run, each holding the raw *.root files."
                << std::endl;
      gSystem->Exit(1);
   }

   std::cout << "AnalyzeAll: processed " << n_runs << " run(s) -> " << base_out << std::endl;
}
