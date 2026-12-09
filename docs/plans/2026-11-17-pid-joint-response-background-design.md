# Conditional PID response/background diagnostic — proposed design

17 November 2026. **Scientific proposal; this specific model requires owner review and approval before implementation.** The [approved parent protocol](2026-11-13-pid-label-qualification-design.md) authorizes qualification work, not the new assumptions below. This document specifies a bounded conditional diagnostic, not physical detector calibration, label production, M3 qualification or training. No fit, raw read, MC or implementation accompanies it.

The [identifiability report](../../results_test/pid_response_identifiability_20261117/report.md) and [continuation](../../results_test/pid_response_identifiability_20261117/continuation.md) establish local moment rank under restricted assumptions, not mixture identification. Their 36-dimensional quotient does not justify fitting an unrestricted response plus arbitrary contamination. The [support inventory](../../results_test/pid_joint_response_design_20261117/support/design-support.md) supplies the existing replay/source boundary and accounting.

## 1. Population and event unit

**Recommend approach A:** exactly two RAW-topology central type-11 photons and exactly one eligible RAW-topology charged candidate, counted before audit/direction rejection, then require usable coordinates. Eligibility and association rules remain those of the existing producer; other topology objects may remain. This selection means one reconstructed combination, not exclusive physical final state. “Exactly one survives audit” is different: it would admit 28/31 additional multi-combination events in runs 1321/1324 and is forbidden as a substitute.

First restrict to central type14/chamber directions with BGO+BGO photons. Full retained development replay supplies 919/967 topology-unique, coordinate/residual-defined events in 1321/1324, before new chart/reference/domain requirements. These are available support counts, not expected signal counts. Existing first-512 event prefixes contain only 17/12 such chamber events. Select the first **at most 256** topology-unique chamber events per run in original event order, before residual fit-domain or reference-validity tests; retain every subsequent exclusion and denominator. No adaptive replacement, extra prefix or signal-oriented selection is permitted.

Apply that event cap immediately after raw-topology classification, before coordinate/direction audit as well as fit-domain/reference checks. An unusable selected event spends its place; never fill it with a later event. The 919/967 counts describe available full-replay support, not the size of the eventual fitted subset.

Approach B would retain alternatives with fixed, predeclared event-normalized weights in a hypothesis composite objective. Shared photons, candidates and competing assignments make it **not an event likelihood**; effective information cannot be inferred from hypothesis counts. It needs separate scientific approval, weighting sensitivity and event-cluster uncertainty. A genuine all-alternatives event likelihood would require a generative assignment model. Neither replaces A in this first proposal.

BGO-direction/type13, forward and other periods are staged separately. This first π0p diagnostic supplies no pion response or proton/pion labels. The approved three-charged-direction route and its missing qualified pion support remain open scientific work; no transfer from the present fit is authorized. ηp is a later cross-check, not a second peak in the first reference model. Calibration/test runs remain untouched; 1322 remains excluded.

## 2. Coordinates, conditioning and physical support

Use GeV/radians and existing tangent conventions. Order photons by original slot, never reconstructed energy. With measured coordinates

\[
x=(E_g,E_1,\theta_1,\phi_1,E_2,\theta_2,\phi_2,\theta_c,\phi_c),
\quad r=(m_{\gamma\gamma},d,t_1,t_2),\quad d=Q_p^2-m_p^2,
\]

condition on \(z=(E_g,E_1,\theta_1,\theta_2,\phi_1)\) and the discrete sign of \(\sin(\phi_2-\phi_1)\). This is a nonredundant local chart, not a claim of error independence or statistical ancillarity. The measured-z conditional response law below is a new working assumption: conditioning can change response and component fractions.

For \(m=m_{\gamma\gamma}\), \(K=E_g+m_p\), reconstruct

\[
 E_2=\frac{2m_pE_g+m^2-d-2(K-E_g\cos\theta_1)E_1}
 {2(K-E_g\cos\theta_2)},\qquad
 \cos\Delta\phi=\frac{1-\cos\theta_1\cos\theta_2-m^2/(2E_1E_2)}
 {\sin\theta_1\sin\theta_2}.
\]

Choose the conditioned sine branch. Form the predicted recoil unit vector \(u\) and existing transverse basis \((e_1,e_2)\); the measured charged direction is proportional to \(u+\tan(t_1)e_1+\tan(t_2)e_2\), with positive dot product with \(u\). Require a unique valid inverse, positive photon and missing energies, nonzero recoil, branch/chart regularity and producer physical domains. Polar fallbacks and ambiguous branches are unsupported, not silently repaired. Numerical chart margins/derivative guards must be frozen from the existing identifiability policy before implementation.

Propose the fixed diagnostic box

\[
 D=[0.04,0.30]\ {\rm GeV}\times[-1,1]\ {\rm GeV}^2
   \times[-\pi/4,\pi/4]^2.
\]

