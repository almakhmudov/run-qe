# Pseudopotentials: libraries, types, and what each job needs

Never vendor UPF files in this repository; reference them by URL and checksum. Download only
after the user approves the exact files, then check them with `scripts/pp_info.py`.

## Libraries (checked online, December 2026)

| Library | URL | Licence | Functionals | Types | Relativistic | Cutoffs | Checksums | Best use |
|---|---|---|---|---|---|---|---|---|
| SSSP efficiency / precision | https://www.materialscloud.org/discover/sssp (download via sssp.materialscloud.org; archive DOI 10.24435/materialscloud:f3-ym) | each PP keeps its original licence; archive record CC BY 4.0 | PBE, PBEsol (PBEsol not separately tested) | mixed NC, US, PAW chosen per element | scalar only | per element in the library JSON: `cutoff_wfc`, `cutoff_rho` (Ry); take the maximum over elements | `md5` per file in the v1.x JSON; md5 of archive files on the record page | default for PBE/PBEsol solids: efficiency for screening, precision for production. Stable 1.3.0; 2.0 is alpha ("selection may change"): pin the version |
| PseudoDojo | https://www.pseudo-dojo.org | LGPL (as listed by SSSP); table repos have no licence field | PBE, PBEsol, LDA | NC (ONCVPSP); PAW (JTH) only as Abinit XML | scalar and fully relativistic (FR) tables | hints low/normal/high in **Hartree** (double for Ry) | none on the site | NC for DFPT/Raman, hybrids (reduced ecutfock, forces), SOC (FR); standard or stringent accuracy. Use v0.4.1 for LDA/PBEsol (v0.5 updates PBE only) |
| SG15 ONCV | http://www.quantum-simulation.org/potentials/sg15_oncv/ | CC BY-SA 4.0 | PBE | NC (ONCVPSP 2.1.1) | scalar (v1.2, tarball 2020-02-06); FR only as v1.0/1.1 files | none on the page | none | soft NC; **no pseudo-atomic wavefunctions** (`number_of_wfc="0"`, empty PP_PSWFC) and no core correction: projwfc.x, Hubbard projectors, `atom_proj` and atomic starting wavefunctions do not work. SSSP regenerated its SG15 entries with wavefunctions |
| GBRV | https://www.physics.rutgers.edu/gbrv/ | GPL | PBE (tested), LDA, PBEsol | US | scalar | designed for low cutoffs (the paper's 40/200 Ry target; not stated on the site) | none | cheap high-throughput US; not for NC-only features |
| PSlibrary | https://dalcorso.github.io/pslibrary/ | GPL | any ld1.x functional (pz, pbe, pbesol, ...) | PAW and US (NC poorly supported) | scalar and fully relativistic (`rel-` prefix) | suggested minimum ecutwfc/ecutrho in each UPF header (PP_INFO) | none | FR PAW/US for SOC; generate with ld1.x (QE >= 5.1.2); known problem elements are listed on the site |
| QE pseudopotential page | https://www.quantum-espresso.org/pseudopotentials/ | | | | | | | points to SSSP as the recommended resource; old tables are kept for reference only |

Local copies are common (for example an SSSP mix with a flat `cutoffs.json` holding
`{El: {cutoff_wfc, cutoff_rho}}`); `pp_info.py --cutoffs` reads both the flat and the SSSP v1.x
layout (`filename`, `md5`, `pseudopotential`, `cutoff_wfc`, `cutoff_rho`).

## Types and where they apply

| Need | NC | US | PAW |
|---|---|---|---|
| ecutrho | 4 x ecutwfc (default) | 8 to 12 x | 8 to 12 x |
| Hybrid scf energies | yes | yes | yes (both versions) |
| Hybrid forces/stress, relax | yes | no | no |
| `ecutfock < ecutrho` | yes | ignored | ignored |
| Noncollinear hybrid | yes | no | no (the USPP check covers PAW) |
| Meta-GGA | yes | no | no |
| ph.x phonons | yes | yes | yes |
| Raman, electro-optic, third-order | yes | no | no |
| ph.x noncollinear magnetic | yes | yes | no |
| TS-vdW | yes | no | no |
| Wannier (pw2wannier90) | yes | yes (incl. noncollinear since W90 2.1 era) | yes |
| projwfc.x, Hubbard projectors, `atom_proj` | need PP_CHI in the file (check, not the type) | | |

SOC/noncollinear with `lspinorb`: fully relativistic PPs (`has_so="T"` / `relativistic="full"`);
QE averages FR PPs to scalar when `lspinorb` is off. FR PPs generated with QE 6.7 to 7.1 may carry
a mis-named `PP_AEWFC_rel` tag (7.2 release notes); 7.5 fixed a tag-length problem when reading
some FR PPs.

Mixing libraries is allowed (QE FAQ) if all PPs use the same functional; the hardest PP sets the
cutoff. QE reads the functional from the PPs; `input_dft` overrides it (needed for hybrids:
PBE PPs with 'hse'/'pbe0'). Absolute total energies depend on the PPs: only compare energies
computed with the same PPs and cutoffs. When single points use a different PP set from the
relaxation, measure the effect (residual forces, a test relaxation) instead of assuming it is small.

Check the valence configuration of each PP (`z_valence`): semicore states change the number of
electrons and therefore every band index used later (nbnd, HOMO/LUMO band numbers, cube bands).

## Verification before use (the skill's step 4)
1. Propose exact files and source (library, version, URL).
2. Download only after explicit approval.
3. `python scripts/pp_info.py --cutoffs <library.json> <files>`: element, type, FR/SR,
   functional, Z_valence, atomic wavefunctions present, suggested cutoffs, md5 (compared with the
   library JSON when it lists md5).
4. `python scripts/check_input.py pw.in --pseudo-dir <dir>`: missing files, functional mismatch,
   FR needed for SOC, US/PAW with hybrid forces, cutoffs below suggestions.

## Citations
SSSP: Prandini et al., npj Comput. Mater. 4, 72 (2018); PseudoDojo: van Setten et al., Comput.
Phys. Commun. 226, 39 (2018); ONCVPSP: Hamann, Phys. Rev. B 88, 085117 (2013); SG15: Schlipf and
Gygi, Comput. Phys. Commun. 196, 36 (2015) (FR: Scherpelz et al., JCTC 2016); GBRV: Garrity et
al., Comput. Mater. Sci. 81, 446 (2014); PSlibrary: Dal Corso, Comput. Mater. Sci. 95, 337 (2014);
JTH PAW: Jollet, Torrent, Holzwarth, Comput. Phys. Commun. 185, 1246 (2014).