These are design choices, not measured purity cuts. Define \(A(z)\) as this box intersected with exact inverse physical support and the declared regular chart. Preserve selection accounting outside it. The signal reference \(x_0(z)\) is the inverse at \(c=(m_{\pi^0},0,0,0)\). If it does not exist, signal-reference support is unavailable: exclude from this diagnostic with its own reason; never project to a nearest reference. All fitted components use the identical remaining \(A(z)\). No coordinate Jacobian is needed because the model explicitly posits a density in residual space, rather than transforming a known density in measured-coordinate space.

## 3. Restricted response and three-component mixture

At \(x_0(z)\), compute the residual Jacobian \(J_0\). Let \(Q\) be the documented orthonormal 9-by-8 complement of the common-azimuth gauge in normalized coordinates. A first signal working kernel is

\[
 k_S(r\mid z)=\mathcal N_4(r;c+\delta,V(z)),\qquad
 V(z)=J_0Q C(\lambda)Q^T J_0^T,
 \quad C(\lambda)=\sum_{a=1}^{4}\lambda_a Q^TP_aQ,\quad\lambda_a>0.
\]

Here \(P_a\) select tagger energy, both photon energies, all photon angles, and charged angles in the nine-coordinate space. Four free mean offsets \(\delta\) separate mean bias from broadening. This strong block-isotropic, zero-cross-group covariance assumption is new; quotient projection does not turn it into detector knowledge. The four scales are conditional effective parameters, **not calibrated detector widths**, and cannot be exported to three-body propagation.

The required correlated-PSD sensitivity preserves the four scales and adds two parameters. In the original normalized nine-coordinate basis define \(v_T=e_0\), \(v_E=(e_1+e_4)/\sqrt2\), \(v_A=(e_2+e_5)/\sqrt2\), and \(v_C=e_7\). Replace the diagonal-group law by

\[
 S=\sum_a\lambda_aP_a
 +\rho_E\sqrt{\lambda_T\lambda_E}(v_Tv_E^T+v_Ev_T^T)
 +\rho_A\sqrt{\lambda_A\lambda_C}(v_Av_C^T+v_Cv_A^T),
 \qquad C=Q^TSQ,\quad\rho_E=\tanh\eta_E,\quad\rho_A=\tanh\eta_A.
\]

The two disjoint orthonormal direction pairs make S positive definite for positive scales and absolute correlations below one; endpoint singular limits must be flagged. These are declared energy/polar-correlation sensitivities, not known or exhaustive detector correlations. This mandatory response alternative has 22 total parameters. A full 36-parameter quotient covariance is outside the initial implementation and needs a separately declared extension. Declared heavy-tail and geometry-dependent synthetic alternatives also challenge the baseline law.

Three mandatory components prevent all π0 mass structure being assigned to exclusive π0p:

1. **Exclusive π0p signal:** the joint Gaussian working kernel above.
2. **Resonant π0 plus other activity/wrong charged candidate:** a mass Gaussian with free constant width and mean \(m_{\pi^0}+\delta_m\), multiplied by a positive joint law in \((d,t_1,t_2)\). Sharing the neutral mean offset is a working restriction to test; background and signal covariance/widths are not equated. This component is not forced onto the proton recoil constraint.
3. **Nonresonant photon pairs:** a positive joint smooth law in all four residuals.

For an explicit low-dimensional baseline, map each box coordinate to \(u_a\in[-1,1]\). Set the nonresonant kernel to \(\exp(\sum_{a=1}^4 b_a u_a+b_{23}u_2u_3)\): four slopes and one declared recoil/first-tangent interaction. The resonant broad factor is \(\exp(\sum_{a=2}^4 h_a u_a+h_{23}u_2u_3)\), with four parameters. This chosen correlation direction is a transparent working restriction, not measured background structure. A mandatory sensitivity adds all six pairwise interactions to the four-dimensional law, and all three to the resonant three-dimensional law (10/6 shape parameters; 27 total parameters with baseline response). Tangent sign and orientation conventions must remain fixed.

The recommended exponential baseline has **20 free parameters**: four response scales, four mean offsets, nine background-shape parameters, one resonant width and two weights. A positive Bernstein tensor degree-one family was considered but rejected for this first pilot: 16 nonresonant coefficients (15 independent) and 8 resonant broad coefficients (7 independent) raise the total to 33; degree two would require 80/26 independent background-shape parameters. Do not implement or test these Bernstein families in this pilot. A 256-event prefix guarantees neither feasibility nor identification even for the restricted baseline. The declared response and background alternatives are separate sensitivities; their simultaneous combination would have 29 parameters and is outside the first scope.

The localized-background challenge is an exact adversarial model counterexample: add \(L\) with \(k_L(r\mid z)=k_S(r\mid z)\), sharing precisely the same \(\delta,V(z),A(z),Z(z)\), and an independent nonnegative selected-sample weight \(w_L\); all four weights lie on one simplex. Predictions depend only on \(w_S+w_L\): replacing \((w_S,w_L)\) by \((w_S+\epsilon,w_L-\epsilon)\) anywhere inside that simplex leaves every cell probability unchanged and the profile exactly flat. Establish this analytically; no redundant optimizer or repeated sensitivity fits are needed. This deliberately includes perfect signal overlap to expose claim limits, not evidence that such background exists or a measurement of its fraction. Shifted/free-location or free-PSD bumps are outside this first scope and require a separately frozen extension. Sidebands or mixing can challenge assumptions but cannot certify background truth.

The baseline uses constant response/background parameters and selected-sample component weights within this restricted domain; kernels retain their declared z dependence, including V(z). Dependence on measured \(z\), branch and run is a misspecification risk to test; any later parameterization requires an explicit extension. Fractions describe only the selected conditional sample and are not physical yields or unconditional purity.

## 4. Normalized binned conditional likelihood

For each component \(j\), define

\[
 Z_j(z)=\int_{A(z)}k_j(r\mid z)\,dr,\qquad
 f_j(r\mid z,A)=1_{A(z)}k_j(r\mid z)/Z_j(z).
\]

Use the existing residual histogram spacings: pair mass 20 MeV, missing mass squared 0.1 GeV², each tangent 2.5°. Freeze exact existing edge origin and clip boundary cells to \(D\); do not shift grids after seeing residuals. For event \(i\), observed cell \(B_i\), and simplex weights \(w_j\), optimize

\[
 \ell=\sum_{i\in A}\log\left[\sum_jw_j
 \frac{\int_{B_i\cap A(z_i)}k_j(r\mid z_i)\,dr}{Z_j(z_i)}\right].
\]

There is one contribution per event, conditional on its measured \(z_i\), branch and all declared selection. Bin probabilities are bounded by one, avoiding the unbounded height of an unbinned Gaussian-mixture spike. Widths below bin resolution remain unresolved; report boundary/profile degeneracy instead of interpreting a narrow optimum as calibrated resolution. Do not treat empty histogram cells as independent observations at invented common z values.

Normalization is mandatory, including selection. Where the accepted chart leaves a fixed tangent rectangle, background tangent integrals are analytic or deterministic low-dimensional integrals (the exponential interaction can be integrated successively, with continuous zero-slope limits) and signal integration uses the conditional two-dimensional Gaussian tangent CDF followed by deterministic two-dimensional integration in \((m,d)\) over inverse physical support. Any additional chart-dependent angular boundary requires its actual masked integral. Never drop \(A(z)\) for speed. Select a numerical backend only after checking available capabilities; no dependency is prescribed here.

## 5. Gates, budget and interpretation

Before data fitting, freeze formulas, bases, bounds, edges, selection and numerical tolerances. Require deterministic normalizer/bin-partition convergence at frozen interior, boundary and correlated parameter points; positive-definite residual covariance, derivative agreement and stable inverse checks; summed cell probabilities equal one within a predeclared error materially below inferential precision. Nonfinite probabilities, unstable integration or insufficient precision stop the pilot.

Then require known synthetic-mixture closure, mean-bias recovery, correlated/heavy-tail response, geometry-dependent response and misspecified-background challenges, alongside the analytical perfect-overlap counterexample above. Use analytical/synthetic configurations, no extra MC. Inspect profiles, fraction/width tradeoffs, near-singular directions and parameter boundaries; compare joint residual shapes and z/branch strata. Check conditioning choices and a consistently transformed photon-slot swap as sensitivities, not a post-fit relabeling trick. Passing these gates establishes an implementable conditional diagnostic only; failed or weak identification is an acceptable outcome.

Fit run1321; freeze the exact fitted specification before predicting/checking run1324, including joint shape and stratum support. Both runs have already been seen during development: 1324 is not blind validation. Bootstrap whole events within run, preserving all event information; do not bootstrap hypotheses as independent. Report conditional estimates and uncertainty only with all signal, response, background, conditioning and selection assumptions attached. Never invent a purity threshold or emit a posterior-label file.

The first pilot has a **300-second total wall-clock budget**, including input preparation, normalization gates, optimization and checks; focused tests have a separate **180-second ceiling**. Expiry preserves the failure/partial accounting without silently coarsening bins, dropping controls or increasing event counts. If the fixed prefix cannot identify the model, report that result. Any further fit/domain extension requires a declared budget; no long scientific job, farm change or new MC follows automatically.

A later implementation should retain compact declaration, input/source hashes, event identities, exclusion denominators, numerical gate evidence and conditional-fit diagnostics under `results_test/pid_joint_response_design_20261117/`; clean disposable artifacts. The current approval request concerns these new scientific assumptions and failure gates, not acceptance of response calibration or labels.
